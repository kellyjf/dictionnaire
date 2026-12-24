from decimal import Decimal
from pathlib import Path
import sqlite3
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import patch

import load
from lexeme import LexicalResult


@patch('credentials.saved_key', new=lambda: 'offline-test')
class Loader(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'source.db'
            src = sqlite3.connect(source)
            src.executescript("""
                CREATE TABLE lexique_lemmes(id,lemme,categorie_source DEFAULT 'NOM');
                INSERT INTO lexique_lemmes(id,lemme) VALUES (1,'de'),(2,'être'),(3,'avoir'),(4,'le'),(5,'le');
                INSERT INTO lexique_lemmes VALUES (6,'mentez','VER'),(7,'ils','PRO:per');
                CREATE TABLE frequences_lemmes(lemme_id,corpus,par_million,statut);
                INSERT INTO frequences_lemmes
                SELECT id,'films',abs(100-id*16),'unique' FROM lexique_lemmes;
                INSERT INTO frequences_lemmes
                SELECT id,'livres',abs(100-id*18),'unique' FROM lexique_lemmes;
            """)
            src.close()
            load.initialize(self.db, source)
        self.args = NS(words=[], count=2, frequency_source=Path('missing'),
                       model='gpt-6.1-terra', budget=Decimal(1), verbose=True)

    def test_rank(self):
        self.assertEqual(load.pending(self.db, [], 3), ['de', 'être', 'avoir'])
        self.assertEqual(self.db.execute("SELECT books,films FROM frequencies WHERE word='le'").fetchone(),
                         (38, 56))

    @patch('load.OpenAI')
    def test_resume(self, client):
        api = client.return_value.__enter__.return_value.responses
        api.input_tokens.count.return_value.input_tokens = 1000
        usage = NS(input_tokens=1000, output_tokens=100, total_tokens=1100,
                   input_tokens_details=None, output_tokens_details=None)
        response = NS(usage=usage, id='test', model='mock', status='completed', output_text='{"words":[]}')
        api.create.side_effect = [response, RuntimeError('offline'), response]
        self.args.budget = Decimal('0.0809')
        load.load(self.db, self.args)
        api.create.assert_not_called()
        self.args.budget = Decimal(1)
        with self.assertRaisesRegex(RuntimeError, 'offline'):
            load.load(self.db, self.args)
        self.assertEqual(load.pending(self.db, ['de','voir','voir','être'], 2), ['voir','être'])
        self.args.count = 1
        load.load(self.db, self.args)
        self.assertEqual(load.pending(self.db, [], 1), ['avoir'])
        self.assertEqual(self.db.execute('SELECT word,cost_usd FROM entries LIMIT 1').fetchone(), ("de", .0015))

    def test_schema(self):
        schema = LexicalResult.model_json_schema()
        for obj in schema['$defs'].values():
            self.assertEqual(set(obj['properties']), set(obj['required']))
        self.assertIn('register', schema['$defs']['Sense']['required'])

    def test_priority(self):
        self.assertFalse(self.db.execute("SELECT 1 FROM load_priority WHERE word='mentez'").fetchone())
        self.assertEqual(self.db.execute("SELECT content_frequency FROM load_priority WHERE word='ils'").fetchone(), (0,))
        self.db.execute("UPDATE load_priority SET content_frequency=0 WHERE word='de'")
        self.db.execute("INSERT INTO entries(word,model,cost_usd) VALUES ('test','mock',0)")
        self.db.execute("INSERT INTO lexemes(requete,lemme,categorie) VALUES ('test','test','nom')")
        self.db.executemany("INSERT INTO collocations(lexeme_id,expression) VALUES (1,?)",
                            [(f'avoir {i}',) for i in range(10)])
        self.assertEqual(load.pending(self.db, [], 4), ['avoir','être','le','de'])
        self.assertEqual(load.pending(self.db, ['de'], 1), ['de'])

    def test_robert_support(self):
        self.db.execute("UPDATE load_priority SET content_frequency=80 WHERE word='être'")
        self.db.execute("INSERT INTO pages_robert VALUES (1,'test','mock')")
        self.db.execute("INSERT INTO articles_robert VALUES (1,'être','test',1)")
        self.db.executemany("INSERT INTO collocations_robert VALUES (NULL,1,1,'VERBE',?,NULL,?)",
                            [(str(i), 89) for i in range(100, 200)])
        self.assertEqual(load.pending(self.db, [], 1), ['de'])
        self.db.execute('UPDATE collocations_robert SET confiance=95')
        self.assertEqual(load.pending(self.db, [], 1), ['être'])
