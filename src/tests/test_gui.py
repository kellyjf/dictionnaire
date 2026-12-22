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
