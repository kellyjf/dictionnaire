"""Create a private, portable project archive from consistent SQLite backups."""
import argparse
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def snapshot(source, target):
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as db:
        with closing(sqlite3.connect(target)) as copy:
            db.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError(f'Integrity check failed for {source.name}')


def bundle(dictionary_only=False):
    destination = ROOT / 'exports'
    destination.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    name = 'dictionary-data' if dictionary_only else 'dictionnaire'
    archive = destination / f'{name}-{stamp}.tar.gz'
    files = [ROOT / 'data/dictionnaire.db']
    if not dictionary_only:
        files += [ROOT / x for x in ('README.md', 'requirements.txt', '.gitignore')]
        for pattern in ('src/*.py', 'src/tests/*.py', 'src/*.sql', 'src/*.html', 'docs/*.md'):
            files.extend(ROOT.glob(pattern))
        for optional in ('data/apprentissage.db', 'sources/grammar.db',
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
                    snapshot(path, backup)
                    path = backup
                out.add(path, arcname=str(member), recursive=False)
        tmp.chmod(0o600)
        archive.hardlink_to(tmp)
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dictionary-only', action='store_true',
                        help='Export only data/dictionnaire.db after a load')
    print(bundle(parser.parse_args().dictionary_only))
