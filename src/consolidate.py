"""One-time offline migration. Quit all writers before running with --apply."""
import argparse
from contextlib import closing
from datetime import datetime
import json
import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path

from library_db import DB, ROOT, consolidated, store_file
from transfer import snapshot


def copy_tables(db, schema):
    # Rebuild virtual tables through their public API, never copy FTS shadow tables.
    names = {r[1] for r in db.execute(f'PRAGMA {schema}.table_list')
             if r[2] in ('table', 'virtual') and not r[1].startswith('sqlite_')}
    if not names:
        raise ValueError(f'No tables in {schema}. Check the source and SQLite version (3.37+).')
    for kind, name, table, sql in db.execute(
            f"SELECT type,name,tbl_name,sql FROM {schema}.sqlite_master "
            "WHERE sql IS NOT NULL ORDER BY type='table' DESC"):
        if table not in names:
            continue
        target = 'pages_difficultes' if schema == 'difficulty' and name == 'pages' else name
        if target != name:
            sql = sql.replace('TABLE pages(', 'TABLE pages_difficultes(', 1)
        db.execute(sql)
        if kind != 'table':
            continue
        db.execute(f'INSERT INTO "{target}"(rowid,' + ','.join(
            '"' + r[1] + '"' for r in db.execute(f'PRAGMA {schema}.table_info("{name}")'))
            + f') SELECT rowid,* FROM {schema}."{name}"')
        if db.execute(f'SELECT count(*) FROM "{target}"').fetchone() != db.execute(
                f'SELECT count(*) FROM {schema}."{name}"').fetchone():
            raise ValueError(name)


def merge(path, root=ROOT):
    grammar = root/'data/grammar.db'
    sources = dict(study=root/'data/apprentissage.db', nuance=root/'data/nuances.db',
                   difficulty=root/'data/difficultes.db',
                   grammar=grammar if grammar.exists() else root/'sources/grammar.db')
    with closing(sqlite3.connect(path, uri=True)) as db, db:
        for schema, source in sources.items():
            db.execute(f'ATTACH ? AS {schema}', (source.resolve().as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        db.execute('CREATE TABLE library_files(name TEXT PRIMARY KEY,stamp INTEGER,sha256 TEXT,content BLOB)')
        for schema in sources:
            copy_tables(db, schema)
        db.execute('CREATE TABLE etymologies(lemme TEXT PRIMARY KEY, notices TEXT NOT NULL)')
        records = json.loads((root/'exports/etymologies.json').read_text(encoding='utf8'))
        db.executemany('INSERT INTO etymologies VALUES (?,?)',
                       ((word, json.dumps(data, ensure_ascii=False)) for word, data in records.items()))
        files = [root/'sources/Nuances.pdf', root/'sources/DICTIONNAIRE DES COMBINAISONS DE MOTS Le Robert.pdf']
        for code in ('precis', 'etudiant', 'enseignant', 'pbu'):
            pdf = root/f'exports/{code}.pdf'
            files.append(pdf if pdf.exists() else root/f'sources/{code}.pdf')
        for name, in db.execute('SELECT name FROM books'):
            pdf = root/'sources/difficultes'/name
            files.append(pdf if pdf.is_file() else root/'sources'/name)
        for pdf in list(files):
            ocr = root/'exports'/(pdf.stem+' - OCR.pdf')
            if ocr.exists():
                files.append(ocr)
        files.extend((root/'exports/nuances').glob('*.png'))
        for file in files:
            store_file(db, file, root)
        for table in ('search_fts','recherche_robert'):
            db.execute(f"INSERT INTO {table}({table}) VALUES('integrity-check')")
        if db.execute('PRAGMA main.integrity_check').fetchall() != [('ok',)]:
            raise ValueError('Integrity check failed')
        error = db.execute('PRAGMA main.foreign_key_check').fetchone()
        if error:
            raise ValueError(error)
        print(len(files), 'files,', len(records), 'etymologies')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if consolidated():
        raise SystemExit('Already consolidated')
    if args.apply:
        backup = DB.with_name(datetime.now().strftime('before-merge-%Y%m%d-%H%M%S.db'))
        backup.touch(mode=0o600, exist_ok=False)
        snapshot(DB, backup)
        print('Backup:', backup)
        DB.chmod(0o600)
        merge(DB)
    else:
        with TemporaryDirectory() as folder:
            trial = Path(folder)/DB.name
            snapshot(DB, trial)
            merge(trial)
            print('Trial only')
