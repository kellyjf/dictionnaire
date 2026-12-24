"""Compare suspected verb partners in the example field against the Robert scan."""
import argparse
from collections import defaultdict
from contextlib import closing
import csv
import hashlib
import json
import sqlite3

from ocr import DB, PDF, ROOT
from robert_review import inspect_pages


def candidates(rows, *, all_single=False):
    support = defaultdict(set)
    for _, _, lemma, expr, _ in rows:
        support[expr].add(lemma)
    for cid, page, lemma, expr, example in rows:
        if all_single:
            if example and len(example.split()) == 1:
                yield cid, page, lemma, expr, example, len(support.get(example, set()) - {lemma})
            continue
        if (example and example.isalpha() and example.islower()
                and example.endswith(('er', 'ir', 're')) and len(example) >= 4
                and len(support[example] - {lemma}) >= 3):
            yield cid, page, lemma, expr, example, len(support[example] - {lemma})


def related_ids(rows, scopes, pending):
    """Find existing and competing partners within each article and construction."""
    partners = defaultdict(set)
    for cid, _, _, expr, _ in rows:
        partners[scopes[cid], expr].add(cid)
    for cid, _, _, _, example, _ in pending:
        partners[scopes[cid], example].add(cid)
    for cid, _, _, _, example, _ in pending:
        yield sorted(partners[scopes[cid], example] - {cid})


def preceding_fragments(rows, scopes):
    """Suggest a neighbor for inspection only. Earlier repairs may have moved rows."""
    by_id = {cid: (page, expr) for cid, page, _, expr, _ in rows}
    for cid, (page, expr) in by_id.items():
        if expr.strip().casefold() not in {'à', 'de', 'dans', 'sur', 'en', 'pour'}:
            continue
        previous = by_id.get(cid - 1)
        if previous and previous[0] == page and scopes[cid - 1] == scopes[cid]:
            yield cid, (cid - 1, previous[1])


def export(*, all_single=False):
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)) as db:
        if db.execute('SELECT DISTINCT sha256_pdf FROM pages_robert').fetchall() != [(digest,)]:
            raise ValueError('Source PDF mismatch')
        rows = db.execute("""SELECT c.id,c.page_pdf,a.lemme,c.expression,c.exemple
            FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id
            WHERE c.construction LIKE 'VERBE + %' ORDER BY c.page_pdf,c.id""").fetchall()
        scopes = {cid: (article, construction) for cid, article, construction in db.execute(
            "SELECT id,article_id,construction FROM collocations_robert WHERE construction LIKE 'VERBE + %'")}
    pending = list(candidates(rows, all_single=all_single))
    stem = 'robert-single-tokens' if all_single else 'robert-short-examples'
    preceding = dict(preceding_fragments(rows, scopes))
    pages = defaultdict(list)
    out = ROOT/'exports'
    out.mkdir(exist_ok=True)
    with (out/f'{stem}.csv').open('w', newline='', encoding='utf-8-sig') as file:
        writer = csv.writer(file)
        writer.writerow(['id','page_pdf','lemme','expression','exemple','other_headwords','related_ids',
                         'preceding_id','preceding_expression'])
        for row, ids in zip(pending, related_ids(rows, scopes, pending), strict=True):
            writer.writerow([*row, ' '.join(map(str, ids)), *preceding.get(row[0], ('',''))])
            cid, page, lemma, expr, ex, _ = row
            pages[page].append((cid, lemma, expr, ex))
    print(sum(map(len, pages.values())), 'examples to review', flush=True)
    head, tail = (ROOT/'src/robert_review.html').read_text().split('/*ROWS*/')
    with (out/f'{stem}.html').open('w', encoding='utf-8') as file:
        file.write(head)
        for row in inspect_pages(ROOT/'data/ocr'/digest, pages, strict=False):
            file.write(json.dumps(row, ensure_ascii=False).replace('<',r'\u003c')+',\n')
        file.write(tail)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-single', action='store_true',
                        help='Include rare forms, punctuation and sentence fragments')
    export(all_single=parser.parse_args().all_single)
