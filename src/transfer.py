"""Create a private, portable project archive from consistent SQLite backups."""
import argparse
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import tarfile
from tempfile import TemporaryDirectory
from library_db import consolidated

ROOT = Path(__file__).resolve().parents[1]


def snapshot(source, target):
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as db:
        with closing(sqlite3.connect(target)) as copy:
            db.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError(f'Integrity check failed for {source.name}')


def dictionary_snapshot(source, target):
    """Export only tables defined by the lexical schema into a fresh file."""
    if target.exists():
        raise FileExistsError(target)
    with closing(sqlite3.connect(target, uri=True)) as db, db:
        db.executescript((ROOT/'src/schema.sql').read_text())
        tables = [row[1] for row in db.execute('PRAGMA main.table_list')
                  if row[2] == 'table' and not row[1].startswith('sqlite_')]
        db.execute('ATTACH ? AS original', (source.resolve().as_uri()+'?mode=ro',))
        db.execute('BEGIN')
        for name in tables:
            columns = ','.join(f'"{col[1]}"' for col in db.execute(f'PRAGMA main.table_info("{name}")'))
            db.execute(f'INSERT INTO main."{name}" ({columns}) SELECT {columns} FROM original."{name}"')
        db.execute("INSERT INTO recherche_robert(recherche_robert) VALUES('rebuild')")
        if db.execute('PRAGMA main.foreign_key_check').fetchone() or db.execute(
                'PRAGMA main.integrity_check').fetchall() != [('ok',)]:
            raise ValueError('Invalid dictionary export')


def bundle(dictionary_only=False):
    destination = ROOT / 'exports'
    destination.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    name = 'dictionary-data' if dictionary_only else 'dictionnaire'
    archive = destination / f'{name}-{stamp}.tar.gz'
    files = [ROOT / 'data/dictionnaire.db']
    if not dictionary_only:
        files += [ROOT / x for x in ('README.md', 'PROJECT_CONTEXT.md', 'requirements.txt', '.gitignore')]
        for pattern in ('src/*.py', 'src/tests/*.py', 'src/*.sql', 'src/*.html', 'docs/*.md'):
            files.extend(ROOT.glob(pattern))
        grammar = ROOT / 'src/grammar'
        files.extend(p for p in grammar.rglob('*') if p.is_file() and
                     p.suffix in {'.py', '.sql', '.tsv', '.html', '.js', '.css'})
    merged = consolidated(files[0])
    if not dictionary_only and not merged:
        files.extend((ROOT / 'exports/nuances').glob('*.png'))
        for code in ('etudiant', 'enseignant', 'precis', 'pbu'):
            for folder in ('exports', 'sources'):
                pdf = ROOT / folder / f'{code}.pdf'
                if pdf.is_file():
                    files.append(pdf)
                    break
        grammar_db = 'data/grammar.db' if (ROOT / 'data/grammar.db').is_file() else 'sources/grammar.db'
        for optional in ('data/apprentissage.db', grammar_db, 'exports/etymologies.json',
                         'data/nuances.db', 'sources/Nuances.pdf', 'exports/nuances.tsv',
                         'sources/DICTIONNAIRE DES COMBINAISONS DE MOTS Le Robert.pdf'):
            if (ROOT / optional).is_file():
                files.append(ROOT / optional)
    with TemporaryDirectory(dir=destination) as folder:
        tmp = Path(folder) / archive.name
        with tarfile.open(tmp, 'w:gz', compresslevel=3) as out:
            for path in files:
                member = path.relative_to(ROOT)
                if path.suffix == '.db':
                    backup = Path(folder) / path.name
                    if dictionary_only:
                        dictionary_snapshot(path, backup)
                        member = Path('exports/dictionary-only.db')
                    else:
                        snapshot(path, backup)
                    backup.chmod(0o600)
                    path = backup
                out.add(path, arcname=str(member), recursive=False)
        tmp.chmod(0o600)
        archive.hardlink_to(tmp)
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dictionary-only', action='store_true',
                        help='Export lexical tables to exports/dictionary-only.db inside the archive')
    print(bundle(parser.parse_args().dictionary_only))
