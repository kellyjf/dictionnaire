"""Read-only screening for Le Robert partners without examples."""
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
import json
import re
import sqlite3

from ocr import ROOT, DB, PDF
from robert_review import inspect_pages
from robert_checks import flags


def screen():
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    cache = ROOT/'data/ocr'/digest
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)) as db:
        if db.execute('SELECT DISTINCT sha256_pdf FROM pages_robert').fetchall() != [(digest,)]:
            raise ValueError('Source PDF mismatch')
        rows = db.execute("""SELECT c.id,c.page_pdf,a.lemme,c.construction,c.expression,c.confiance
            FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id
            WHERE trim(coalesce(c.exemple,''))='' ORDER BY c.page_pdf,c.id""").fetchall()
    candidates = defaultdict(list)
    reasons = {}
    for cid, page, lemma, construction, text, confidence in rows:
        issues = flags(construction, text, confidence)
        reasons[cid] = issues
        if 'editorial' not in issues and re.search(r'[\s·.+,;:-]', text):
            candidates[page].append((cid, lemma, text, ''))
    print(len(rows), 'rows;', sum(map(len, candidates.values())), 'visual checks', flush=True)
    folder = ROOT/'exports'
    folder.mkdir(exist_ok=True)
    splits = {}
    checks = []
    template = (ROOT/'src/robert_review.html').read_text()
    head, tail = template.split('/*ROWS*/')
    for index, (page, items) in enumerate(candidates.items()):
        if index % 200 == 0:
            print('Pages screened:', index, 'splits:', len(splits), flush=True)
        for row in inspect_pages(cache, {page: items}, strict=True):
            cid, _, _, why, expr, _, parts, _ = row
            if parts:
                reasons[cid].append('visual')
                splits[cid] = ' | '.join(a for a, b in parts)
                checks.append(row)
            elif why in ('verify type', 'ambiguous'):
                reasons[cid].append('uncertain')
    totals = Counter()
    with (folder/'robert-screen.csv').open('w', newline='', encoding='utf-8-sig') as out:
        writer = csv.writer(out)
        writer.writerow(['id','page_pdf','lemme','construction','expression','confiance','status','flags','proposal'])
        for row in rows:
            cid = row[0]
            issues = reasons[cid]
            status = 'exclude' if 'editorial' in issues else 'review' if issues else 'unflagged'
            totals[status] += 1
            writer.writerow([*row, status, ','.join(issues), splits.get(cid,'')])
    print(totals, Counter(r for issues in reasons.values() for r in issues), flush=True)
    # Only embed crops for proposed splits. Use the strict result for the text.
    by_id = {r[0]: r for r in checks}
    clips = defaultdict(list)
    for cid, page, lemma, _, text, *_ in checks:
        clips[page].append((cid, lemma, text, ''))
    with (folder/'robert-splits.html').open('w', encoding='utf-8') as out:
        out.write(head)
        for row in inspect_pages(cache, clips, strict=False):
            data = [*by_id[row[0]][:-1], row[-1]]
            out.write(json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')+',\n')
        out.write(tail)


if __name__ == '__main__':
    screen()
