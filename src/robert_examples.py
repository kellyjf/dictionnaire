"""Preview missing Robert examples or generate them with Luna in batches of 30."""
import argparse
from collections import Counter
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from time import monotonic
from decimal import Decimal
import sqlite3

from openai import OpenAI
from pydantic import ValidationError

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


def candidates(db, retry_pending=False):
    seen = ''
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_robert_luna'").fetchone():
        condition = "l.exemple IS NULL AND l.cree_le < datetime('now','-3 minutes')" if retry_pending else '1'
        seen = f"""AND {'' if retry_pending else 'NOT'} EXISTS (SELECT 1 FROM exemples_robert_luna l
            WHERE l.id=c.id AND l.lemme=a.lemme AND l.entete=coalesce(a.entete,'')
            AND l.construction=c.construction AND l.expression=c.expression AND l.page_pdf=c.page_pdf
            AND {condition})"""
    elif retry_pending:
        return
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


class InvalidBatch(ValueError):
    pass


def save_batch(db, batch, response):
    if getattr(response, 'status', None) == 'incomplete':
        reason = getattr(getattr(response, 'incomplete_details', None), 'reason', None)
        raise InvalidBatch(f'incomplete response ({reason or "unknown reason"})')
    try:
        answers = Trial.model_validate_json(response.output_text).examples
    except ValidationError as exc:
        kind = exc.errors(include_input=False)[0]['type']
        raise InvalidBatch(f'invalid response ({kind})') from None
    expected = {r['id'] for r in batch}
    counts = Counter(e.id for e in answers)
    repeated = sorted(i for i, n in counts.items() if n > 1)
    if repeated or counts.keys() != expected:
        raise InvalidBatch(f'missing={sorted(expected - counts.keys())}, '
                            f'unexpected={sorted(counts.keys() - expected)}, repeated={repeated}')
    by_id = {e.id: e.sentence.strip() for e in answers}
    sentences = [by_id[r['id']] for r in batch]
    with db:
        db.executemany("""UPDATE exemples_robert_luna SET exemple=?
            WHERE (id,lemme,entete,construction,expression,page_pdf)=(?,?,?,?,?,?) AND exemple IS NULL""",
            [(sentence, *(r[k] for k in KEY)) for sentence, r in zip(sentences, batch)])
    return sentences.count('')


def generate(db, rows, budget, create, verbose=False, workers=4, retry_pending=False):
    unresolved = consecutive_invalid = 0
    spent = reserved = done = skipped = index = 0
    running = {}
    error = None
    started = monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while running or (index < len(rows) and not error):
            while not error and index < len(rows) and len(running) < workers:
                size = min(5 if retry_pending else 30, len(rows) - index)
                while size:
                    batch = rows[index:index+size]
                    request = example_request(batch)
                    request['max_output_tokens'] = 300 + 120 * size
                    # Include framing, schema and maximum output in the reservation.
                    reserve = (len(json.dumps(request).encode()) + 2009)//10 + request['max_output_tokens']//2
                    if spent + reserved + reserve <= budget:
                        break
                    # Wait for actual costs before shrinking the final batch.
                    size = 0 if running else size // 2
                if not size:
                    break
                try:
                    with db:
                        db.execute(SCHEMA)
                        keys = [tuple(r[k] for k in KEY) for r in batch]
                        if retry_pending:
                            claimed = db.executemany("""UPDATE exemples_robert_luna SET cree_le=CURRENT_TIMESTAMP
                                WHERE (id,lemme,entete,construction,expression,page_pdf)=(?,?,?,?,?,?)
                                AND exemple IS NULL AND cree_le < datetime('now','-3 minutes')""", keys)
                            if claimed.rowcount != size:
                                raise ValueError('Pending batch changed. Preview again.')
                        else:
                            db.executemany("""INSERT INTO exemples_robert_luna
                                (id,lemme,entete,construction,expression,page_pdf,modele)
                                VALUES (?,?,?,?,?,?,?)""", [(*key, request['model']) for key in keys])
                    running[pool.submit(create, **request)] = (batch, reserve)
                except Exception as exc:
                    error = exc
                    break
                reserved += reserve
                index += size
            if not running:
                if not error:
                    print('Stopped before exceeding the budget.')
                break
            # Workers only call the API. Finish outstanding calls even after a failure.
            for future in wait(running, return_when=FIRST_COMPLETED).done:
                batch, reserve = running.pop(future)
                reserved -= reserve
                cost = reserve
                try:
                    response = future.result()
                    if response.usage:
                        cost = luna_cost(response.usage)
                    skipped += save_batch(db, batch, response)
                    done += len(batch)
                    consecutive_invalid = 0
                except InvalidBatch as exc:
                    unresolved += len(batch)
                    consecutive_invalid += 1
                    if consecutive_invalid >= 3 and not error:
                        error = RuntimeError('Three consecutive invalid batches. Check the responses before resuming.')
                    print(f'Batch starting at {batch[0]["id"]} left pending: {exc}', flush=True)
                except Exception as exc:
                    print(f'Unconfirmed batch starting at {batch[0]["id"]}. Check pending rows before retrying.')
                    error = error or exc
                spent += cost
                if cost > reserve:
                    error = error or RuntimeError('Usage exceeded the reserved cost')
                if verbose:
                    rate = (done + unresolved) * 60 / max(.001, monotonic() - started)
                    print(f'{done+unresolved}/{len(rows)} processed, {skipped} declined, {rate:.0f} rows/min, '
                          f'${spent/1e6:.6f} used, ${reserved/1e6:.6f} in flight', flush=True)
    print(f'{done-skipped} saved, {skipped} declined, {unresolved} rows pending from invalid responses, ${spent/1e6:.6f} used or reserved.')
    if error:
        raise error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=30)
    parser.add_argument('--budget', type=Decimal, help='USD ceiling for this invocation')
    parser.add_argument('--run', action='store_true', help='Enable paid requests and database writes')
    parser.add_argument('--retry-pending', action='store_true',
                        help='Only select pending rows older than three minutes. Paid retries may repeat charges.')
    parser.add_argument('--workers', type=int, default=4, help='Concurrent Luna requests (default 4)')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers must be positive')
    if args.count < 1 or (args.run and (not args.budget or not args.budget.is_finite() or args.budget <= 0)):
        parser.error('Use a positive --count and supply a positive --budget with --run.')
    with closing(sqlite3.connect(DB.as_uri() + ('?mode=rw' if args.run else '?mode=ro'),
                                 uri=True, timeout=30)) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='exemples_robert_luna'").fetchone():
            pending = db.execute("SELECT count(*) FROM exemples_robert_luna WHERE exemple IS NULL").fetchone()[0]
            if pending and not args.retry_pending:
                print(f'{pending} unconfirmed rows excluded to prevent repeat spending.')
        rows = []
        total = 0
        for total, row in enumerate(candidates(db, args.retry_pending), 1):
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
                generate(db, rows, int(args.budget * 1_000_000), client.responses.create, args.verbose, args.workers, args.retry_pending)


if __name__ == '__main__':
    main()
