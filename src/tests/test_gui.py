import os
import sqlite3
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from gui import QApplication, Dictionary, QInputDialog
from storage import initialize_schema, save


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.execute("INSERT INTO frequencies VALUES(1,'créer',1,1,1)")
        self.word = dict(lemma='faire', part_of_speech='verbe', gender=None,
                         feminine_forms=[], plural_forms=[], feminine_plural_forms=[],
                         ipa=[], collocations=[], senses=[dict(
                             sense_id=1, gloss='produire', example='Faire un dessin.',
                             register='courant', synonyms=['créer'], antonyms=[],
                             near_synonyms=[], collocations=[], valences=[])])
        save(db, 'faire', [self.word], 'test', 0)
        self.w = Dictionary(db)
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def test_search_and_link(self):
        w = self.w
        w.search.setText('creer')
        w.enter()
        self.assertEqual(w.current, 'créer')
        self.assertTrue(w.offer.isVisible())
        with patch.object(QInputDialog, 'getDouble', return_value=(0.02, False)):
            w.request()
        self.assertIsNone(w.loading)
        w.previous()
        self.assertEqual(w.title.text(), 'faire')
        w.follow(w.targets[0])
        save(w.db, 'créer', [dict(self.word, lemma='créer')], 'test', 0)
        w.refresh()
        self.assertFalse(w.offer.isVisible())
        w.previous()
        self.assertEqual(w.title.text(), 'faire')
        w.follow(w.targets[0])
        self.assertEqual(w.title.text(), 'créer')
        self.assertEqual(w.table.rowCount(), 1)

    def test_sense_pane_navigation_and_cloze(self):
        from cards import selected_card
        w = self.w
        pane = w.sense_pane
        self.assertTrue(pane.buttons['relations'].isVisible())
        self.assertTrue(pane.buttons['grammar'].isHidden())
        self.assertEqual(w.targets, ['créer'])
        cursor = w.detail.document().find('un dessin')
        w.detail.setTextCursor(cursor)
        self.assertEqual(selected_card(w.detail)['front'], 'Faire ____.')
        w.db.executemany('INSERT INTO constructions(sens_id,construction,exemple) VALUES (1,?,?)',
                         [(f'faire {n}', 'Exemple') for n in range(20)])
        w.describe()
        self.app.processEvents()
        pane.buttons['usage'].click()
        self.assertGreater(w.detail.verticalScrollBar().value(), 0)
        pane.buttons['sense'].click()
        self.assertEqual(w.detail.verticalScrollBar().value(), 0)
        w.follow('créer')
        self.assertTrue(pane.nav.isHidden())
        w.previous()
        self.assertTrue(pane.nav.isVisible())

    def test_ipa_in_headword_bar(self):
        w = self.w
        w.db.executemany('INSERT INTO prononciations(lexeme_id,api) VALUES (1,?)',
                         [('/fɛʁ/',), ('/fɛːʁ/',)])
        w.open_entry(1)
        self.assertEqual(w.ipa.text(), '/fɛʁ/  ·  /fɛːʁ/')
        self.assertEqual(w.title.text(), 'faire')
        w.follow('créer')
        self.assertEqual(w.ipa.text(), '')
        w.previous()
        self.assertIn('/fɛʁ/', w.ipa.text())
