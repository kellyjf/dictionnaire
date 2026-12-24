import json
import os
import sqlite3
import threading
import unittest
from decimal import Decimal
from types import SimpleNamespace as NS
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from gui import QApplication, Dictionary
import load
from storage import save

BASE_SENSE = dict(sense_id=1, gloss='réaliser', example='Il fait un dessin.', register='courant',
                  synonyms=[], antonyms=[], near_synonyms=[], collocations=[], valences=[])
BASE_WORD = dict(lemma='faire', part_of_speech='verbe', gender=None, feminine_forms=[],
                 plural_forms=[], feminine_plural_forms=[], ipa=[], collocations=[], senses=[BASE_SENSE])
VERB = dict(verb_group='3', auxiliary='avoir', past_participle='fait',
            idioms=[dict(expression='faire mouche', definition='atteindre son but',
                         example='Sa réponse a fait mouche.')])
DETAILS = dict(english=['to make', 'to do'], cefr='A1', transitivity='transitif direct', pronominal=False,
               usage_note='usage fréquent', region=None)


def response(payload):
    usage = NS(input_tokens=1000, output_tokens=100, total_tokens=1100,
               input_tokens_details=NS(cached_tokens=0), output_tokens_details=NS(reasoning_tokens=5))
    return NS(usage=usage, id='mock', model='luna', status='completed', output_text=json.dumps(payload))


@patch('credentials.saved_key', new=lambda: 'offline-test')
class EnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        load.initialize_schema(self.db)
        self.db.execute("INSERT INTO frequencies VALUES (1,'faire',1,1,1)")
        self.db.execute("INSERT INTO load_priority VALUES ('faire',1)")
        self.db.commit()
        self.args = NS(words=['faire'], count=4, frequency_source=None, model='gpt-6-luna',
                       verbose=False, workers=2, budget=Decimal('0.1'), enrich=False)
        client = patch('load.OpenAI')
        self.api = client.start().return_value.__enter__.return_value.responses
        self.addCleanup(client.stop)
        self.api.input_tokens.count.return_value.input_tokens = 1000

    def test_stable_enrichment(self):
        save(self.db, 'faire', [BASE_WORD], 'prior', 0)
        before = self.db.execute('SELECT * FROM sens').fetchall()
        self.args.enrich = True
        self.api.create.return_value = response(dict(words=[dict(VERB, lexeme_id=1)],
                                                    senses=[dict(DETAILS, sense_id=99)]))
        with self.assertRaisesRegex(RuntimeError, 'sense_id'):
            load.load(self.db, self.args)
        self.assertEqual(self.db.execute('SELECT count(*) FROM details_lexemes').fetchone(), (0,))
        self.api.create.return_value = response(dict(words=[dict(VERB, lexeme_id=1)],
                                                    senses=[dict(DETAILS, sense_id=1)]))
        load.load(self.db, self.args)
        load.load(self.db, self.args)
        self.assertEqual(self.api.create.call_count, 2)
        self.assertEqual(before, self.db.execute('SELECT * FROM sens').fetchall())
        self.assertEqual(self.db.execute('SELECT version_prompt,tokens_raisonnement FROM generations').fetchone(),
                         ('enrich-3', 5))
        self.app = QApplication.instance() or QApplication([])
        window = Dictionary(self.db)
        self.addCleanup(window.close)
        from PyQt5.QtCore import Qt
        self.assertIn('to make', window.table.item(0, 1).data(Qt.UserRole))
        self.assertIn('A1', window.table.item(0, 3).text())
        self.assertNotIn('to make', window.detail.toPlainText())
        window.sense_pane.nav.setCurrentIndex(2)
        self.assertIn('faire mouche', window.detail.toPlainText())
        window.sense_pane.nav.setCurrentIndex(3)
        for text in ('Pronominal', 'avoir', 'usage fréquent'):
            self.assertIn(text, window.detail.toPlainText())
        self.app.processEvents()

    def test_parallel_and_duplicate(self):
        self.args.words = ['faire', 'fais']
        barrier = threading.Barrier(2, timeout=3)
        def generate(**kwargs):
            barrier.wait()
            return response(dict(words=[dict(BASE_WORD, **VERB, senses=[dict(BASE_SENSE, **DETAILS)])]))
        self.api.create.side_effect = generate
        load.load(self.db, self.args)
        for table, expected in [('generations', 2), ('lexemes', 1), ('sens', 1),
                                ('variantes_requetes', 1), ('traductions', 2)]:
            self.assertEqual(self.db.execute(f'SELECT count(*) FROM {table}').fetchone()[0], expected)

    def test_only_one_reservation_fits(self):
        self.args.budget = Decimal('0.0081')
        self.args.words = ['faire', 'voir']
        self.api.create.return_value = response(dict(words=[]))
        load.load(self.db, self.args)
        self.api.create.assert_called_once()
        self.assertEqual(self.db.execute('SELECT word FROM entries').fetchone(), ('faire',))

    def test_unknown_usage_stops(self):
        self.args.words = ['faire', 'voir', 'savoir']
        self.args.workers = 1
        self.api.create.return_value = NS(usage=None, model='test', status='completed', id='test')
        with self.assertRaisesRegex(RuntimeError, 'Missing usage'):
            load.load(self.db, self.args)
        self.api.create.assert_called_once()
