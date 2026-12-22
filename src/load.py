"""Load French dictionary entries in frequency or command-line order."""
import argparse
from collections import Counter
import re
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import sys

from openai import OpenAI
from storage import initialize_schema, save
from lexeme import DEFAULT_MODEL, RATES, lookup, parse_words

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
    db.create_function('boost', 1, lambda w: 1 + min(hits[w.casefold()], 10) * 0.05)
    return [r[0] for r in db.execute("""
        SELECT p.word FROM load_priority p JOIN frequencies f ON f.word=p.word
        LEFT JOIN entries e ON e.word=p.word WHERE e.word IS NULL
        ORDER BY p.content_frequency * boost(p.word) DESC, f.rank LIMIT ?
    """, (count,))]


def load(db, args):
    spent = Decimal(0)
    loaded = failed = 0
    try:
        initialize(db, args.frequency_source)
        if not args.budget:
            return
        words = pending(db, args.words, args.count)
        rates = tuple(map(Decimal, RATES[args.model]))
        client = OpenAI(max_retries=0) if words else None
        for i, word in enumerate(words, 1):
            if args.verbose:
                print(f'[{i}/{len(words)}] {word}', end=' ', flush=True)
            try:
                result = lookup(client, word, args.model, rates, remaining=args.budget-spent)
                if result is None:
                    print('Stopped before generation. Remaining budget too low.')
                    break
                response, meta, cost = result
                if cost is None:
                    raise RuntimeError('Missing usage. Actual cost unknown.')
                spent += cost
                entries = parse_words(response)
                if not args.words:
                    entries = [entry for entry in entries if entry['part_of_speech'] != 'verbe'
                               or entry['lemma'].casefold() == word.casefold()]
                save(db, word, entries, meta['model'], cost)
            except Exception as exc:
                failed += 1
                raise RuntimeError(f'{word} — {exc}') from exc
            loaded += 1
            if args.verbose:
                print(f'{len(entries)} entries  ${cost:.6f}  total ${spent:.6f}')
            if spent >= args.budget:
                break
    finally:
        print(f'Loaded {loaded} | Failed {failed} | Estimated known cost ${spent:.6f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('words', nargs='*')
    parser.add_argument('--count', type=int, help='Maximum new queries (default 10 in frequency mode)')
    parser.add_argument('--budget', required=True, type=Decimal, help='USD limit, 0 for initialization only')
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
