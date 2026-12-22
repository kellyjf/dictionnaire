import json
import sqlite3
import unittest

from storage import initialize_schema, save


def reconstruct(db, query):
    def rows(sql, key):
        return db.execute('SELECT ' + sql + ' ORDER BY id', (key,))

    def values(sql, key):
        return [v for v, in rows(sql, key)]

    words = []
    for lid, lemma, pos, gender in rows('id,lemme,categorie,genre FROM lexemes WHERE requete=?', query):
        word = dict(lemma=lemma, part_of_speech=pos, gender=gender, senses=[],
                    feminine_forms=[], plural_forms=[], feminine_plural_forms=[],
                    ipa=values('api FROM prononciations WHERE lexeme_id=?', lid),
                    collocations=values('expression FROM collocations WHERE lexeme_id=?', lid))
        for form, genre, number in rows('forme,genre,nombre FROM formes_flechies WHERE lexeme_id=?', lid):
            key = ('feminine_' if genre else '') + ('plural_' if number == 'pluriel' else '') + 'forms'
            word[key].append(form)
        for sid, n, gloss, example, register in rows(
                'id,numero,definition,exemple,registre FROM sens WHERE lexeme_id=?', lid):
            sense = dict(sense_id=n, gloss=gloss, example=example, register=register,
                         synonyms=[], antonyms=[], near_synonyms=[],
                         collocations=values('expression FROM collocations WHERE sens_id=?', sid),
                         valences=[dict(construction=c, example=e) for c, e in
                                   rows('construction,exemple FROM constructions WHERE sens_id=?', sid)])
            for kind, target, nuance in rows(
                    'type_relation,terme_cible,nuance FROM relations_lexicales WHERE sens_id=?', sid):
                if kind == 'quasi-synonyme':
                    sense['near_synonyms'].append(dict(lemma=target, nuance=nuance))
                else:
                    sense[{'synonyme':'synonyms', 'antonyme':'antonyms'}[kind]].append(target)
            word['senses'].append(sense)
        words.append(word)
    return words


class Storage(unittest.TestCase):
    def test_migration_and_save(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        sense = dict(sense_id=1, gloss='rapide', example='Il est vif.', register='courant',
                     synonyms=['alerte'], antonyms=['lent'], collocations=['esprit vif'],
                     near_synonyms=[dict(lemma='agile', nuance='mouvement')],
                     valences=[dict(construction='vif à', example='Vif à réagir.')])
        word = dict(lemma='vif', part_of_speech='adjectif', gender=None, feminine_forms=['vive'],
                    plural_forms=['vifs'], feminine_plural_forms=['vives'], ipa=['/vif/'],
                    collocations=['très vif'], senses=[sense])
        words = [word, dict(word, part_of_speech='nom', gender='masculin')]
        db.execute('CREATE TABLE entries(word,words,model,cost_usd,created_at)')
        db.execute("INSERT INTO entries VALUES ('vif',?,'test',0,'today')", (json.dumps(words),))
        db.commit()
        initialize_schema(db)
        initialize_schema(db)
        save(db, 'vifs', words, 'test', 0)
        for query in ['vif', 'vifs']:
            self.assertEqual(reconstruct(db, query), words)
        with self.assertRaises(sqlite3.IntegrityError):
            save(db, 'bad', [word, dict(word, lemma=None)], 'test', 0)
        self.assertFalse(db.execute("SELECT 1 FROM entries WHERE word='bad'").fetchone())
        self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
