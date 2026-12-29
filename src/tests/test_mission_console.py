"""Task 08. Real SQLite commits, a killed process, and isolated presenter windows."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import QSettings, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QCheckBox, QDialogButtonBox, QMessageBox, QPlainTextEdit

from interface_language import configure
from mission_catalog import resolve, review
from mission_lessons import Conflict, Lessons
from mission_meeting import Meeting
from mission_window import Missions
from tests.test_mission_lesson import LessonFixture


class ConsoleTests(LessonFixture):
    def setUp(self):
        super().setUp()
        self.rid = self.publish()
        self.mid = self.book.start(self.course, self.rid)
        self.now = 0.0
        configure(None, 'en')
        self.addCleanup(configure, None)

    def open(self, **options):
        return Meeting(self.book, self.mid, clock=lambda: self.now, **options)

    def window(self, settings=None):
        w = Missions(self.db, settings)
        self.addCleanup(w.close)
        w.resize(800,560)
        w.show()
        w.activateWindow()
        w.tabs.setCurrentWidget(w.journal)
        QTest.qWait(25)
        return w

    def test_monotonic_pause_recovery_and_fractional_seconds(self):
        m = self.open(start=True)
        self.now += 14.75
        self.assertFalse(m.checkpoint())
        self.now += .5
        self.assertTrue(m.checkpoint())
        self.assertEqual(m.times(), (15,285))
        self.now += 2.25
        m.pause()
        self.now += 60000
        self.assertEqual(m.times(), (17,283))
        m.resume()
        self.now += .5
        m.pause()
        self.assertEqual(m.times(), (18,282))
        with closing(sqlite3.connect(self.copy)) as db:
            restored = Meeting(Lessons(db), self.mid, clock=lambda: self.now)
            self.assertFalse(restored.running)
            self.assertEqual(restored.times(), (18,282))
            restored.resume()
            self.now += 8
            self.assertEqual(restored.times(), (26,274))

    def test_crash_loses_less_than_one_checkpoint_and_no_confirmed_note(self):
        code = """
