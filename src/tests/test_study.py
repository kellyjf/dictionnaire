import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtTest import QTest

from cards import Editor, cut, selected_card
from gui import QApplication, Dictionary
from storage import initialize_schema
from study import Study


def card(n):
    return dict(kind='Dialogue', front=f'____ {n}', back='y', context=f'C{n}')


class Schedule(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name)/'learning.db'
        self.store = Study(self.path)
        self.addCleanup(self.store.db.close)
        self.ids = [self.store.save(card(i)) for i in range(12)]

    def test_batch_persistence_and_consecutive_successes(self):
        s = self.store
        s.start()
        first = []
        for _ in range(10):
            cid = s.next_card('learning')['id']
            first.append(cid)
            s.rate(cid, True)
        self.assertEqual(set(first), set(self.ids[:10]))
        next_id = s.next_card('learning')['id']
        s.rate(next_id, False)
        self.assertEqual(s.get(next_id)['streak'], 0)
        s.start()
        s.db.close()
        s = Study(self.path)
        self.addCleanup(s.db.close)
        for _ in range(29):
            s.rate(s.next_card('learning')['id'], True)
        self.assertEqual(s.next_card('learning')['id'], next_id)
        for _ in range(2):
            s.rate(next_id, True)
        self.assertIsNone(s.next_card('learning'))
        self.assertEqual(s.get(11)['phase'], 'new')
        s.start()
        self.assertEqual(s.next_card('learning')['batch'], 2)

    def test_interval_and_undo(self):
        s = self.store
        s.start([1])
        for i in range(4):
            review = s.rate(1, True, now=100)
        self.assertEqual(s.get(1)['due'], 72100)
        s.undo(review)
        self.assertEqual(s.get(1)['streak'], 3)
        s.rate(1, True, now=100)
        self.assertIsNone(s.next_card('active', 72099))
        self.assertIsNone(s.next_card('active', 72100, 'C1'))
        self.assertEqual(s.next_card('active', 72100, 'C0')['id'], 1)
        with self.assertRaises(ValueError):
            s.rate(1, False, now=101)
        s.rate(1, True, now=73000)
        self.assertEqual(s.get(1)['due'], 73000+25*3600)
        s.rate(1, False, now=s.get(1)['due'])
        self.assertEqual(s.get(1)['hours'], 20)
        for _ in range(25):
            s.rate(1, True, now=s.get(1)['due'])
        self.assertEqual(s.get(1)['hours'], 2000)
        s.rate(1, False, now=s.get(1)['due'])
        self.assertEqual(s.get(1)['hours'], 1500)

    def test_settings_and_edits(self):
        s = self.store
        with self.assertRaises(ValueError):
            s.configure(dict(minimum=30))
        s.configure(dict(minimum=1, initial=2, maximum=8, streak=1, batch=1, increase=50))
        s.start([3,4])
        s.rate(3, True, now=0)
        s.rate(3, True, now=7200)
        s.save(card(100), [('concept', '37', 'en et y')], 3)
        self.assertEqual(s.get(3)['hours'], 3)
        self.assertEqual(s.get(4)['phase'], 'new')
        self.assertEqual(s.links(3)[0]['ref'], '37')
        self.assertEqual(s.db.execute('SELECT count(*) FROM reviews').fetchone()[0], 2)
        with s.db:
            s.db.execute('UPDATE cards SET suspended=1 WHERE id=3')
        self.assertIsNone(s.next_card('active', 50000))


class StudyGUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        self.w = Dictionary(db)
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def test_cloze_and_keyboard(self):
        w = self.w
        self.assertEqual(cut('🙂 y et y', 8, 9), ('🙂 y et ____', 'y'))
        w.detail.setHtml('<p><b>Exemple</b> &nbsp;Il y pense et il y tient.</p>')
        cursor = w.detail.document().find('y tient')
        cursor.setPosition(cursor.selectionStart())
        cursor.movePosition(cursor.Right, cursor.KeepAnchor)
        w.detail.setTextCursor(cursor)
        data = selected_card(w.detail)
        self.assertEqual(data['front'], 'Il y pense et il ____ tient.')
        editor = Editor(w, data)
        editor.commit()
        w.tabs.setCurrentWidget(w.learning)
        w.learning.begin()
        self.app.processEvents()
        QTest.keyClick(w.learning.text, Qt.Key_Right)
        self.assertEqual(w.study.get(1)['streak'], 0)
        for _ in range(4):
            QTest.keyClick(w.learning.text, Qt.Key_Space)
            QTest.keyClick(w.learning.text, Qt.Key_Right)
        self.assertEqual(w.study.get(1)['phase'], 'active')
        w.learning.revert()
        self.assertEqual(w.study.get(1)['streak'], 3)

    def test_card_picture_and_separate_audio(self):
        from card_media import Attachment
        from PyQt5.QtGui import QImage
        from PyQt5.QtCore import QBuffer, QIODevice
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        image = QImage(40, 30, QImage.Format_RGB32)
        image.fill(Qt.red)
        image.save(buf, 'PNG')
        files = dict(picture=('red.png',bytes(buf.data())),
                     front=('clue.wav',b'first'),back=('answer.wav',b'second'))
        w = self.w
        editor = Editor(w, dict(kind='Libre', back='rouge'))
        for control in editor.findChildren(Attachment):
            control.update_file(files[control.slot])
        editor.commit()
        self.assertEqual(w.study.media(editor.cid),files)
        w.study.configure(dict(audio=1,answer_audio=1))
        w.tabs.setCurrentWidget(w.learning)
        with patch.object(w, 'play_clip') as play:
            w.learning.begin()
            play.assert_called_once_with(files['front'])
            self.assertIn('card:picture',w.learning.text.toHtml())
            self.assertNotIn('rouge',w.learning.text.toPlainText())
            w.learning.flip()
            play.assert_called_with(files['back'])
            self.assertIn('rouge',w.learning.text.toPlainText())
            w.learning.grade(True)
        card = dict(w.study.get(editor.cid))
        edit = Editor(w,card,cid=editor.cid)
        for control in edit.findChildren(Attachment):
            if control.slot != 'picture':
                control.clear.click()
        edit.commit()
        self.assertEqual(w.study.media(editor.cid),{'picture':files['picture']})
        self.assertEqual(dict(w.study.get(editor.cid)),card)
        with self.assertRaises(ValueError):
            w.study.save(card,cid=editor.cid,media={})
        self.assertEqual(w.study.media(editor.cid),{'picture':files['picture']})

    def test_dialogues_and_filter(self):
        w = self.w
        w.tabs.setCurrentWidget(w.library)
        w.library.demo()
        w.library.demo()
        self.assertEqual(w.library.cards.count(), 10)
        w.library.search.setText('organiser une sortie')
        w.library.learn()
        self.assertEqual(w.learning.card['context'], 'Organiser une sortie')
        self.assertEqual(w.study.db.execute("SELECT count(*) FROM cards WHERE phase='learning'").fetchone()[0], 2)
        self.assertIsNone(w.grammar)

    def test_local_grammar_if_present(self):
        path = Path(__file__).resolve().parents[2]/'sources/grammar.db'
        if not path.exists():
            self.skipTest('Local grammar source absent')
        w = Dictionary(self.w.db, grammar_path=path)
        self.addCleanup(w.close)
        w.jump(QUrl('example/9731'))
        with patch.object(w, 'edit_card') as save:
            w.grammar_page.suggest()
            data, links = save.call_args.args
            self.assertEqual(data['back'], 'en')
            self.assertTrue(any(link[1] == '37' for link in links))
        w.grammar_page.flag.click()
        w.grammar_page.suggest(flag=True)
        self.assertEqual(w.study.db.execute('SELECT count(*) FROM cards').fetchone()[0],1)
        self.assertFalse(w.grammar_page.flag.isEnabled())
        with self.assertRaises(sqlite3.OperationalError):
            w.grammar.execute('CREATE TABLE prohibited(x)')
