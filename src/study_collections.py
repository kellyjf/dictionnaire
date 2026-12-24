"""Named tags for study materials. Each study type has its own membership table."""
from interface_language import ui
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
import sqlite3

UNTAGGED = "untagged"

@dataclass
class Organization:
    names: dict = field(default_factory=dict)
    members: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path):
        if not path.is_file():
            return cls()
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='collections_etude'").fetchone():
                return cls()
            names = dict(db.execute('SELECT id, nom FROM collections_etude ORDER BY nom COLLATE NOCASE'))
            members = {cid: set() for cid in names}
            for cid, gid in db.execute('SELECT collection_id, groupe_id FROM collections_nuances'):
                members[cid].add(gid)
            return cls(names, members)

    def filters(self):
        yield ui('Toutes les étiquettes'), None
        yield ui('Sans étiquette'), UNTAGGED
        for cid, name in self.names.items():
            yield name, cid

    def matches(self, gid, cid):
        if cid == UNTAGGED:
            return not any(gid in ids for ids in self.members.values())
        return cid is None or gid in self.members[cid]

    def labels(self, gid):
        return [name for cid, name in self.names.items() if gid in self.members[cid]]


def ensure_tables(db):
    db.execute('''CREATE TABLE IF NOT EXISTS collections_etude(
        id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK(length(trim(nom))>0))''')
    db.execute('''CREATE TABLE IF NOT EXISTS collections_nuances(
        collection_id INTEGER REFERENCES collections_etude ON DELETE CASCADE,
        groupe_id INTEGER REFERENCES groupes ON DELETE CASCADE,
        PRIMARY KEY(collection_id, groupe_id))''')


@contextmanager
def edit(path):
    with closing(sqlite3.connect(path, timeout=3)) as db, db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        ensure_tables(db)
        yield db


def create(path, name, gid):
    with edit(path) as db:
        cid = db.execute('INSERT INTO collections_etude(nom) VALUES(?)', (name.strip(),)).lastrowid
        db.execute('INSERT INTO collections_nuances VALUES(?,?)', (cid, gid))


def rename(path, cid, name):
    with edit(path) as db:
        db.execute('UPDATE collections_etude SET nom=? WHERE id=?', (name.strip(), cid))


def remove(path, cid):
    with edit(path) as db:
        db.execute('DELETE FROM collections_etude WHERE id=?', (cid,))


def assign(path, cid, gid, included):
    with edit(path) as db:
        if included:
            db.execute('INSERT OR IGNORE INTO collections_nuances VALUES(?,?)', (cid, gid))
        else:
            db.execute('DELETE FROM collections_nuances WHERE collection_id=? AND groupe_id=?', (cid, gid))


def add_tags(path, assignments):
    """Add a batch atomically, retaining unrelated tags and memberships."""
    with edit(path) as db:
        assign_tags(db, assignments)


def assign_tags(db, assignments):
    """Add memberships inside the caller's transaction."""
    existing = {name.casefold(): cid for cid, name in db.execute('SELECT id, nom FROM collections_etude')}
    for name, gids in assignments.items():
        cid = existing.get(name.casefold())
        if cid is None:
            cid = db.execute('INSERT INTO collections_etude(nom) VALUES(?)', (name,)).lastrowid
            existing[name.casefold()] = cid
        db.executemany('INSERT OR IGNORE INTO collections_nuances VALUES(?,?)',
                       [(cid, gid) for gid in gids])
