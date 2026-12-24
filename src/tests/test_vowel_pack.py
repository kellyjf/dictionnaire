from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from PyQt5.QtCore import QByteArray

from build_pronunciation_pack import build, phones
from voyelles.lab import QApplication, Lab, microphone_format
from voyelles import listening
from voyelles.pack import PackBrowser, read_pack


class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'dictionary.db'
        self.path = root / 'pronunciation_pack.db'
        with closing(sqlite3.connect(self.source)) as db:
            db.executescript("""
                CREATE TABLE lexemes(id INTEGER PRIMARY KEY, lemme, categorie);
                CREATE TABLE prononciations(id INTEGER PRIMARY KEY, lexeme_id, api);
                CREATE TABLE sens(id INTEGER PRIMARY KEY, lexeme_id, exemple);
                CREATE TABLE details_sens(sens_id,niveau_cecr);
                CREATE TABLE traductions(sens_id,anglais);
                CREATE TABLE frequencies(word,rank);
            """)
            for i, (word, ipa) in enumerate([('lit','li'),('lu','ly'),('loup','lu'),
                                             ('pain','pɛ̃'),('pont','pɔ̃'),('rue','ʁy'),('roue','ʁu')], 1):
                db.execute("INSERT INTO lexemes VALUES(?,?,'nom')", (i,word))
                db.execute("INSERT INTO prononciations VALUES(?,?,?)", (i,i,ipa))
                db.execute("INSERT INTO sens VALUES(?,?,'Example')", (i,i))
                db.execute('INSERT INTO details_sens VALUES(?,?)', (i,'A1' if i < 3 else 'B1'))
                db.execute('INSERT INTO traductions VALUES(?,?)', (i,word))
                db.execute('INSERT INTO frequencies VALUES(?,?)', (word,i*200))
            db.execute("INSERT INTO prononciations VALUES(8,6,'ʁu')")
            db.commit()
        build(self.source, self.path)
        self.lab = Lab(root/'trainer.db')
        self.addCleanup(self.lab.close)
        self.lab.play_key = Mock()
        self.browser = PackBrowser(self.lab)
        self.addCleanup(self.browser.reject)
        self.browser.show()

    def test_extraction_and_safety(self):
        self.assertEqual(phones('/pwa.sɔ̃/'), tuple('pwas')+('ɔ̃',))
        self.assertEqual(phones('/t(ə)/'), ())
        groups = read_pack(self.path)
        self.assertEqual(len(groups), 6)
        self.assertIn(['loup', 'roue'], [[w.word for w in ws] for _, _, ws in groups])
        self.assertFalse(any(w.word == 'rue' for _, _, ws in groups for w in ws))
        with self.assertRaises(ValueError):
            build(self.source, self.source)
        self.assertFalse(self.browser.load_pack(self.source))
        self.assertEqual(len(self.browser.groups), 6)

    def test_filter_quiz_and_replay(self):
        b = self.browser
        b.level.setCurrentIndex(1)
        self.assertEqual(len(b.matches), 1)
        b.level.setCurrentIndex(0)
        b.frequency.setCurrentIndex(1)
        self.assertEqual(len(b.matches), 1)
        b.frequency.setCurrentIndex(0)
        b.kind.setCurrentText('Three-way')
        self.assertEqual([w.word for w in b.words], ['lit','lu','loup'])
        self.assertFalse(b.buttons[0].isEnabled())
        self.assertTrue(b.shadow.isHidden())
        b.listen.click()
        wanted = b.words[b.target].word
        b.buttons[b.target].click()
        self.assertTrue(b.details[0].isVisible())
        self.assertTrue(b.shadow.isVisible())
        with patch.object(self.lab, 'open_rhythm') as launch:
            b.shadow.click()
            launch.assert_called_once_with(sentence=b.words[b.target].example)
        b.buttons[(b.target+1)%3].click()
        b.listen.click()
        self.lab.play_key.assert_called_with(wanted, literal=True)
        self.assertEqual((b.hits,b.total), (1,1))
        b.search.setText('absent')
        self.assertFalse(b.next.isEnabled())

    def test_no_voice_before_dialog_and_retry(self):
        b = self.browser
        b.hide()
        self.lab.play_key.return_value = False
        b.begin(False)
        self.assertIn('unavailable', b.note.text())
        self.assertFalse(b.buttons[0].isEnabled())
        b.answer(b.target)
        self.assertEqual(b.routine_answers, [])
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM listening_progress').fetchone()[0], 0)
        self.lab.play_key.return_value = True
        b.listen.click()
        b.buttons[b.target].click()
        self.assertEqual(b.routine_answers, [True])
        self.lab.show_history()
        self.assertIn('1/1 correct', self.lab.pack_progress.text())
        self.assertIn('0 words due', self.lab.pack_progress.text())
        self.assertFalse(self.lab.review_words.isHidden())

    def test_missed_word_appears_in_progress(self):
        b = self.browser
        b.listen.click()
        b.buttons[(b.target + 1) % len(b.words)].click()
        self.lab.show_history()
        self.assertIn('0/1 correct', self.lab.pack_progress.text())
        self.assertIn('1 word due', self.lab.pack_progress.text())

    def test_record_and_cleanup(self):
        b = self.browser
        b.activity.setCurrentIndex(1)
        mic, stream = Mock(), Mock()
        stream.readAll.return_value = QByteArray(bytes(32))
        with patch('voyelles.pack.devices.start_input', return_value=(mic,stream,microphone_format(16000))):
            b.record.click()
            for _ in range(30):
                b.capture()
            self.assertTrue(b.replay.isEnabled())
            mic.stop.assert_called_once()
            b.record.click()
            b.reject()
            self.assertEqual(mic.stop.call_count, 2)
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM samples').fetchone()[0], 0)

    def test_assessment(self):
        b = self.browser
        b.assess.click()
        self.assertEqual(len(b.session), 6)
        self.assertFalse(b.rows.isEnabled())
        b.next.click()
        b.listen.click()
        b.buttons[(b.target+1)%len(b.words)].click()
        b.buttons[b.target].click()
        b.next.click()
        for _ in range(4):
            b.buttons[b.target].click()
            b.next.click()
        self.assertIn('4/5 correct', b.message.text())
        self.assertIn('1 skipped', b.message.text())
        self.assertTrue(b.rows.isEnabled())
        self.assertEqual(self.lab.db.execute('SELECT sum(attempts),sum(hits) FROM listening_progress').fetchone(), (5,4))
        b.review.click()
        self.assertTrue(b.session)
        b.end.click()
        self.assertFalse(b.session)
        self.assertEqual(self.lab.db.execute('SELECT sum(attempts) FROM listening_progress').fetchone()[0], 5)

    def test_spacing_and_new_words(self):
        db = self.lab.db
        groups = [g for g in self.browser.groups if g[1]=='i – y']
        _, contrast, words = groups[0]
        for i, days in enumerate([1,3,7,14,30,30]):
            now = i*86400*31
            db.execute(*listening.result(contrast, words[0], True, now))
            self.assertEqual(db.execute('SELECT due FROM listening_progress').fetchone()[0], now+days*86400)
        db.execute(*listening.result(contrast, words[1], True, now))
        self.assertEqual(listening.plan(db, groups, False, now=now), [])
        db.execute(*listening.result(contrast, words[0], False, now))
        self.assertEqual(listening.plan(db, groups, False, now=now), [(0,0)])
        other = [w._replace(word=w.word+'x') for w in words]
        groups.append(('Oral vowels', contrast, other))
        plan = listening.plan(db, groups, False, now=now)
        self.assertEqual([i for i,j in plan], [0,1])
        self.assertEqual(db.execute('SELECT streak FROM listening_progress WHERE word=?',
                                    (words[0].word,)).fetchone()[0], 0)
