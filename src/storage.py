"""Store a lookup and its ordered lexical data in one transaction."""
import json
from pathlib import Path

from lexeme import LexicalResult


def initialize_schema(db):
    db.execute('PRAGMA foreign_keys = ON')
    legacy = any(row[1] == 'words' for row in db.execute('PRAGMA table_info(entries)'))
    schema = Path(__file__).with_name('schema.sql').read_text()
    rename = 'ALTER TABLE entries RENAME TO old_entries;' if legacy else ''
    with db:
        db.executescript('BEGIN IMMEDIATE;\n' + rename + schema)
        if legacy:
            db.execute('''INSERT INTO entries(word,model,cost_usd,created_at)
                          SELECT word,model,cost_usd,created_at FROM old_entries''')
            for query, payload in db.execute('SELECT word,words FROM old_entries'):
                words = json.loads(payload)
                LexicalResult(words=words)
                insert_words(db, query, words)
            db.execute('DROP TABLE old_entries')


def save(db, query, words, model, cost):
    with db:
        db.execute('INSERT INTO entries(word,model,cost_usd) VALUES (?,?,?)',
                   (query, model, float(cost)))
        insert_words(db, query, words)


def insert_words(db, query, words):
    for word in words:
        lid = db.execute('INSERT INTO lexemes(requete,lemme,categorie,genre) VALUES (?,?,?,?)',
                         (query, word['lemma'], word['part_of_speech'], word['gender'])).lastrowid
        for key, gender, number in [('feminine_forms', 'féminin', 'singulier'),
                                    ('plural_forms', None, 'pluriel'),
                                    ('feminine_plural_forms', 'féminin', 'pluriel')]:
            db.executemany('INSERT INTO formes_flechies(lexeme_id,forme,genre,nombre) VALUES (?,?,?,?)',
                           [(lid, form, gender, number) for form in word[key]])
        db.executemany('INSERT INTO prononciations(lexeme_id,api) VALUES (?,?)',
                       [(lid, ipa) for ipa in word['ipa']])
        db.executemany('INSERT INTO collocations(lexeme_id,expression) VALUES (?,?)',
                       [(lid, phrase) for phrase in word['collocations']])
        for sense in word['senses']:
            sid = db.execute('''INSERT INTO sens(lexeme_id,numero,definition,exemple,registre)
                                VALUES (?,?,?,?,?)''',
                             (lid, sense['sense_id'], sense['gloss'], sense['example'],
                              sense['register'])).lastrowid
            db.executemany('INSERT INTO collocations(sens_id,expression) VALUES (?,?)',
                           [(sid, phrase) for phrase in sense['collocations']])
            relations = [(sid, 'synonyme', t, None) for t in sense['synonyms']]
            relations += [(sid, 'antonyme', t, None) for t in sense['antonyms']]
            relations += [(sid, 'quasi-synonyme', t['lemma'], t['nuance'])
                          for t in sense['near_synonyms']]
            db.executemany('''INSERT INTO relations_lexicales(sens_id,type_relation,terme_cible,nuance)
                              VALUES (?,?,?,?)''', relations)
            db.executemany('INSERT INTO constructions(sens_id,construction,exemple) VALUES (?,?,?)',
                           [(sid, v['construction'], v['example']) for v in sense['valences']])
