"""Store a lookup and its ordered lexical data in one transaction."""
import hashlib
import json
from pathlib import Path

from lexeme import OriginalWord


def initialize_schema(db):
    db.execute('PRAGMA foreign_keys = ON')
    legacy = any(row[1] == 'words' for row in db.execute('PRAGMA table_info(entries)'))
    schema = Path(__file__).with_name('schema.sql').read_text()
    rename = 'ALTER TABLE entries RENAME TO old_entries;' if legacy else ''
    with db:
        db.executescript('BEGIN IMMEDIATE;\n' + rename + schema)
        if not any(r[1] == 'pronominal' for r in db.execute('PRAGMA table_info(details_sens)')):
            db.execute('ALTER TABLE details_sens ADD COLUMN pronominal INTEGER CHECK(pronominal IN (0,1))')
        if legacy:
            db.execute('''INSERT INTO entries(word,model,cost_usd,created_at)
                          SELECT word,model,cost_usd,created_at FROM old_entries''')
            for query, payload in db.execute('SELECT word,words FROM old_entries'):
                words = json.loads(payload)
                for word in words:
                    OriginalWord.model_validate(word)
                insert_words(db, query, words)
            db.execute('DROP TABLE old_entries')


def save(db, query, words, model, cost, meta=None):
    with db:
        db.execute('INSERT INTO entries(word,model,cost_usd) VALUES (?,?,?)',
                   (query, model, float(cost)))
        insert_words(db, query, words)
        if meta:
            record_generation(db, query, meta, cost)


def insert_words(db, query, words):
    for word in words:
        fingerprint = None
        if 'idioms' in word:
            # Reuse only identical analyses. Equal lemmas can be homonyms.
            fingerprint = hashlib.sha256(json.dumps(word, sort_keys=True).encode()).hexdigest()
            match = db.execute('SELECT lexeme_id FROM details_lexemes WHERE empreinte=?',
                               (fingerprint,)).fetchone()
            if match:
                db.execute('INSERT OR IGNORE INTO variantes_requetes VALUES (?,?)', (query, match[0]))
                continue
        lid = db.execute('INSERT INTO lexemes(requete,lemme,categorie,genre) VALUES (?,?,?,?)',
                         (query, word['lemma'], word['part_of_speech'], word['gender'])).lastrowid
        if fingerprint:
            word_details(db, lid, word, fingerprint)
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
            if fingerprint:
                sense_details(db, sid, sense)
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


def word_details(db, lid, word, fingerprint=None):
    db.execute('INSERT INTO details_lexemes VALUES (?,?,?,?,?)',
               (lid, word['verb_group'], word['auxiliary'], word['past_participle'], fingerprint))
    db.executemany('INSERT INTO expressions(lexeme_id,expression,definition,exemple) VALUES (?,?,?,?)',
                   [(lid, x['expression'], x['definition'], x['example']) for x in word['idioms']])


def sense_details(db, sid, sense):
    db.execute('INSERT INTO details_sens VALUES (?,?,?,?,?,?)',
               (sid, sense['cefr'], sense['transitivity'], sense['usage_note'], sense['region'], sense['pronominal']))
    db.executemany('INSERT INTO traductions(sens_id,anglais) VALUES (?,?)',
                   [(sid, text) for text in sense['english']])


def record_generation(db, query, meta, cost):
    u = meta['usage']
    db.execute('''INSERT INTO generations
        (requete,modele,version_prompt,reponse_id,duree_s,cout_usd,
         tokens_entree,tokens_cache,tokens_sortie,tokens_raisonnement)
        VALUES (?,?,?,?,?,?,?,?,?,?)''',
        (query, meta['model'], meta['prompt_version'], meta['response_id'], meta['duration_s'],
         float(cost), u['input_tokens'], u['cached_input_tokens'], u['output_tokens'], u['reasoning_tokens']))


def existing_words(db, query):
    words = []
    for lid, lemma, category, gender in db.execute('''
            SELECT id,lemme,categorie,genre FROM lexemes
            LEFT JOIN details_lexemes ON lexeme_id=id
            WHERE requete=? AND lexeme_id IS NULL ORDER BY id''', (query,)):
        senses = [dict(sense_id=sid, gloss=gloss, example=example, register=register)
                  for sid, gloss, example, register in db.execute(
                      'SELECT id,definition,exemple,registre FROM sens WHERE lexeme_id=? ORDER BY id', (lid,))]
        words.append(dict(lexeme_id=lid, lemma=lemma, part_of_speech=category, gender=gender, senses=senses))
    return words


def enrich(db, query, original, result, meta, cost):
    for rows, expected, key in [
        (result['words'], original, 'lexeme_id'),
        (result['senses'], [s for w in original for s in w['senses']], 'sense_id')
    ]:
        if sorted(r[key] for r in rows) != sorted(r[key] for r in expected):
            raise ValueError(f'Unexpected or missing {key} in enrichment')
    with db:
        for word in result['words']:
            word_details(db, word['lexeme_id'], word)
        for sense in result['senses']:
            sense_details(db, sense['sense_id'], sense)
        record_generation(db, query, meta, cost)
