"""Read-only checks for possible Robert subheadings and OCR word errors."""
from collections import Counter
from contextlib import closing
import csv
import re
import sqlite3

from ocr import DB, ROOT
from robert_queue import pattern
from robert_checks import heading


def suggestions(word, common):
    # Only test frequent OCR confusions, never autocorrect uncommon French words.
    for a, b in [('rn','m'), ('cl','d'), ('ii','n'), ('l','i'), ('i','l'),
                 ('c','e'), ('e','c'), ('u','n'), ('n','u'), ('v','y'), ('o','a')]:
        for match in re.finditer(a, word):
            candidate = word[:match.start()] + b + word[match.end():]
            if common[candidate] >= 3:
                yield candidate


def screen():
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)) as db:
        known = {r[0].casefold() for r in db.execute(
            'SELECT word FROM frequencies UNION ALL SELECT forme FROM formes_flechies')}
        rows = db.execute("""SELECT c.id,c.page_pdf,a.lemme,c.construction,c.expression
            FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id
            WHERE c.construction != 'Remarque' ORDER BY c.page_pdf,c.id""").fetchall()
    counts = Counter(r[-1] for r in rows)
    totals = Counter()
    with (ROOT/'exports/robert-language.csv').open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['id','page_pdf','lemme','construction','expression','flag','compare'])
        for row in rows:
            lemma, construction, text = row[2:]
            kind = pattern(lemma, construction)
            if kind == 'verb' and heading(lemma, text):
                flag, compare = 'possible heading', ''
            elif (kind and text.isalpha() and text.islower() and len(text) >= 5
                  and counts[text] == 1 and text not in known):
                compare = ' | '.join(sorted(set(suggestions(text, counts))))
                if not compare:
                    continue
                flag = 'possible spelling'
            else:
                continue
            totals[flag] += 1
            writer.writerow([*row, flag, compare])
    print(totals)


if __name__ == '__main__':
    screen()
