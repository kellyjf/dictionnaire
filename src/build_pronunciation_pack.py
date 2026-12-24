"""Extract portable minimal-pair exercises from a read-only Dictionnaire."""
import argparse
from collections import defaultdict
from contextlib import closing
from itertools import product
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unicodedata

DATA = Path(__file__).resolve().parents[1] / 'data'
SETS = {
    'Oral vowels': ('yu','iy','iu','eɛ','øœ','oɔ','ɛœ','øo','aɔ','ei','ou','ɛa','əø'),
    'Nasal vowels': (('ɛ̃','ɑ̃'), ('ɑ̃','ɔ̃'), ('ɛ̃','ɔ̃'), ('ɛ̃','œ̃'),
                     ('o','ɔ̃'), ('a','ɑ̃'), ('ɛ','ɛ̃'), ('ɔ','ɔ̃'), ('œ','œ̃')),
    'Voicing': ('pb','td','kɡ','fv','sz','ʃʒ'),
    'Other consonants': ('sʃ','zʒ','lʁ','mn','nɲ','bv','pt','tk','fs','vw','jw','wɥ'),
    'Three-way': ('iyu', ('ɛ̃','ɑ̃','ɔ̃'), 'ptk'),
}
VOWELS = set('aeɛiɔouyøœəɑ') | {'ɛ̃','ɑ̃','ɔ̃','œ̃'}
ALLOWED = VOWELS | set('ptkbdɡfsʃvzʒmnɲŋlʁjwɥ')


def phones(value):
    parts = []
    for c in unicodedata.normalize('NFD', value.strip('/[]')).replace('g','ɡ').replace('r','ʁ'):
        if c in '.ˈˌ':
            continue
        if c == '̃' and parts:
            parts[-1] += c
        else:
            parts.append(c)
    if not set(parts) <= ALLOWED or not set(parts) & VOWELS:
        return ()
    return tuple(parts)


def vocabulary(db):
    rows = db.execute("""
        WITH first_sense AS (
          SELECT lexeme_id, min(id) AS id FROM sens GROUP BY lexeme_id
        ), english AS (
          SELECT sens_id,group_concat(anglais, ', ') AS gloss FROM traductions GROUP BY sens_id
        )
        SELECT l.lemme,p.api,l.categorie,d.niveau_cecr,f.rank,e.gloss,s.exemple
        FROM lexemes l JOIN prononciations p ON p.lexeme_id=l.id
        JOIN first_sense a ON a.lexeme_id=l.id JOIN sens s ON s.id=a.id
        LEFT JOIN details_sens d ON d.sens_id=s.id LEFT JOIN english e ON e.sens_id=s.id
        LEFT JOIN frequencies f ON f.word=l.lemme
        ORDER BY l.lemme,d.niveau_cecr IS NULL,d.niveau_cecr,l.id,p.id""")
    seen = defaultdict(dict)
    for word, ipa, pos, level, rank, gloss, example in rows:
        if word.isalpha() and word.islower():
            seen[word].setdefault(phones(ipa), (word, pos, level, rank, gloss, example))
    for readings in seen.values():
        if len(readings) == 1:
            sounds, entry = next(iter(readings.items()))
            if sounds:
                yield sounds, entry


def exercises(index):
    for kind, contrasts in SETS.items():
        for contrast in contrasts:
            for sounds, ids in index.items():
                for i, sound in enumerate(sounds):
                    if sound != contrast[0]:
                        continue
                    choices = [ids] + [index.get(sounds[:i]+(v,)+sounds[i+1:], ()) for v in contrast[1:]]
                    for group in product(*choices):
                        yield kind, ' – '.join(contrast), *group, *([None] if len(group)==2 else [])


def build(source, output):
    if output.exists():
        with closing(sqlite3.connect(output.resolve().as_uri()+'?mode=ro', uri=True)) as existing:
            if existing.execute('PRAGMA application_id').fetchone()[0] != 0x564F5950:
                raise ValueError('Refusing to replace a file other than a Voyelles pack.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        path = Path(temp)/'pack.db'
        with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True)) as db, \
                closing(sqlite3.connect(path)) as pack:
            pack.executescript("""
                PRAGMA application_id=0x564F5950;
                PRAGMA user_version=1;
                CREATE TABLE words(id INTEGER PRIMARY KEY, word TEXT UNIQUE, ipa TEXT, pos TEXT,
                                   level TEXT, rank INTEGER, english TEXT, example TEXT);
                CREATE TABLE exercises(kind TEXT, contrast TEXT, a INTEGER, b INTEGER, c INTEGER);
            """)
            index = defaultdict(list)
            for sounds, (word, *info) in vocabulary(db):
                row = pack.execute('INSERT INTO words VALUES(NULL,?,?,?,?,?,?,?)',
                                   (word, ''.join(sounds), *info))
                index[sounds].append(row.lastrowid)
            pack.executemany('INSERT INTO exercises VALUES(?,?,?,?,?)', exercises(index))
            pack.execute("""DELETE FROM words WHERE id NOT IN
                (SELECT a FROM exercises UNION SELECT b FROM exercises UNION SELECT c FROM exercises WHERE c IS NOT NULL)""")
            counts = dict(pack.execute('SELECT kind,count(*) FROM exercises GROUP BY kind'))
            if not counts:
                raise ValueError('No usable exercises found.')
            pack.commit()
            pack.execute('VACUUM')
            print(pack.execute('SELECT count(*) FROM words').fetchone()[0], 'words,',
                  sum(counts.values()), 'exercises', counts)
        path.replace(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=DATA/'dictionnaire.db')
    parser.add_argument('--output', type=Path, default=DATA/'pronunciation_pack.db')
    args = parser.parse_args()
    build(args.source, args.output)
