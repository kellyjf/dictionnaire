from contextlib import closing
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
        def bad(**request):
            return SimpleNamespace(output_text=json.dumps(dict(examples=[
                dict(id=i, sentence='Wrong') for i in (1, 1, 3)])), usage=None)
        generate(self.db, rows, 10000, bad)
        self.assertEqual(list(candidates(self.db)), [])
        self.assertEqual(luna_examples(self.db, 1), {})

        self.assertEqual(list(candidates(self.db, True)), [])
        self.db.execute("UPDATE exemples_robert_luna SET cree_le=datetime('now','-5 minutes')")
        retry = list(candidates(self.db, True))
        self.assertEqual(retry, rows)
        generate(self.db, retry[::-1], 10000, self.answer, retry_pending=True)
        self.assertEqual(luna_examples(self.db, 1), {1: 'Une pluie fine tombe sur Paris.'})
        self.assertEqual(list(candidates(self.db, True)), [])

    def test_concurrent_failure_preserves_other_batch(self):
        from threading import Barrier
        barrier = Barrier(2)
        rows = [dict(next(candidates(self.db)), id=i) for i in range(1, 61)]

        def create(**request):
            batch = json.loads(request['input'])
            barrier.wait(timeout=3)
            if batch[0]['id'] == 1:
                raise TimeoutError()
            examples = [dict(id=r['id'], sentence='Une pluie fine tombe.') for r in batch]
            return SimpleNamespace(output_text=json.dumps(dict(examples=examples)), usage=None)

        with self.assertRaises(TimeoutError):
            generate(self.db, rows, 50000, create, workers=2)
        self.assertEqual(self.db.execute(
            'SELECT count(*), count(exemple) FROM exemples_robert_luna').fetchone(), (60, 30))

    def test_shared_budget(self):
        rows = [dict(next(candidates(self.db)), id=i) for i in range(1, 91)]
        calls = []
        def create(**request):
            calls.append(request)
            examples = [dict(id=r['id'], sentence='Une pluie fine tombe.')
                        for r in json.loads(request['input'])]
            return SimpleNamespace(output_text=json.dumps(dict(examples=examples)), usage=None)
        generate(self.db, rows, 3000, create, workers=3)
        self.assertEqual(len(json.loads(calls[0]['input'])), 30)
        self.assertLessEqual(sum((len(json.dumps(r).encode()) + 2009)//10
                                 + r['max_output_tokens']//2 for r in calls), 3000)

    def test_missing_ids_do_not_stop_next_batch(self):
        rows = [dict(next(candidates(self.db)), id=i) for i in range(1, 32)]

        def create(**request):
            batch = json.loads(request['input'])
            answers = [dict(id=r['id'], sentence='Une pluie fine tombe.') for r in batch[-1:]]
            return SimpleNamespace(output_text=json.dumps(dict(examples=answers)), usage=None)

        generate(self.db, rows, 10000, create, workers=1)
        self.assertEqual(self.db.execute(
            'SELECT count(*), max(id) FROM exemples_robert_luna WHERE exemple IS NOT NULL'
        ).fetchone(), (1, 31))

    def test_truncated_json_and_incomplete_response_leave_batches_pending(self):
        rows = [dict(next(candidates(self.db)), id=i) for i in range(1, 62)]

        def create(**request):
            batch = json.loads(request['input'])
            if batch[0]['id'] == 1:
                return SimpleNamespace(output_text='{"examples":[{"id":1,"sentence":"Une', usage=None)
            answers = [dict(id=r['id'], sentence='Une pluie fine tombe.') for r in batch]
            return SimpleNamespace(output_text=json.dumps(dict(examples=answers)), usage=None,
                                   status='incomplete' if len(batch) == 30 else 'completed')

        generate(self.db, rows, 50000, create, workers=1)
        self.assertEqual(self.db.execute(
            'SELECT count(*),count(exemple),max(id) FROM exemples_robert_luna'
        ).fetchone(), (61, 1, 61))

    def test_repeated_invalid_replies_stop_spending(self):
        rows = [dict(next(candidates(self.db)), id=i) for i in range(1, 92)]
        with self.assertRaisesRegex(RuntimeError, 'Three consecutive'):
            generate(self.db, rows, 50000, lambda **kw: SimpleNamespace(
                output_text='{}', usage=None), workers=1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM exemples_robert_luna').fetchone(), (90,))

    def test_dictionary_sense_general_and_cumulative_budget(self):
        from robert_examples import dictionary_candidates, dictionary_spend
        from sense_view import render
        from storage import initialize_schema
        with closing(sqlite3.connect(":memory:")) as db:
            initialize_schema(db)
            db.executescript("""
                INSERT INTO entries VALUES('pluie','test',0,'today');
                INSERT INTO lexemes VALUES(1,'pluie','pluie','nom','féminin');
                INSERT INTO sens VALUES(1,1,1,'eau','Il pleut.','courant');
                INSERT INTO collocations VALUES(1,1,NULL,'pluie fine'),(2,NULL,1,'pluie froide');
            """)
            rows = list(dictionary_candidates(db))
            self.assertEqual([r['definition'] for r in rows], ['', 'eau'])

            def reply(**request):
                self.assertIn('eau', request['input'])
                examples = [dict(id=2, sentence='Une pluie froide tombe.'),
                            dict(id=1, sentence='Une pluie fine tombe.')]
                return SimpleNamespace(output_text=json.dumps(dict(examples=examples)),
                                       usage=SimpleNamespace(input_tokens=250, output_tokens=100))

            generate(db, rows, 10000, reply, dictionary=True)
            self.assertEqual(dictionary_spend(db), 75)
            self.assertEqual(list(dictionary_candidates(db)), [])
            entry = (1, 'pluie', 'nom', 'féminin', 'pluie')
            def panel(gloss):
                return render(db, entry, (1,1,gloss,'Il pleut.','courant'), {}, set())[0][1]
            self.assertIn('Une pluie froide tombe.', panel('eau'))
            self.assertIn('Une pluie fine tombe.', panel('eau'))
            db.execute("UPDATE sens SET definition='abondance'")
            self.assertNotIn('Une pluie froide tombe.', panel('abondance'))
            changed = list(dictionary_candidates(db))
            self.assertEqual([r['id'] for r in changed], [2])
            generate(db, changed, 75, self.fail, dictionary=True)
            self.assertEqual(dictionary_spend(db), 75)
