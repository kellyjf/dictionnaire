import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nuances import SCHEMA, TRANSLATOR
from translate_nuances import missing, translate


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        self.db.executescript("""
            INSERT INTO groupes VALUES(1,'a','a'),(2,'b','b'),(3,'c','c');
            INSERT INTO explications VALUES(1,'Un',NULL),(2,'Deux',NULL),(3,'Trois',NULL);
            INSERT INTO explications_en VALUES(1,'Mine',NULL);
        """)

    def test_resume_and_budget(self):
        with patch('translate_nuances.OpenAI') as api, patch('translate_nuances.api_key', return_value='test'):
            create = api.return_value.__enter__.return_value.responses.create
            translate(self.db, 1)
            create.assert_not_called()
            create.return_value = SimpleNamespace(
                model=TRANSLATOR, status='completed', usage=SimpleNamespace(input_tokens=100, output_tokens=50),
                output_text=json.dumps(dict(translations=[dict(id=2, english='Two'),dict(id=3,english='Three')])),
                model_dump_json=lambda: '{}')
            translate(self.db, 10000)
            self.assertFalse(create.call_args.kwargs['store'])
            self.assertEqual(create.call_args.kwargs['model'], TRANSLATOR)
            self.assertEqual(missing(self.db), {})
            translate(self.db, 10000)
            create.assert_called_once()
            self.assertEqual(self.db.execute('SELECT cout_micro_usd FROM appels').fetchone()[0], 35)
            self.assertEqual(dict(self.db.execute('SELECT groupe_id,texte FROM explications_en')),
                             {1:'Mine',2:'Two',3:'Three'})

    def test_reject_changed_sources_and_new_translations(self):
        from translate_nuances import store
        prior = missing(self.db)
        self.db.execute("UPDATE explications SET texte='Autre' WHERE groupe_id=2")
        self.db.execute("INSERT INTO explications_en VALUES(3,'Manual',NULL)")
        response = SimpleNamespace(
            model=TRANSLATOR, status='completed', usage=None, model_dump_json=lambda:'{}',
            output_text=json.dumps(dict(translations=[dict(id=2,english='Two'),dict(id=3,english='Three')])))
        self.assertEqual(store(self.db, prior, response, 1, 100), (0,100))
        self.assertEqual(missing(self.db), {2:'Autre'})
        self.assertEqual(self.db.execute('SELECT texte FROM explications_en WHERE groupe_id=3').fetchone()[0], 'Manual')
