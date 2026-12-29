"""Hands-on planning and facilitation checks on an isolated, synthetic course."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
from unittest.mock import patch

import pymupdf
from PyQt5.QtCore import QDate, QEvent, QPoint, Qt, QTime, QUrl
from PyQt5.QtGui import QMouseEvent, QNativeGestureEvent, QWheelEvent
from PyQt5.QtTest import QSignalSpy, QTest
from PyQt5.QtWidgets import QMessageBox

import import_atlas as importer
from interface_language import configure
from mission_activity_dialog import ActivityEditor
from mission_catalog import resolve, review
from mission_handouts import plan,render
from mission_lessons import Conflict
from mission_meeting import Meeting
from mission_pilot import PAIR_PROMPT, classroom_text
from mission_planning import CLOSING, FREE, REVIEW, WELCOME, goals, Proposal, Review, update_review
from mission_publication import Publication
from mission_schedule import Schedule, schedules, reschedule
from mission_schedule_dialog import ScheduleDialog
from mission_topics import DISCUSSION, TOPICS
from mission_window import Missions
from missions_source import digest
from tests.test_mission_lesson import LessonFixture


class SessionTests(LessonFixture):
    def setUp(self):
        super().setUp()
        configure(None,'en')
        self.addCleanup(configure,None)

    def window(self):
        w = Missions(self.db)
        self.addCleanup(w.close)
        w.resize(800,560)
        w.show()
        w.activateWindow()
        QTest.qWait(30)
        return w

    def test_migrate_journal_without_reimport_and_reassign_legacy_note(self):
        path = self.copy.with_name('older.db')
        with closing(sqlite3.connect(path)) as old:
            for version,checksum,script in importer.migration_scripts()[:4]:
                importer.run_script(old,script)
                old.execute('INSERT INTO lm_migration VALUES (?,?,0)',(version,checksum))
            old.commit()
        before = path.read_bytes()
        self.assertEqual(importer.upgrade_journal(path)['journal'],'planned')
        self.assertEqual(path.read_bytes(),before)
        report = importer.upgrade_journal(path,apply=True)
        self.assertTrue(Path(report['backup']).exists())
        self.assertEqual(importer.upgrade_journal(path)['journal'],'current')
        mid = self.book.start(self.course,self.publish())
        self.db.execute("INSERT INTO lm_note VALUES ('old',?,NULL,'Legacy',NULL,'private',NULL)",(mid,))
        self.db.commit()
        old, = self.book.notes(mid)
        self.assertIsNone(old.position)
        self.book.change_note(old,'Updated',position=2)
        with self.assertRaises(Conflict):
            self.book.change_note(old,'Stale')
        note, = self.book.notes(mid)
        self.assertEqual((note.position,note.text),(2,'Updated'))
        with self.assertRaises(sqlite3.IntegrityError):
            self.book.change_note(note,'Invalid',position=99)
        self.assertEqual(self.book.notes(mid),[note])

    def test_activity_notes_survive_navigation_edit_delete_and_closed_journal(self):
        mid = self.book.start(self.course,self.publish())
        w = self.window()
        w.tabs.setCurrentWidget(w.journal)
        w.live.click()
        d = w.console
        d.sheet.setCurrentRow(2)
        d.open_note()
        d.entry.setPlainText('Before')
        d.save.click()
        self.assertEqual(d.saved_notes.item(0).text(),'Before')
        d.edit_note.click()
        self.assertEqual(d.entry.toPlainText(),'Before')
        d.entry.setPlainText('Updated private observation')
        d.save.click()
        d.next.click()
        self.assertEqual(d.saved_notes.count(),0)
        d.previous.click()
        self.assertEqual(d.saved_notes.item(0).text(),'Updated private observation')
        self.assertNotIn('Updated private observation',str(d.meeting.presentation()))
        with patch('mission_console.QMessageBox.question',return_value=QMessageBox.Yes):
            d.end.click()
        self.assertIn('3 · ',w.notes.item(0).text())
        self.assertIn('Updated private observation',w.notes.item(0).text())
        self.assertTrue(w.live.isEnabled())
        changes = self.db.total_changes
        with patch.object(ScheduleDialog,'exec_',return_value=False) as schedule:
            w.live.click()
            schedule.assert_not_called()
        self.assertTrue(w.console.preview)
        w.console.sheet.setCurrentRow(2)
        self.assertIn('Actual',w.console.timer_card.text())
        self.assertEqual(w.console.saved_notes.item(0).text(),'Updated private observation')
        w.console.close()
        self.assertEqual(self.db.total_changes,changes)
        original = self.book.notes(mid)[0]
        self.book.promote(mid,original.id,'A separate rewrite',[self.ids['15.1']])
        w.refresh_journal(mid)
        with patch('mission_views.QMessageBox.question',return_value=QMessageBox.Yes):
            w.delete_note.click()
        self.assertFalse(self.book.notes(mid))
        self.assertFalse(self.book.queue(self.course))
        self.assertFalse(self.db.execute('SELECT * FROM lm_note_link').fetchall())
        self.assertEqual(self.db.execute('SELECT state FROM lm_meeting').fetchone(),('closed',))

    def test_master_is_atomic_and_does_not_clear_unrelated_resources(self):
        w = self.window()
        preview = self.book.build(self.d,for_review=True)
        dialog = Publication(w,preview)
        dialog.master.click()
        self.assertTrue(all(i.checkState()==Qt.Checked for i in dialog.boxes()))
        dialog.checklist.click()
        self.assertFalse(dialog.detail.isHidden())
        dialog.table.item(0,3).setCheckState(Qt.Unchecked)
        self.assertFalse(dialog.publish.isEnabled() or dialog.master.isChecked())
        dialog.master.click()
        dialog.reject()
        with self.assertRaises(ValueError):
            self.book.build(self.d)
        with self.assertRaises(Conflict):
            self.book.publish(self.d,'stale',reviewed=dialog.originals)
        self.assertFalse(any(resolve(self.db,r.id).eligible for r in dialog.originals))
        self.book.publish(self.d,digest(preview),reviewed=dialog.originals)
        self.assertFalse(resolve(self.db,self.ids['advance']).eligible)

    def test_handout_contents_imposition_arrows_and_zoom(self):
        self.publish()
        w = self.window()
        w.tabs.setCurrentWidget(w.proof)
        p = w.proof
        QTest.qWait(70)
        self.assertEqual(p.tree.topLevelItemCount(),2)
        p.tree.setCurrentItem(p.pages['animator',4])
        self.assertEqual((p.role.currentData(),p.viewer.page),('animator',4))
        p.up.setCurrentIndex(2)
        p.cut.setChecked(True)
        self.assertTrue(p.duplex.isChecked())
        for key,item in p.pages.items():
            role,n = key
            p.tree.setCurrentItem(item)
            self.assertIn(n,p.layouts[role].sheets[p.viewer.page])
            self.assertTrue(p.viewer.mark.isVisible())
        p.up.setCurrentIndex(0)
        self.assertTrue(p.viewer.mark.isHidden())
        p.tree.setCurrentItem(p.pages['participant',2])
        view = p.viewer
        view.setFocus()
        QTest.keyClick(view,Qt.Key_Right)
        self.assertEqual(view.page,3)
        QTest.keyClick(view,Qt.Key_Up)
        self.assertEqual(view.page,2)
        p.next.click()
        self.assertEqual(p.tree.currentItem(),p.pages['participant',3])
        viewport = view.viewport()
        pos = viewport.rect().center()
        wheel = QWheelEvent(pos,viewport.mapToGlobal(pos),QPoint(),QPoint(0,120),
                            Qt.NoButton,Qt.NoModifier,Qt.NoScrollPhase,False)
        magnified = QSignalSpy(view.magnification)
        self.app.sendEvent(viewport,wheel)
        self.assertTrue(magnified.wait(1500))
        self.assertAlmostEqual(view.zoom,1.2)
        local = view.image.mapFrom(viewport,pos)
        event = QNativeGestureEvent(Qt.ZoomNativeGesture,local,pos,viewport.mapToGlobal(pos),0.5,1,0)
        self.app.sendEvent(view.image,event)
        self.assertTrue(magnified.wait(1500))
        self.assertAlmostEqual(view.zoom,1.8)
        bar = view.verticalScrollBar()
        bar.setValue(bar.maximum()//2)
        y = bar.value()
        local = view.image.mapFrom(viewport,pos)
        QTest.mousePress(view.image,Qt.LeftButton,pos=local)
        move = QMouseEvent(QEvent.MouseMove,local-QPoint(0,12),viewport.mapToGlobal(pos-QPoint(0,12)),
                           Qt.NoButton,Qt.LeftButton,Qt.NoModifier)
        self.app.sendEvent(view.image,move)
        QTest.mouseRelease(view.image,Qt.LeftButton,pos=local)
        self.assertEqual(bar.value(),y+12)
        p.fit.click()
        self.assertEqual(view.zoom,1)

    def test_host_agenda_and_two_dates_for_one_edition(self):
        goals_ = tuple(goals(self.db))
        proposal = Proposal(goals_,90,Review(goals_[0].context,10))
        _,lesson = self.book.create('Private title',self.course,proposal=proposal)
        self.d = self.book.draft(lesson)
        self.assertEqual((self.d.steps[0].activity_id,self.d.steps[-1].activity_id),(WELCOME,CLOSING))
        self.assertEqual([s.minutes for s in self.d.steps if s.activity_id==FREE],[30])
        self.assertEqual(sum(s.minutes for s in self.d.steps),90)
        rid = self.publish()
        packet = self.book.frozen(rid)
        details = Schedule.from_local(datetime(2027,2,4,18,30),95,'Salle des Érables','America/Denver')
        second = Schedule.from_local(datetime(2027,6,4,18,30),90,'La terrasse','America/Denver')
        a,b = [self.book.start(self.course,rid,details=d,scheduled=True) for d in (details,second)]
        self.assertEqual(schedules(self.db,rid),{a:details,b:second})
        for role in ('participant','animator'):
            for english in (False,True):
                result = render(plan(packet,role,4,True,english,duplex=True,meeting=details))
                with pymupdf.open(stream=result,filetype='pdf') as doc:
                    cover = ' '.join(doc[0].get_text().split())
                    all_text = ' '.join(' '.join(p.get_text() for p in doc).split())
                for value in ('2027-02-04','18:30 MST','95 min','Salle des Érables'):
                    self.assertIn(value,cover)
                self.assertNotIn('La terrasse',all_text)
                self.assertEqual('Bonjour et bienvenue' in all_text,role=='animator')
                self.assertEqual('Quel sujet vous tente' in all_text,role=='animator')
                self.assertIn('Free conversation' if english else 'Conversation libre',all_text)
                for level in ('A2','B1','B2'):
                    self.assertIn(level,all_text)
                for question in DISCUSSION[goals_[0].context.key]:
                    self.assertIn(question,all_text)
        self.assertEqual(self.book.frozen(rid),packet)
        reschedule(self.book,rid,b,second,details)
        with self.assertRaises(Conflict):
            reschedule(self.book,rid,b,second,details)
        session = Meeting(self.book,a,start=True)
        session.finish()
        with self.assertRaises(Conflict):
            reschedule(self.book,rid,a,details,second)

    def test_manual_sample_and_legacy_agendas_preserve_material_and_review_time(self):
        for sample in (True,False):
            _,lesson = self.book.create('Hosted',self.course,sample=sample)
            steps = self.book.draft(lesson).steps
            self.assertEqual((steps[0].activity_id,steps[-1].activity_id),(WELCOME,CLOSING))
            self.assertEqual([s.minutes for s in steps if s.activity_id==FREE],[30])
            if sample:
                self.assertEqual([s.minutes for s in steps if s.activity_id==self.ids['retell']],[10])
                self.assertEqual(sum(s.minutes for s in steps),90)
        review = Review(goals(self.db)[0].context,10)
        before,_ = update_review(self.book,self.d,review)
        after = self.book.add_host_steps(before,True)
        self.assertEqual([s.minutes for s in after.steps if s.activity_id==REVIEW],[10])
        self.assertEqual(sum(s.minutes for s in after.steps),90)
        self.assertEqual([(s.position+1,s.resource_id) for s in before.selections],
                         [(s.position,s.resource_id) for s in after.selections])

    def test_publication_after_scheduling_starts_with_new_edition(self):
        rid = self.publish()
        when = Schedule.from_local(datetime(2027,2,4,18,30),90,'Room A','America/Denver')
        self.book.start(self.course,rid,details=when,scheduled=True)
        draft = self.book.add_host_steps(self.book.draft(self.lesson),True)
        w = self.window()
        w.tabs.setCurrentWidget(w.agenda)
        def accept(dialog):
            dialog.master.click()
            return True
        with patch.object(Publication,'exec_',accept):
            w.publish()
        self.assertEqual(w.proof.revision.currentData(),draft.id)
        self.assertIsNone(w.proof.meeting_info)
        with pymupdf.open(stream=w.proof.data,filetype='pdf') as doc:
            self.assertNotIn('Room A',doc[0].get_text())

    def test_console_previews_and_journal_schedules_without_starting(self):
        w = self.window()
        w.tabs.setCurrentWidget(w.journal)
        for published in (False,True):
            if published:
                self.publish()
                w.load_lesson()
            changes = self.db.total_changes
            with patch.object(ScheduleDialog,'exec_',return_value=False) as schedule:
                w.live.click()
                schedule.assert_not_called()
            self.assertTrue(w.console.preview)
            self.assertTrue(w.console.toggle.isHidden() and w.console.project.isHidden())
            self.assertFalse(w.console.toggle.command.isEnabled())
            self.assertIn('Preview' if published else 'draft',w.console.message.text())
            w.console.next.click()
            self.assertEqual(w.console.meeting.position,2)
            w.console.sheet.setCurrentRow(len(self.d.steps)-1)
            self.assertFalse(w.console.next.isEnabled())
            w.console.close()
            self.assertEqual(self.db.total_changes,changes)
        def fill(dialog):
            dialog.location.setText('Salle 2')
            dialog.submit()
            return True
        with patch.object(ScheduleDialog,'exec_',fill):
            w.schedule.click()
        self.assertIs(w.tabs.currentWidget(),w.journal)
        self.assertTrue(w.meet.isVisible())
        self.assertIsNone(w.console)
        w.live.click()
        self.assertFalse(w.console.preview or w.console.meeting.running)
        self.assertEqual(w.console.toggle.text(),'Start')
        w.console.close()
        self.assertEqual(self.db.execute('SELECT state FROM lm_meeting').fetchall(),[('scheduled',)])
        w.live.click()
        w.console.toggle.click()
        self.assertTrue(w.console.meeting.running)
        w.console.toggle.click()
        self.assertEqual(w.console.toggle.text(),'Resume')
        w.console.close()

    def test_calendar_text_and_quarter_hours(self):
        rid = self.publish()
        w = self.window()
        dialog = ScheduleDialog(w)
        dialog.show()
        dialog.location.setText('Salle 1')
        self.assertEqual(dialog.time.currentText(),'10:00 AM')
        self.assertFalse(dialog.time.isEditable())
        self.assertEqual([dialog.time.itemData(i) for i in range(dialog.time.count())],
                         [QTime(h,m) for h in range(24) for m in (0,15,30,45)])
        day = dialog.day
        day.text.selectAll()
        QTest.keyClicks(day.text,'2027-02-29')
        self.assertFalse(dialog.save.isEnabled())
        day.text.selectAll()
        QTest.keyClicks(day.text,'2027-02-15')
        day.button.click()
        QTest.qWait(20)
        self.assertTrue(day.calendar.isVisible())
        self.assertEqual(day.calendar.selectedDate(),QDate(2027,2,15))
        QTest.keyClick(day.calendar.focusWidget(),Qt.Key_Right)
        QTest.keyClick(day.calendar.focusWidget(),Qt.Key_Return)
        self.assertEqual(day.text.text(),'2027-02-16')
        self.assertFalse(day.popup.isVisible())
        dialog.time.setCurrentIndex(dialog.time.findData(QTime(14,45)))
        dialog.submit()
        details = schedules(self.db,rid)[dialog.mid]
        self.assertIn('2027-02-16  14:45',details.stamp)
        other = ScheduleDialog(w,mid=dialog.mid)
        self.assertEqual(other.time.currentText(),'2:45 PM')
        other.reject()

    def test_editing_legacy_time_preserves_it_until_a_quarter_hour_is_chosen(self):
        rid = self.publish()
        old = Schedule.from_local(datetime(2027,4,3,9,37),90,'Room A','America/Denver')
        mid = self.book.start(self.course,rid,details=old,scheduled=True)
        w = self.window()
        dialog = ScheduleDialog(w,mid=mid)
        self.assertEqual(dialog.time.currentIndex(),-1)
        self.assertIn('9:37 AM',dialog.time.placeholderText())
        dialog.location.setText('Room B')
        dialog.submit()
        self.assertEqual(schedules(self.db,rid)[mid].starts_at,old.starts_at)
        configure(None,'fr')
        dialog = ScheduleDialog(w,mid=mid)
        dialog.time.setCurrentIndex(dialog.time.findData(QTime(10,15)))
        self.assertEqual(dialog.time.currentText(),'10:15')
        dialog.submit()
        self.assertIn('10:15',schedules(self.db,rid)[mid].stamp)

    def test_schedule_dialog_updates_pdf_and_selected_run(self):
        rid = self.publish()
        w = self.window()
        w.tabs.setCurrentWidget(w.journal)
        def choose_date(dialog):
            dialog.day.text.setText('2027-02-18')
            self.assertTrue(dialog.save.isEnabled())
            dialog.submit()
            return True
        with patch.object(ScheduleDialog,'exec_',choose_date):
            w.schedule.click()
        first = w.meetings.currentData()
        self.assertTrue(schedules(self.db,rid)[first].pending)
        self.assertIn('Edit meeting',w.schedule.text())
        w.tabs.setCurrentWidget(w.proof)
        self.assertIn('To be confirmed',w.proof.meeting.text())
        with patch('mission_views.QMessageBox.question',return_value=QMessageBox.No) as confirm:
            w.proof.write()
            confirm.assert_called_once()
        w.proof.journal_link.click()
        self.assertIs(w.tabs.currentWidget(),w.journal)
        def fill(dialog):
            self.assertEqual(dialog.day.date(),QDate(2027,2,18))
            dialog.day.setDate(QDate(2027,2,20))
            self.assertTrue(dialog.save.isEnabled())
            dialog.location.setText('La bibliothèque')
            dialog.submit()
            return True
        with patch.object(ScheduleDialog,'exec_',fill):
            w.schedule.click()
        self.assertEqual(w.meetings.currentData(),first)
        self.assertEqual(len(schedules(self.db,rid)),1)
        w.tabs.setCurrentWidget(w.proof)
        self.assertEqual(w.proof.meeting_info,schedules(self.db,rid)[first])
        with pymupdf.open(stream=w.proof.data,filetype='pdf') as doc:
            self.assertIn('La bibliothèque',doc[0].get_text())
            self.assertIn('2027-02-20',doc[0].get_text())
            self.assertIn('10:00',doc[0].get_text())
        w.proof.journal_link.click()
        w.meetings.setCurrentIndex(w.meetings.findData(None))
        with patch.object(ScheduleDialog,'exec_',choose_date):
            w.schedule.click()
        self.assertNotEqual(w.meetings.currentData(),first)
        w.meetings.setCurrentIndex(w.meetings.findData(first))
        self.assertEqual(w.meetings.currentData(),first)
        w.tabs.setCurrentWidget(w.journal)
        w.meet.click()
        self.assertTrue(w.console.meeting.running)
        self.assertEqual(w.console.meeting.id,first)
        w.console.close()

    def test_explorer_examples_show_sources_use_and_local_status(self):
        w = self.window()
        w.require_review.setChecked(True)
        ex = w.explorer
        ex.all.setChecked(True)
        ex.kind.setCurrentIndex(ex.kind.findData('example'))
        sources = set()
        for row in range(ex.results.rowCount()):
            ex.results.setCurrentCell(row,0)
            text = ex.details.toPlainText()
            self.assertIn('In class',text)
            self.assertIn('Preview',text)
            if 'Connector examples' in text:
                sources.add('connector')
            if 'Conversation patterns' in text:
                sources.add('pattern')
        self.assertEqual(sources,{'connector','pattern'})
        for cleared,label in [(False,'Private'),(True,'Ready')]:
            review(self.db,resolve(self.db,self.example),True,cleared)
            ex.fill(self.example)
            self.assertIn(label,ex.details.toPlainText())
            self.assertEqual(ex.results.item(ex.results.currentRow(),2).text(),label)

    def test_discussion_prompts_cover_all_contexts_and_travel(self):
        for key in (*TOPICS,'next-year','general'):
            self.assertEqual(len(DISCUSSION[key]),3)
            self.assertTrue(all(q.count('?')>=2 for q in DISCUSSION[key]))
        hosted = self.book.add_host_steps(self.d,True)
        free = next(s for s in hosted.steps if s.activity_id==FREE)
        for question in DISCUSSION['next-year']:
            self.assertIn(question,free.prompt)
            self.assertIn(question,free.prompt_en)

    def test_find_links_preserves_list_and_attaches_only_the_highlighted_example(self):
        w = self.window()
        ex = w.explorer
        ex.all.setChecked(True)
        ex.kind.setCurrentIndex(ex.kind.findData('use'))
        ex.journal_checks.setChecked(True)
        ex.fill(self.ids['use-0088'])
        for i in range(ex.results.rowCount()):
            ex.results.item(i,0).setCheckState(Qt.Checked)
        ex.checked.add(self.ids['15.1'])
        def state():
            return (ex.selected(),set(ex.checked),list(ex.matches),ex.last,len(ex.history),
                    ex.results.verticalScrollBar().value())
        before = state()
        panel = ex.related_pane
        ex.related.click()
        self.assertEqual(panel.currentIndex(),1)
        self.assertEqual(state(),before)
        panel.done.click()
        self.assertEqual(state(),before)
        ex.related.click()
        example = next(i for i in range(panel.list.count())
                       if panel.list.item(i).data(Qt.UserRole).resource.id==self.example)
        panel.list.setCurrentRow(example)
        index = next(i for i,c in enumerate(panel.detail.choices) if c.template[1]=='model')
        panel.detail.anchorClicked.emit(QUrl(f'plan:{index}'))
        self.assertEqual(len(w.current.steps),len(self.d.steps)+1)
        self.assertEqual(set(w.current.selections)-set(self.d.selections),
                         {s for s in w.current.selections if s.resource_id==self.example})
        self.assertEqual(len(w.current.selections),len(self.d.selections)+1)
        self.assertEqual(state(),before)
        self.assertEqual(panel.currentIndex(),0)
        w.tabs.setCurrentWidget(w.agenda)
        self.assertEqual(w.items.currentItem().data(Qt.UserRole).resource_id,self.example)
        w.find_links.click()
        self.assertEqual(w.activity_links.currentIndex(),1)
        self.assertIs(w.tabs.currentWidget(),w.agenda)
        w.activity_links.done.click()
        self.assertEqual(w.steps.currentRow(),len(self.d.steps))
        self.assertEqual(ex.checked,before[1])

    def test_shared_handout_wording_preserves_teacher_edits(self):
        for prompt in PAIR_PROMPT:
            original = prompt+'  ·  15.1'
            self.assertNotEqual(classroom_text(original),original)
            self.assertTrue(classroom_text(original).endswith('  ·  15.1'))
            edited = original+' « À ton tour ! »'
            self.assertEqual(classroom_text(edited),edited)
        custom = 'Compare the six words on the speaker card with this list.'
        self.assertEqual(classroom_text(custom),custom)

    def test_live_cue_is_only_in_animator_packet_and_private_console(self):
        w = self.window()
        w.tabs.setCurrentWidget(w.agenda)
        cue = 'Après la réponse, annoncez que le musée ferme à midi.'
        def edit(dialog):
            dialog.cue.setPlainText(cue)
            dialog.note.setPlainText('Private planning reminder')
            return True
        with patch.object(ActivityEditor,'exec_',edit):
            w.edit_step()
        self.d = w.current
        rid = self.publish()
        packet = self.book.frozen(rid)
        for role in ('participant','animator','speaker','partner'):
            layout = plan(packet,role,english=True)
            with pymupdf.open(stream=render(layout),filetype='pdf') as doc:
                text = ' '.join(' '.join(p.get_text() for p in doc).split())
            self.assertNotIn('Private planning reminder',text)
            self.assertNotIn('swap roles and sheets',text.lower())
            self.assertNotIn('separate card',text.lower())
            self.assertEqual(cue in text,role=='animator')
            self.assertEqual('30 %' in text,role=='animator')
        mid = self.book.start(self.course,rid)
        w.load_lesson()
        w.open_console()
        self.assertEqual(w.console.meeting.id,mid)
        self.assertIn(cue,w.console.directions.toPlainText())
        self.assertNotIn(cue,str(w.console.meeting.presentation()))
        w.console.sheet.setCurrentRow(5)
        self.assertIn('30 %',w.console.directions.toPlainText())
        self.assertNotIn('30 %',str(w.console.meeting.presentation()))
        w.console.close()