import os, sqlite3, sys
from mission_lessons import Lessons
from mission_meeting import Meeting
book = Lessons(sqlite3.connect(sys.argv[1]))
now = 0
session = Meeting(book, sys.argv[2], start=True, clock=lambda:now)
now = 34
session.go(4, 'done')
now += 15
assert session.checkpoint()
now += 14.9
book.observe(session.id, 'private note before crash')
os._exit(73)
"""
        result = subprocess.run([sys.executable,'-c',code,str(self.copy),self.mid], timeout=15,
            env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1])))
        self.assertEqual(result.returncode,73)
        self.now = 1_000_000
        restored = self.open()
        self.assertEqual((restored.position, restored.times(), restored.running), (4,(15,885),False))
        self.assertEqual(restored.runs[1], (34,'done'))
        self.assertEqual(self.db.execute('SELECT state FROM lm_meeting').fetchone(),('paused',))
        self.assertEqual(self.db.execute('SELECT private_text,status FROM lm_note').fetchone(),
                         ('private note before crash','private'))
        self.assertFalse(self.book.queue(self.course))
        self.assertFalse(self.db.execute('PRAGMA foreign_key_check').fetchall())
        self.assertEqual(self.db.execute('PRAGMA quick_check').fetchone(), ('ok',))

    def test_repeat_skip_overrun_and_finish_never_edit_the_plan(self):
        m = self.open(start=True)
        original = self.book.frozen(self.rid)
        self.now += 310
        self.assertTrue(m.checkpoint())
        self.assertEqual((m.position,m.times()), (1,(310,0)))
        m.repeat()
        self.now += 15
        m.pause()
        m = self.open()
        self.assertEqual(m.times(),(325,285))
        m.resume()
        self.now += 5
        m.go(2,'done')
        self.assertEqual(m.runs[1],(330,'done'))
        self.now += 27
        m.go(3,'skipped')
        self.assertEqual(m.runs[2],(27,'skipped'))
        self.now += 9
        m.go(2)
        self.assertFalse(m.running)
        self.assertEqual(m.times(),(27,0))
        m.go(3)
        self.assertEqual(m.times(),(9,591))
        self.assertEqual(m.runs[2], (27,'skipped'))
        m.finish()
        with self.assertRaises(ValueError):
            self.open()
        self.assertEqual(self.book.frozen(self.rid),original)

    def test_failed_step_change_rolls_back_both_rows_and_retries(self):
        m = self.open(start=True)
        self.now = 20
        self.db.execute("""CREATE TRIGGER block_move BEFORE UPDATE ON lm_meeting
            BEGIN SELECT raise(ABORT,'fixture write failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            m.go(2,'done')
        self.assertEqual((m.position,m.times()),(1,(20,280)))
        self.assertEqual(self.db.execute('SELECT position,seconds FROM lm_run').fetchall(),[(1,0)])
        self.db.execute('DROP TRIGGER block_move')
        self.now += 2
        m.go(2,'done')
        self.assertEqual(m.runs[1],(22,'done'))
        self.book.record(self.mid,2,100,'paused')
        with self.assertRaises(Conflict):
            m.pause()
        self.assertEqual(self.open().times(),(100,500))

    def test_only_separate_redacted_text_is_queued_and_only_once(self):
        nid = self.book.observe(self.mid,'Private   Name')
        self.open().finish()
        for invalid in ('   ', 'prefix PRIVATE name'):
            with self.assertRaises(ValueError):
                self.book.promote(self.mid,nid,invalid)
        with self.assertRaises(Conflict):
            self.book.promote('other',nid,'New prompt')
        self.assertEqual(self.book.queue(self.course),[])
        self.book.promote(self.mid,nid,'Prépare une autre sortie.')
        self.assertEqual(self.book.queue(self.course),[(nid,'Prépare une autre sortie.')])
        with self.assertRaises(Conflict):
            self.book.promote(self.mid,nid,'Another prompt')
        self.assertEqual(self.db.execute('SELECT private_text FROM lm_note').fetchone(),('Private   Name',))
        self.assertNotIn('Private',str(self.book.frozen(self.rid)))

    def test_journal_rewrite_is_blank_requires_confirmation_and_preserves_links(self):
        nid = self.book.observe(self.mid, 'Private note')
        w = self.window()
        w.explorer.checked.add(self.ids['15.1'])
        checks = []

        def fill():
            dialog = self.app.activeModalWidget()
            edits = dialog.findChildren(QPlainTextEdit)
            source = next(e for e in edits if e.isReadOnly())
            rewrite = next(e for e in edits if not e.isReadOnly())
            links, confirm = dialog.findChildren(QCheckBox)
            buttons = dialog.findChild(QDialogButtonBox)
            submit = next(b for b in buttons.buttons() if buttons.buttonRole(b)==buttons.AcceptRole)
            checks.append((source.toPlainText(), rewrite.toPlainText()))
            links.click()
            confirm.click()
            rewrite.setPlainText('PRIVATE NOTE')
            checks.append(submit.isEnabled())
            confirm.click()
            rewrite.setPlainText('Un nouveau projet')
            checks.append(submit.isEnabled())
            confirm.click()
            submit.click()
            if dialog.isVisible():
                dialog.reject()

        QTimer.singleShot(30,fill)
        w.promote.click()
        self.assertEqual(checks,[('Private note',''),False,False])
        self.assertEqual(w.queue.item(0).text(),'Un nouveau projet')
        self.assertFalse(w.promote.isEnabled())
        self.assertEqual(self.db.execute('SELECT * FROM lm_note_link').fetchall(),[(nid,self.ids['15.1'])])

    def test_expiry_never_advances_without_teacher_and_finish_locks_the_run(self):
        w = self.window()
        w.open_console(start=True)
        d = w.console
        d.meeting.anchor -= 301
        d.update_time()
        self.assertIn('Time is up', d.message.text())
        self.assertEqual(d.meeting.position, 1)
        d.repeat.click()
        self.assertEqual(d.meeting.times()[1],300)
        d.skip.click()
        self.assertEqual(d.meeting.position,2)
        self.assertEqual(d.meeting.runs[1][1],'skipped')
        with patch('mission_console.QMessageBox.question',return_value=QMessageBox.Yes):
            d.end.click()
        self.assertIsNone(w.console)
        self.assertTrue(w.live.isEnabled())
        self.assertFalse(w.has_open_meeting)
        self.assertFalse(w.record.isEnabled())
        self.assertTrue(w.note.isEnabled())

    def test_selected_meeting_survives_quit_and_resume(self):
        self.book.start(self.course,self.rid)
        settings = QSettings(str(self.copy.with_suffix('.ini')),QSettings.IniFormat)
        w = self.window(settings)
        w.meetings.setCurrentIndex(w.meetings.findData(self.mid))
        w.live.click()
        d = w.console
        d.sheet.setCurrentRow(3)
        d.toggle.click()
        d.meeting.anchor -= 21
        self.assertTrue(w.close())
        self.assertFalse(w.console)
        reopened = self.window(settings)
        self.assertEqual(reopened.meetings.currentData(),self.mid)
        QTest.keyClick(reopened, Qt.Key_7, Qt.ControlModifier)
        d = reopened.console
        self.assertEqual((d.meeting.position,d.meeting.running), (4,False))
        self.assertEqual(d.meeting.times(), (21,879))
        d.toggle.click()
        self.assertTrue(d.meeting.running)

    def test_keyboard_note_commits_immediately_and_restores_focus(self):
        w = self.window()
        w.live.click()
        d = w.console
        d.activateWindow()
        d.resize(800,560)
        d.toggle.setFocus()
        QTest.qWait(25)
        QTest.keyClick(d, Qt.Key_Space)
        self.assertTrue(d.meeting.running)
        QTest.keyClick(d, Qt.Key_Right, Qt.AltModifier)
        self.assertEqual(d.meeting.position,2)
        d.project.click()
        self.assertTrue(d.projector.isVisible())
        QTest.qWait(25)
        QTest.keyClick(d.projector, Qt.Key_N)
        QTest.qWait(25)
        self.assertFalse(d.projector.isVisible())
        self.assertTrue(d.entry.hasFocus())
        QTest.keyClicks(d.entry,'A private note with spaces and n')
        self.assertTrue(d.meeting.running)
        QTest.keyClick(d.entry, Qt.Key_Return, Qt.ControlModifier)
        self.assertTrue(d.toggle.hasFocus())
        with closing(sqlite3.connect(self.copy)) as db:
            self.assertEqual(db.execute('SELECT private_text,public_prompt,status FROM lm_note').fetchone(),
                             ('A private note with spaces and n',None,'private'))
        self.assertFalse(self.book.queue(self.course))

    def test_projector_sees_only_permitted_text_while_typing(self):
        w = self.window()
        w.require_review.setChecked(True)
        w.live.click()
        d = w.console
        d.sheet.setCurrentRow(5)
        d.project.click()
        p = d.projector
        shown = p.words.toPlainText()
        self.assertIn(d.meeting.step['prompt'],shown)
        self.assertNotIn('30 %',shown)
        self.assertNotIn('PRIVATE COURSE TITLE',shown)
        for item in d.meeting.step['items']:
            self.assertEqual(item['fr'] in shown,item['role']=='prompt')
        self.app.processEvents()
        projected = p.grab().toImage()
        with patch.object(d,'separate_display',return_value=True):
            d.open_note()
            d.entry.setPlainText('NEVER PROJECT THIS')
            d.update_time()
            self.assertTrue(p.isVisible())
            self.assertEqual(p.words.toPlainText(),shown)
            self.assertEqual(p.grab().toImage(), projected)
            d.save.click()
            self.assertTrue(p.isVisible())
            self.assertEqual(p.words.toPlainText(),shown)
            self.assertEqual(p.grab().toImage(), projected)
        d.sheet.setCurrentRow(3)
        self.assertNotIn('Je réserverai à condition',p.words.toPlainText())
        review(self.db,resolve(self.db,self.ids['use-0090']),True,False)
        self.assertFalse(d.present_step())
        self.assertFalse(p.isVisible())
        self.assertEqual(p.words.toPlainText(),'')

    def test_cancel_quit_with_a_draft_or_failed_note_keeps_the_text(self):
        w = self.window()
        w.live.click()
        d = w.console
        d.open_note()
        d.entry.setPlainText('draft')
        with patch('mission_console.QMessageBox.question',return_value=QMessageBox.Cancel):
            self.assertFalse(w.close())
        with patch.object(w.lessons,'observe',side_effect=sqlite3.OperationalError('failure')), \
                patch('mission_views.warning'):
            d.save.click()
        self.assertTrue(d.editing)
        self.assertEqual(d.entry.toPlainText(),'draft')
        d.save.click()
        self.assertTrue(w.close())
