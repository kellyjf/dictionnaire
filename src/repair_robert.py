"""Review Le Robert split candidates or apply verified typography rules atomically."""
import argparse
from contextlib import closing
from datetime import datetime
import json
import sqlite3

from ocr import DB
from robert_review import review, export, compact
from transfer import snapshot


def apply(db, changes):
    with db:
        db.execute('BEGIN IMMEDIATE')
        update_rows(db, changes)


def update_rows(db, changes):
    """Caller owns the transaction, including the FTS rebuild."""
    db.execute("""CREATE TABLE IF NOT EXISTS corrections_robert(
        id INTEGER PRIMARY KEY, expression TEXT, exemple TEXT, indice TEXT, resultat TEXT)""")
    for cid, page, word, reason, expr, ex, parts, _ in changes:
        before = compact(expr + ex).replace(':', '')
        after = compact(''.join(a + b for a,b in parts)).replace(':', '')
        if before != after or len(parts) < 2:
            raise ValueError(f'Invalid split {cid}')
        result = db.execute("""UPDATE collocations_robert SET expression=?,exemple=?
            WHERE id=? AND page_pdf=? AND expression=? AND coalesce(exemple,'')=coalesce(?,'')
            AND article_id IN (SELECT id FROM articles_robert WHERE lemme=?)
            AND construction != 'Remarque'""",
            (parts[0][0], parts[0][1] or None, cid, page, expr, ex, word))
        if result.rowcount != 1:
            raise ValueError(f'Stale or ineligible row {cid}')
        ids = [cid]
        for label, example in parts[1:]:
            ids.append(db.execute("""INSERT INTO collocations_robert
                (article_id,page_pdf,construction,expression,exemple,confiance)
                SELECT article_id,page_pdf,construction,?,?,confiance
                FROM collocations_robert WHERE id=?""", (label, example or None, cid)).lastrowid)
        db.execute('INSERT INTO corrections_robert VALUES (?,?,?,?,?)',
                   (cid, expr, ex, reason, json.dumps(list(zip(ids, parts)), ensure_ascii=False)))
    db.execute("INSERT INTO recherche_robert(recherche_robert) VALUES ('rebuild')")
    db.execute("INSERT INTO recherche_robert(recherche_robert,rank) VALUES ('integrity-check',1)")
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('Foreign key violation')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    changes = [row for row in review(strict=True) if row[6]]
    print(len(changes), 'splits,', sum(len(r[6])-1 for r in changes), 'additional rows', flush=True)
    if not args.apply or not changes:
        return
    backup = DB.with_name(datetime.now().strftime('before-robert-%Y%m%d-%H%M%S.db'))
    backup.touch(mode=0o600, exist_ok=False)
    snapshot(DB, backup)
    print('Backup', backup, flush=True)
    with closing(sqlite3.connect(DB, timeout=30)) as db:
        apply(db, changes)
    print('Committed. Refreshing review files.', flush=True)
    export()


if __name__ == '__main__':
    main()
