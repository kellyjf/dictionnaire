"""Load French dictionary entries in frequency or command-line order."""
import argparse
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from time import monotonic
import re
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import sys

from credentials import api_key
from openai import OpenAI
from storage import initialize_schema, save, enrich, existing_words
from lexeme import DEFAULT_MODEL, RATES, lookup, parse_words, request_for, reserve, Enrichment

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'data/dictionnaire.db'
SOURCE = ROOT.parent / 'openai/fldb/databases/fldb-v56-semantic-s6/successor.db'


def initialize(db, source):
    initialize_schema(db)
    if db.execute('SELECT 1 FROM load_priority LIMIT 1').fetchone():
        return
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as src:
        rows = src.execute("""
            WITH totals AS (
                SELECT l.lemme AS word,
                       sum(CASE WHEN eligible AND categorie_source IN ('NOM','ADV','ADJ','VER')
                                THEN par_million ELSE 0 END)/2.0 AS content, max(eligible) AS allowed,
                       sum(f.par_million) FILTER (WHERE corpus='livres') AS books,
                       sum(f.par_million) FILTER (WHERE corpus='films') AS films
                FROM (SELECT *, CASE WHEN categorie_source='VER'
                          AND lemme NOT LIKE '%er' AND lemme NOT LIKE '%ir'
                          AND lemme NOT LIKE '%ïr' AND lemme NOT LIKE '%re'
                          THEN 0 ELSE 1 END AS eligible FROM lexique_lemmes) l JOIN frequences_lemmes f ON l.id=f.lemme_id
                WHERE f.statut='unique' AND corpus IN ('livres','films')
                GROUP BY l.lemme
            )
            SELECT word, books, films, round((books+films)/2.0, 6) AS score, content, allowed
            FROM totals ORDER BY score DESC, word
        """)
        rows = rows.fetchall()
        with db:
            if not db.execute('SELECT 1 FROM frequencies LIMIT 1').fetchone():
                db.executemany('INSERT INTO frequencies(word,books,films,frequency) VALUES (?,?,?,?)',
                               (r[:4] for r in rows))
            db.executemany('INSERT INTO load_priority VALUES (?,?)',
                           ((r[0], r[4]) for r in rows if r[5]))
            if not db.execute('SELECT 1 FROM frequencies LIMIT 1').fetchone():
                raise ValueError('Empty frequency source')


