"""Read-only dictionary lookup for Missions. Only the selected phrase enters a draft."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from dictionary_expressions import personal, search_key


@dataclass(frozen=True)
class Expression:
    id: int
    phrase: str
    headword: str
    definition: str
    example: str


def dictionary_rows(db):
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='expressions'").fetchone():
        yield from db.execute("""SELECT e.id, e.expression, l.lemme, e.definition, e.exemple
            FROM expressions e JOIN lexemes l ON l.id=e.lexeme_id
            WHERE trim(e.expression)<>''""")


def snapshot_expressions(source, trial):
    """Prepare a separate lexical file for an empty trial, never replacing an existing file."""
    trial = Path(trial).resolve(strict=True)
    source = Path(source).resolve(strict=True)
    if source.samefile(trial):
        raise ValueError('Choose a separate trial.')
    path = trial.with_suffix('.expressions.db')
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro', uri=True)) as original:
        rows = list(dictionary_rows(original))
    if not rows:
        raise ValueError('Empty expression catalog.')
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE phrases(id INTEGER PRIMARY KEY, phrase, headword, definition, example)')
        db.executemany('INSERT INTO phrases VALUES (?,?,?,?,?)', rows)
    return len(rows)


def expressions(db):
    rows = list(dictionary_rows(db))
    main = db.execute('PRAGMA database_list').fetchone()[2]
    if not rows and main:
        path = Path(main).with_suffix('.expressions.db')
        if path.is_file():
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as catalog:
                rows = catalog.execute('SELECT id,phrase,headword,definition,example FROM phrases').fetchall()
    # Keep the optional lexical snapshot private and read-only. Apply only edits
    # made in this open library, and never copy source notes into the lesson.
    edits = personal(db)
    if edits:
        words = dict(db.execute('SELECT id,lemme FROM lexemes'))
        replaced = {e.original_id for e in edits.values()}
        rows = [r for r in rows if r[0] not in replaced]
        for e in edits.values():
            # Negative IDs keep additions distinct from the dictionary's positive IDs.
            headword = ', '.join(words[lid] for lid in e.words)
            rows.append((e.original_id or -e.id, e.phrase, headword, e.definition, e.example))
    return sorted((Expression(*row) for row in rows), key=lambda e: (search_key(e.phrase),e.id))
