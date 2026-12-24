"""Preview missing Robert examples or generate them with Luna in batches of 30."""
import argparse
import json
from contextlib import closing
from decimal import Decimal
import sqlite3

from openai import OpenAI

from credentials import api_key
from library_db import DB
from nuances import luna_cost
from robert_checks import flags, heading
from trial_robert import Trial, example_request

# Keep each source version independent, including when an OCR rebuild reuses IDs.
SCHEMA = """
CREATE TABLE IF NOT EXISTS exemples_robert_luna (
    id INTEGER, lemme TEXT, entete TEXT, construction TEXT, expression TEXT,
    page_pdf INTEGER, exemple TEXT, modele TEXT, cree_le TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(id,lemme,entete,construction,expression,page_pdf)
) WITHOUT ROWID"""
KEY = ('id', 'lemme', 'entete', 'construction', 'expression', 'page_pdf')


def candidates(db):
    seen = ''
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_robert_luna'").fetchone():
        seen = """AND NOT EXISTS (SELECT 1 FROM exemples_robert_luna l
            WHERE l.id=c.id AND l.lemme=a.lemme AND l.entete=coalesce(a.entete,'')
            AND l.construction=c.construction AND l.expression=c.expression AND l.page_pdf=c.page_pdf)"""
    query = f"""SELECT c.id,a.lemme,coalesce(a.entete,''),c.construction,c.expression,
            c.page_pdf,c.confiance FROM collocations_robert c
            JOIN articles_robert a ON a.id=c.article_id
            WHERE trim(coalesce(c.exemple,''))='' {seen} ORDER BY c.id"""
    for row in db.execute(query):
        _, lemma, _, pattern, word, _, confidence = row
        if (lemma and not flags(pattern, word, confidence or 0)
                and not heading(lemma, word) and not word.endswith(('-', '.'))
                and word not in ('nom', 'rom', 'etc')):
            yield dict(zip(KEY, row))


def generate(db, rows, budget, create, verbose=False):
    spent = done = skipped = 0
    while done < len(rows):
        size = min(30, len(rows) - done)
        while size:
            batch = rows[done:done+size]
            request = example_request(batch)
            request['max_output_tokens'] = 300 + 120 * size
            # Conservative byte bound for input, including schema and framing.
            reserve = (len(json.dumps(request).encode()) + 2009)//10 + request['max_output_tokens']//2
            if spent + reserve <= budget:
                break
            size //= 2
        if not size:
            print('Stopped before exceeding the budget.')
            break
        # Reserve before the call, without holding a write lock over the network.
        with db:
            db.execute(SCHEMA)
            db.executemany("""INSERT INTO exemples_robert_luna
                (id,lemme,entete,construction,expression,page_pdf,modele) VALUES (?,?,?,?,?,?,?)""",
                [(*(r[k] for k in KEY), request['model']) for r in batch])
        try:
            response = create(**request)
            cost = luna_cost(response.usage) if response.usage else reserve
            answers = Trial.model_validate_json(response.output_text).examples
            if [e.id for e in answers] != [r['id'] for r in batch]:
                raise ValueError('Unexpected example IDs')
            with db:
                for r, e in zip(batch, answers):
                    sentence = e.sentence.strip()
                    db.execute("""UPDATE exemples_robert_luna SET exemple=?
                        WHERE (id,lemme,entete,construction,expression,page_pdf)=(?,?,?,?,?,?)""",
                        (sentence, *(r[k] for k in KEY)))
                    skipped += not sentence
        except BaseException:
            print(f'Unconfirmed batch starting at {batch[0]["id"]}. Including reservation, '
                  f'used up to ${(spent + reserve)/1e6:.6f}. Check pending rows before retrying.')
            raise
        spent += cost
        done += size
        if verbose:
            print(f'{done} processed, {skipped} declined, ${spent/1e6:.6f}', flush=True)
    print(f'{done-skipped} saved, {skipped} declined, ${spent/1e6:.6f} used or reserved.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=30)
    parser.add_argument('--budget', type=Decimal, help='USD ceiling for this invocation')
    parser.add_argument('--run', action='store_true', help='Enable paid requests and database writes')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    if args.count < 1 or (args.run and (not args.budget or not args.budget.is_finite() or args.budget <= 0)):
        parser.error('Use a positive --count and supply a positive --budget with --run.')
    with closing(sqlite3.connect(DB.as_uri() + ('?mode=rw' if args.run else '?mode=ro'),
                                 uri=True, timeout=30)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_robert_luna'").fetchone():
            pending = db.execute("SELECT count(*) FROM exemples_robert_luna WHERE exemple IS NULL").fetchone()[0]
            if pending:
                print(f'{pending} unconfirmed rows excluded to prevent repeat spending.')
        rows = []
        total = 0
        for total, row in enumerate(candidates(db), 1):
            if total <= args.count:
                rows.append(row)
        print(f'{total} eligible, {len(rows)} selected. Pilot estimate ${len(rows)*.001303/30:.5f}.')
        if not args.run:
            if args.verbose:
                for r in rows:
                    print(r['id'], r['construction'], r['expression'])
            return
        if rows:
            with OpenAI(api_key=api_key(), max_retries=0, timeout=150) as client:
                generate(db, rows, int(args.budget * 1_000_000), client.responses.create, args.verbose)


if __name__ == '__main__':
    main()
