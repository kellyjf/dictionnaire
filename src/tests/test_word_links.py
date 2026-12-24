import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QUrl
from gui import QApplication, Dictionary
import families
from phonetics import Sounds, phones, rhyme
from storage import initialize_schema, save


class WordLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        self.db = db
        for word, ipa in [('poisson', '/pwa.sɔ̃/'), ('poison', '/pwazɔ̃/'),
                          ('verre', '/vɛʁ/'), ('vert', '/vɛʁ/'), ('mer', '/mɛʁ/'),
                          ('rue', '/ʁy/'), ('roue', '/ʁu/'), ('parler', '/paʁle/')]:
            verb = word == 'parler'
            senses = [dict(sense_id=i, gloss=pattern, example='Je parle.', register='courant',
                           synonyms=[], antonyms=[], near_synonyms=[], collocations=[],
                           valences=[dict(construction=pattern, example='Je parle à Pierre.')] if verb else [])
                      for i, pattern in enumerate(['parler à qqn', 'parler de qqch'] if verb else [word], 1)]
            entry = dict(lemma=word, part_of_speech='verbe' if verb else 'nom', gender=None,
                         feminine_forms=[], plural_forms=[], feminine_plural_forms=[],
                         ipa=[ipa], collocations=[], senses=senses)
            save(db, word, [entry], 'test', 0)

    def window(self):
        w = Dictionary(self.db)
        self.addCleanup(w.close)
        w.show()
        self.app.processEvents()
        return w

    def test_sound_groups(self):
        sounds = Sounds(self.db)
        self.assertEqual(len(phones('/pwa.sɔ̃/')), 5)
        self.assertEqual(rhyme(phones('/a.muʁ/')), ('u', 'ʁ'))
        self.assertEqual(sounds.groups(1, 'poisson', sounds.forms[1][0])['Paires minimales'][0][2],
                         'Voisement')
        groups = sounds.groups(3, 'verre', sounds.forms[3][0])
        self.assertEqual(groups['Homophones'][0][0][1], 'vert')
        self.assertEqual(groups['Rimes'][0][0][1], 'mer')
        self.assertEqual(sounds.groups(6, 'rue', sounds.forms[6][0])['Paires minimales'][0][0][1],
                         'roue')

    def test_valence_links_across_senses(self):
        w = self.window()
        nav = w.sense_pane.nav
        w.follow('poison')
        self.assertFalse(nav.isTabVisible(5))
        w.follow('parler')
        self.assertGreater(nav.tabRect(5).width(), 0)
        nav.setCurrentIndex(5)
        self.assertIn('parler à qqn', w.detail.toPlainText())
        self.assertIn('Je parle à Pierre.', w.detail.toPlainText())
        link = w.detail.document().find('2 · parler de qqch').charFormat().anchorHref()
        w.detail.anchorClicked.emit(QUrl(link))
        self.assertEqual(w.table.currentRow(), 1)
        self.assertEqual(nav.currentIndex(), 5)

    def test_pair_pause_and_cancel(self):
        from PyQt5.QtCore import QProcess
        from PyQt5.QtTest import QTest
        w = self.window()
        with patch('gui.command', return_value=('mock', [])) as command, patch.object(w.voice, 'start'):
            w.speak('poisson', then='poison')
            self.assertFalse(w.pair_pause.isActive())
            w.voice_finished(0, QProcess.NormalExit)
            self.assertTrue(w.pair_pause.isActive())
            self.assertEqual(w.pair_pause.interval(), 1000)
            w.silence()
            self.assertFalse(w.pair_pause.isActive())
            self.assertIsNone(w.next_word)
            w.pair_pause.setInterval(20)
            w.speak('poisson', then='poison')
            w.voice_finished(0, QProcess.NormalExit)
            QTest.qWait(80)
            self.assertEqual([c.args[1] for c in command.call_args_list],
                             ['poisson', 'poisson', 'poison'])

    def test_listening_card(self):
        w = self.window()
        w.follow('poisson')
        w.sense_pane.nav.setCurrentIndex(6)
        with patch.object(w, 'speak') as speak, patch.object(w, 'edit_card') as edit:
            w.detail.anchorClicked.emit(QUrl('listen:0'))
            speak.assert_called_with('poisson', then='poison')
            w.detail.anchorClicked.emit(QUrl('soundcard:0'))
            data, links = edit.call_args.args
            cid = w.study.save(data, links)
            self.assertEqual(len(w.study.links(cid)), 2)
            w.tabs.setCurrentWidget(w.learning)
            with patch('practice.random.choice', return_value='poison'):
                w.learning.begin()
            speak.assert_called_with('poison')
            w.learning.listen()
            speak.assert_called_with('poison')
            w.learning.flip()
            self.assertEqual(w.learning.card['back'], 'poison')
            self.assertEqual(w.study.get(cid)['back'], 'poisson\npoison')

    def test_shared_etymology(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'families.json'
            path.write_text(json.dumps({'accrocher': [['verbe', '', ['De croc.'], ['croc']]],
                                        'crochet': [['nom', '', ['De croc.'], ['croc']]]}))
            accounts, related = families.lookup('accrocher', 'verbe', path)
            self.assertEqual(accounts[0][2], ['De croc.'])
            self.assertIn('possible', related['crochet'])
            self.assertIn('croc', related)
            self.assertEqual(families.lookup('accrocher', 'nom', path), ([], {}))
