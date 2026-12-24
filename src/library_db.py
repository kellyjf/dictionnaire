"""Runtime paths for consolidated libraries and older split installations."""
from contextlib import closing
from pathlib import Path
import hashlib
import os
import sqlite3
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'data/dictionnaire.db'


def consolidated(path=DB):
    if not path.is_file():
        return False
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='library_files'").fetchone())


def component(name):
    return DB if consolidated() else ROOT / 'data' / name


def restore_files(path=DB, root=ROOT):
    """Recreate missing viewer files only, preserving the OCR index timestamps."""
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        for rowid, name, stamp, digest in db.execute(
                'SELECT rowid,name,stamp,sha256 FROM library_files'):
            target = root / name
            if not ((target.parent in (root/'sources', root/'exports', root/'sources/difficultes')
                     and target.suffix.lower() == '.pdf')
                    or (target.parent == root/'exports/nuances' and target.suffix == '.png'
                        and target.stem.isdecimal())):
                raise ValueError(name)
            if target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.resolve().is_relative_to(root.resolve()):
                raise ValueError(name)
            with NamedTemporaryFile(dir=target.parent) as tmp:
                h = hashlib.sha256()
                for chunk in file_chunks(db, rowid):
                    tmp.write(chunk)
                    h.update(chunk)
                if h.hexdigest() != digest:
                    raise ValueError(name)
                tmp.flush()
                os.utime(tmp.name, ns=(stamp, stamp))
                os.link(tmp.name, target)


def file_chunks(db, rowid):
    if hasattr(db, 'blobopen'):
        with db.blobopen('library_files', 'content', rowid, readonly=True) as blob:
            while chunk := blob.read(1024*1024):
                yield chunk
    else:  # Python 3.10
        yield db.execute('SELECT content FROM library_files WHERE rowid=?', (rowid,)).fetchone()[0]


def store_file(db, path, root=ROOT):
    name = str(path.relative_to(root))
    stat = path.stat()
    if not hasattr(db, 'blobopen'):
        data = path.read_bytes()
        db.execute('INSERT OR REPLACE INTO library_files VALUES (?,?,?,?)',
                   (name, stat.st_mtime_ns, hashlib.sha256(data).hexdigest(), data))
        return
    rowid = db.execute('INSERT OR REPLACE INTO library_files VALUES (?,?,?,zeroblob(?))',
                       (name, stat.st_mtime_ns, '', stat.st_size)).lastrowid
    h = hashlib.sha256()
    with path.open('rb') as src, db.blobopen('library_files', 'content', rowid) as blob:
        while chunk := src.read(1024*1024):
            blob.write(chunk)
            h.update(chunk)
        if blob.tell() != stat.st_size:
            raise ValueError(name)
    db.execute('UPDATE library_files SET sha256=? WHERE rowid=?', (h.hexdigest(), rowid))
