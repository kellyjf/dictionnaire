"""Personal expressions belong to the open library, separate from imported rows."""
from dataclasses import dataclass
import sqlite3
from unicodedata import combining, normalize


@dataclass(frozen=True)
class Expression:
    id: int
    phrase: str
    definition: str
    example: str
    words: tuple[int, ...]
    personal: bool = False
    source: str = ''
    original_id: int | None = None


def phrase_key(text):
    return normalize('NFC', ' '.join(text.split()).replace('’', "'").casefold())


def search_key(text):
    text = text.casefold().replace('’', "'").replace('œ', 'oe')
    return ''.join(c for c in normalize('NFD', text) if not combining(c))


def personal(db):
    # Older libraries and read-only dictionaries need no migration to browse.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='expressions_personnelles'").fetchone():
        return {}
    words = {}
    for eid, lid in db.execute("""SELECT expression_id,lexeme_id FROM mots_expressions_personnelles
                                 ORDER BY expression_id,position"""):
        words.setdefault(eid, []).append(lid)
    return {eid: Expression(eid, phrase, gloss, example, tuple(words.get(eid, ())), True, source, original)
            for eid, phrase, gloss, example, source, original in db.execute(
                'SELECT id,expression,definition,exemple,source,original_id FROM expressions_personnelles ORDER BY id DESC')}


def entries(db, edits, lid=None):
    """A revision replaces the imported row, including when its word links move."""
    replaced = set()
    for entry in edits.values():
        if entry.original_id is not None:
            replaced.add(entry.original_id)
        if lid is None or lid in entry.words:
            yield entry
    sql = 'SELECT id,expression,definition,exemple,lexeme_id FROM expressions'
    args = ()
    if lid is not None:
        sql += ' WHERE lexeme_id=?'
        args = (lid,)
    for eid, phrase, gloss, example, word in db.execute(sql + ' ORDER BY id', args):
        if eid not in replaced:
            yield Expression(eid, phrase, gloss, example, (word,))


def save(db, phrase, definition='', example='', words=(), previous=None, source=''):
    """Store one phrase and its ordered dictionary links atomically."""
    phrase = phrase.strip()
    if not phrase:
        raise ValueError('An expression is required')
    db.execute('SAVEPOINT edit_expression')
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS expressions_personnelles (
            id INTEGER PRIMARY KEY AUTOINCREMENT, cle TEXT NOT NULL,
            expression TEXT NOT NULL, definition TEXT NOT NULL, exemple TEXT NOT NULL,
            source TEXT NOT NULL, original_id INTEGER UNIQUE REFERENCES expressions ON DELETE SET NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_expressions_personnelles
                      ON expressions_personnelles(cle) WHERE original_id IS NULL""")
        db.execute("""CREATE TABLE IF NOT EXISTS mots_expressions_personnelles (
            expression_id INTEGER NOT NULL REFERENCES expressions_personnelles ON DELETE CASCADE,
            lexeme_id INTEGER NOT NULL REFERENCES lexemes ON DELETE CASCADE,
            position INTEGER NOT NULL, PRIMARY KEY(expression_id,lexeme_id))""")
        values = (phrase_key(phrase), phrase, definition.strip(), example.strip(), source.strip())
        if previous and previous.personal:
            eid = previous.id
            cursor = db.execute("""UPDATE expressions_personnelles
                SET cle=?,expression=?,definition=?,exemple=?,source=? WHERE id=?""", (*values, eid))
            if not cursor.rowcount:
                raise sqlite3.IntegrityError('Expression no longer exists')
            db.execute('DELETE FROM mots_expressions_personnelles WHERE expression_id=?', (eid,))
        else:
            original = previous.id if previous else None
            eid = db.execute("""INSERT INTO expressions_personnelles
                (cle,expression,definition,exemple,source,original_id)
                VALUES (?,?,?,?,?,?)""", (*values, original)).lastrowid
        db.executemany('INSERT INTO mots_expressions_personnelles VALUES (?,?,?)',
                       [(eid, lid, i) for i, lid in enumerate(dict.fromkeys(words))])
    except Exception:
        db.execute('ROLLBACK TO edit_expression')
        raise
    finally:
        db.execute('RELEASE edit_expression')
    return eid


def delete(db, entry):
    if not entry.personal:
        raise ValueError('Imported expression')
    with db:
        db.execute('DELETE FROM expressions_personnelles WHERE id=?', (entry.id,))
