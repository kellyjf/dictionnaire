import json
import sqlite3
from types import SimpleNamespace
import unittest

from robert import luna_examples
from robert_examples import candidates, generate


class Examples(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE articles_robert(id,lemme,entete);
            INSERT INTO articles_robert VALUES(1,'pluie',NULL);
            CREATE TABLE collocations_robert(id,article_id,construction,expression,
                exemple,page_pdf,confiance);
            INSERT INTO collocations_robert VALUES
                (1,1,'pluie + ADJECTIF','fine',NULL,12,95),
                (2,1,'pluie + ADJECTIF','forte','  ',12,95),
                (3,1,'pluie + ADJECTIF','battante','Original',12,95),
                (4,1,'pluie + ADJECTIF','douce. froide',NULL,12,95),
                (5,1,'Remarque','note',NULL,12,95);""")

    def answer(self, **request):
        self.assertEqual(request['model'], 'gpt-6-luna')
        examples = [dict(id=1, sentence='Une pluie fine tombe sur Paris.'), dict(id=2, sentence='')]
        return SimpleNamespace(output_text=json.dumps(dict(examples=examples)), usage=None)

    def test_resume_and_ocr_changes(self):
        db = self.db
        self.assertEqual(luna_examples(db, 1), {})
        rows = list(candidates(db))
        self.assertEqual([r['id'] for r in rows], [1, 2])
        generate(db, rows, 10000, self.answer)
        self.assertEqual(list(candidates(db)), [])
        self.assertEqual(luna_examples(db, 1), {1: 'Une pluie fine tombe sur Paris.'})
        self.assertIsNone(db.execute('SELECT exemple FROM collocations_robert WHERE id=1').fetchone()[0])
        db.execute("UPDATE collocations_robert SET expression='froide' WHERE id=1")
        self.assertEqual(luna_examples(db, 1), {})
        self.assertEqual(len(list(candidates(db))), 1)
        db.execute("UPDATE collocations_robert SET exemple='Source' WHERE id=1")
        self.assertEqual(list(candidates(db)), [])

    def test_budget_and_interruption(self):
        rows = list(candidates(self.db))
        generate(self.db, rows, 1, self.fail)
        self.assertEqual(list(candidates(self.db)), rows)
        with self.assertRaisesRegex(ValueError, 'IDs'):
            generate(self.db, rows[::-1], 10000, self.answer)
        self.assertEqual(list(candidates(self.db)), [])
        self.assertEqual(luna_examples(self.db, 1), {})