def pending(db, words, count):
    if words:
        missing = (w for w in dict.fromkeys(words)
                   if not db.execute('SELECT 1 FROM entries WHERE word=?', (w,)).fetchone())
        return list(missing)[:count]
    # Count each spelling at most once per distinct local expression.
    hits = Counter()
    for expression, in db.execute('SELECT DISTINCT expression FROM collocations'):
        hits.update(set(re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", expression.casefold())))
    # Cap high-confidence OCR support at 20%, independent of local hits.
    support = dict(db.execute('''
        SELECT a.lemme,count(DISTINCT c.expression)
        FROM articles_robert a JOIN collocations_robert c ON c.article_id=a.id
        WHERE c.confiance>=90 AND length(c.expression) BETWEEN 2 AND 30
          AND c.construction!='Remarque'
        GROUP BY a.lemme'''))
    def boost(word):
        return 1 + min(hits[word.casefold()], 10)*.05 + min(support.get(word, 0), 100)*.002
    db.create_function('boost', 1, boost)
    return [r[0] for r in db.execute("""
        SELECT p.word FROM load_priority p JOIN frequencies f ON f.word=p.word
        LEFT JOIN entries e ON e.word=p.word WHERE e.word IS NULL
        ORDER BY p.content_frequency * boost(p.word) DESC, f.rank LIMIT ?
    """, (count,))]


def enrichment_queue(db, words, count):
    eligible = [r[0] for r in db.execute("""
        SELECT l.requete FROM lexemes l LEFT JOIN details_lexemes d ON d.lexeme_id=l.id
        WHERE d.lexeme_id IS NULL GROUP BY l.requete ORDER BY min(l.id)
    """)]
    if words:
        available = set(eligible)
        eligible = [w for w in dict.fromkeys(words) if w in available]
    return eligible[:count]


def store_result(db, word, original, response, meta, cost, automatic):
    if original is not None:
        if response.status != 'completed' or not response.output_text:
            raise RuntimeError('Incomplete enrichment')
        result = Enrichment.model_validate_json(response.output_text).model_dump()
        enrich(db, word, original, result, meta, cost)
    else:
        entries = parse_words(response)
        if automatic:
            entries = [entry for entry in entries if entry['part_of_speech'] != 'verbe'
                       or entry['lemma'].casefold() == word.casefold()]
        save(db, word, entries, meta['model'], cost, meta)


def load(db, args):
    start = monotonic()
    spent = reserved = Decimal(0)
    loaded = failed = index = 0
    errors = []
    running = {}
    ready = None
    try:
        initialize(db, args.frequency_source)
        if not args.budget:
            return
        upgrading = getattr(args, 'enrich', False)
        queue = enrichment_queue if upgrading else pending
        words = queue(db, args.words, args.count)
        if not words:
            return
        rates = tuple(map(Decimal, RATES[args.model]))
        workers = min(len(words), getattr(args, 'workers', 4))
        with OpenAI(api_key=api_key(), max_retries=0) as client, ThreadPoolExecutor(workers) as pool:
            while running or (not errors and index < len(words)):
                # Only the coordinator touches SQLite and the shared budget.
                while not errors and index < len(words) and len(running) < workers:
                    word = words[index]
                    try:
                        if ready is None:
                            original = existing_words(db, word) if upgrading else None
                            request = request_for(word, args.model, original)
                            ready = (original, request, reserve(client, request, rates))
                        original, request, ceiling = ready
                    except Exception as exc:
                        errors.append(f'{word} — {exc}')
                        failed += 1
                        break
                    if spent + reserved + ceiling > args.budget:
                        break
                    reserved += ceiling
                    future = pool.submit(lookup, client, word, args.model, rates, request=request)
                    running[future] = (word, original, ceiling)
                    index += 1
                    ready = None
                    if args.verbose:
                        print(f'[{index}/{len(words)}] Started {word}', flush=True)
                if not running:
                    if not errors:
                        print('Stopped before generation. Remaining budget too low.')
                    break
                for future in wait(running, return_when=FIRST_COMPLETED).done:
                    word, original, ceiling = running.pop(future)
                    reserved -= ceiling
                    try:
                        response, meta, cost = future.result()
                        if cost is None:
                            raise RuntimeError('Missing usage. Actual cost unknown.')
                        spent += cost
                        store_result(db, word, original, response, meta, cost, not args.words)
                        loaded += 1
                        if cost > ceiling:
                            errors.append(f'{word} exceeded reserved cost')
                        if args.verbose:
                            print(f"{word} {meta['duration_s']:.2f}s "
                                  f"{meta['usage']['output_tokens']} output tokens "
                                  f"${cost:.6f} total ${spent:.6f}", flush=True)
                    except Exception as exc:
                        failed += 1
                        errors.append(f'{word} — {exc}')
        if errors:
            raise RuntimeError(' | '.join(errors))
    finally:
        elapsed = max(monotonic() - start, .000001)
        print(f'Loaded {loaded} | Failed {failed} | Estimated known cost ${spent:.6f} | '
              f'{elapsed:.2f}s | {60*loaded/elapsed:.1f} queries/min')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('words', nargs='*')
    parser.add_argument('--count', type=int, help='Maximum new queries (default 10 in frequency mode)')
    parser.add_argument('--budget', required=True, type=Decimal, help='USD limit, 0 for initialization only')
    parser.add_argument('--workers', type=int, default=4, help='Concurrent generations (default 4)')
    parser.add_argument('--enrich', action='store_true', help='Add missing fields to existing queries only')
    parser.add_argument('--verbose', action='store_true')
    parser.add_argument('--model', default=DEFAULT_MODEL)
    parser.add_argument('--frequency-source', type=Path, default=SOURCE)
    try:
        args = parser.parse_args()
    except InvalidOperation:
        parser.error('Invalid budget')
    args.words = [w.strip() for w in args.words]
    if not all(args.words):
        parser.error('Empty word')
    if args.count is None:
        args.count = len(args.words) or 10
    if args.count < 1 or not args.budget.is_finite() or args.budget < 0:
        parser.error('Use a positive count and finite nonnegative budget')
    if args.workers < 1:
        parser.error('Use a positive worker count')
    if args.model not in RATES:
        parser.error('Unknown model pricing')
    DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB)) as db:
        load(db, args)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        sys.exit(f'Error: {exc}')
