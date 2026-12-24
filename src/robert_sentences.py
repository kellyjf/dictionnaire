"""Find possible example sentences stored as Robert expressions, for manual review."""
from contextlib import closing
import argparse
import csv
import re
import sqlite3

from ocr import DB, ROOT


PRONOUN = re.compile(r"^(?:(?:je|tu|il|elle|on|nous|vous|ils|elles|ceci|cela|ça)\s|[jc]['’])", re.I)
EMBEDDED = re.compile(r"\s(?:il|elle|ils|elles|nous|vous|on|je|tu)\s", re.I)
AUXILIARY = re.compile(r"\b(?:est|sont|était|étaient|ont|avait|avaient|sera|seront)\b", re.I)
DETERMINER = re.compile(r"^(?:(?:le|la|les|un|une|des|ces|cet|cette|ce)\s|l['’])", re.I)


def reason(expression, *, embedded=False, auxiliaries=False):
    text = expression.lstrip(' «“"')
    if auxiliaries:
        if len(text.split()) >= 6 and AUXILIARY.search(text):
            return 'être or avoir'
        return None
    if embedded:
        if len(text.split()) >= 6 and EMBEDDED.search(text):
            return 'embedded pronoun'
        return None
    if PRONOUN.match(text):
        return 'pronoun'
    if DETERMINER.match(text) and len(text.split()) >= 6:
        return 'long noun phrase'
    return None


def candidates(db, *, embedded=False, auxiliaries=False):
    # Adjoining IDs are context only. A prior split may have moved the partner.
    for cid, page, lemma, construction, expression, example, previous, previous_example in db.execute("""
        SELECT c.id,c.page_pdf,a.lemme,c.construction,c.expression,c.exemple,p.expression,p.exemple
        FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id
        LEFT JOIN collocations_robert p ON p.id=c.id-1 AND p.article_id=c.article_id
            AND p.construction=c.construction
        WHERE c.construction!='Remarque' ORDER BY c.page_pdf,c.id"""):
        flag = reason(expression, embedded=embedded, auxiliaries=auxiliaries)
        if flag:
            yield cid, page, lemma, construction, flag, expression, example, previous, previous_example


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--auxiliaries', action='store_true',
                       help='Check longer expressions for common forms of être and avoir')
    modes.add_argument('--embedded', action='store_true',
                        help='Check for pronouns inside longer expressions in a separate report')
    args = parser.parse_args()
    report = 'auxiliaries' if args.auxiliaries else 'embedded' if args.embedded else 'sentences'
    name = f'robert-{report}.csv'
    path = ROOT / 'exports' / name
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)) as db:
        rows = list(candidates(db, **vars(args)))
    with path.open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['id', 'page_pdf', 'lemma', 'construction', 'reason', 'expression',
                         'example', 'previous_expression', 'previous_example'])
        writer.writerows(rows)
    print(len(rows), 'possible sentences in', path)
