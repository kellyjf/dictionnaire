"""Select a short, read-only scan review queue from the latest Robert screening."""
from collections import Counter
from contextlib import closing
import argparse
import csv
import json
import sqlite3

from ocr import ROOT, DB


def pattern(lemma, construction):
    if construction == lemma + ' + ADJECTIF':
        return 'adjective'
    if construction == 'VERBE + ' + lemma:
        return 'verb'
    return None


def supported(row, construction, confidence, counts, present, *, broad=False, rare=False):
    """Rank for manual review only. Typography cannot establish the full construction."""
    _, _, lemma, reason, expr, example, parts, image = row
    kind = pattern(lemma, construction)
    if not kind or not image or confidence < 80 or example or reason not in ('dot', 'square') or len(parts) != 2:
        return False
    words = [word for word, _ in parts]
    if not (broad or rare) and (reason != 'dot' or expr != '. '.join(words)):
        return False
    support = min(counts[kind, word] for word in words)
    if rare and support >= 3:
        return False
    return (words[0] != words[1]
            and all(not ex and word.isalpha() and word.islower() and len(word) >= 4
                    and counts[kind, word] >= (1 if rare else 3) and (lemma, construction, word) not in present
                    for word, ex in parts))


def queue(*, broad=False, rare=False):
    folder = ROOT / 'exports'
    with (folder/'robert-screen.csv').open(encoding='utf-8-sig', newline='') as report:
        candidates = {int(r['id']): r for r in csv.DictReader(report) if r['proposal']}
    deferred = set()
    notes = folder/'robert-deferred.csv'
    if notes.exists():
        with notes.open(encoding='utf-8-sig', newline='') as source:
            deferred = {(int(r['id']),r['lemma'],r['expression']) for r in csv.DictReader(source)}
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)) as db:
        present = set(db.execute("""SELECT a.lemme,c.construction,c.expression
            FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id"""))
        prior = {cid for result, in db.execute('SELECT resultat FROM corrections_robert')
                 for cid, _ in json.loads(result)}
    counts = Counter((pattern(lemma, construction), word) for lemma, construction, word in present)
    template = (ROOT/'src/robert_review.html').read_text()
    head, tail = template.split('/*ROWS*/')
    # The existing offline report writes one JSON record per line, with a JPEG.
    # Stream those records rather than loading all the images into memory.
    output = folder/('robert-rare.html' if rare else 'robert-broad.html' if broad else 'robert-priority.html')
    selected = 0
    with (folder/'robert-splits.html').open(encoding='utf-8') as source, \
            output.with_suffix('.tmp').open('w', encoding='utf-8') as out:
        out.write(head)
        for line in source:
            line = line.removeprefix('const rows=[')
            if not line.startswith('['):
                continue
            row = json.loads(line.rstrip(',\r\n'))
            cid, _, lemma, _, expr = row[:5]
            record = candidates.pop(cid)
            construction = record['construction']
            if (cid,lemma,expr) in deferred:
                continue
            if cid in prior or (lemma, construction, expr) not in present:
                continue
            if supported(row, construction, float(record['confiance']), counts, present, broad=broad, rare=rare):
                out.write(line)
                selected += 1
        if candidates:
            raise ValueError('Incomplete screening. Finish screen_robert.py before building the queue.')
        out.write(tail)
    output.with_suffix('.tmp').replace(output)
    print(selected, 'candidates for manual review in', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--rare', action='store_true',
                       help='Review pairs with one or two supporting headwords on the weaker side')
    modes.add_argument('--broad', action='store_true',
                        help='Include squares and dots lost in OCR in a separate report')
    queue(**vars(parser.parse_args()))
