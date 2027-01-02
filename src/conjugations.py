"""Offline verb tables from the CC0 conjugaison.app catalog. No API credentials."""
import argparse
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
import string
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zlib


SOURCE = 'https://conjugaison.app'
SCHEMA = """CREATE TABLE IF NOT EXISTS conjugaisons (
    lemme TEXT PRIMARY KEY, version TEXT NOT NULL, modele TEXT, formes BLOB NOT NULL
) WITHOUT ROWID"""
PERSONS = ('je', 'tu', 'il', 'nous', 'vous', 'ils')
PARTICIPLES = ('masculin singulier', 'féminin singulier', 'masculin pluriel', 'féminin pluriel')
MODES = ('Indicatif', 'Subjonctif', 'Conditionnel', 'Impératif', 'Participe', 'Infinitif',
         'Gérondif', 'Tournure de phrase')


def normalize(word):
    return unicodedata.normalize('NFC', word.strip().casefold()).replace("'", '’')


def base(word):
    return re.sub(r'^(?:se |s’(?:(?:en|y) )?)', '', normalize(word))


def slug(word):
    text = unicodedata.normalize('NFD', normalize(word).replace('œ', 'oe').replace('æ', 'ae'))
    return re.sub('[ ’]', '-', ''.join(c for c in text if not unicodedata.combining(c)))


@dataclass
class Table:
    verb: str
    group: int
    auxiliary: str
    forms: dict
    mute_h: bool = False
    impersonal: bool = False
    model: str = ''
    version: str = ''

    def get(self, mood, tense):
        return self.forms.get(mood, {}).get(tense, {})


def parse(record, version=''):
    """Retain the source's actual person slots, including gaps on defective verbs."""
    if record['licence'] != 'CC0-1.0' or record['groupe'] not in (1, 2, 3):
        raise ValueError('Unexpected conjugation data')
    word = normalize(record['verbe'])
    forms = {}
    mute_h = word.startswith('s’h')
    for group in record['modes']:
        mood = group['mode']
        if mood not in MODES or mood in forms:
            raise ValueError('Unexpected mood')
        forms[mood] = {}
        for item in group['temps']:
            tense = item['nom']
            if not tense or tense in forms[mood] or not item['formes']:
                raise ValueError('Invalid tense')
            row = forms[mood][tense] = {}
            for entry in item['formes']:
                person = entry['pronom'] or ''
                value = normalize(entry['valeur'])
                if person not in (*PERSONS, *PARTICIPLES, 'composé', '') or person in row or not value:
                    raise ValueError('Invalid verb form')
                row[person] = value
                if person == 'je' and normalize(entry['texte']).startswith('j’h'):
                    mute_h = True
    table = Table(word, record['groupe'], record.get('auxiliaire', ''), forms, mute_h,
                  record['impersonnel'], version=version)
    if not word or table.get('Infinitif', 'Présent') != {'': word}:
        raise ValueError('Invalid infinitive')
    if not table.auxiliary and (past := table.get('Infinitif', 'Passé').get('')):
        table.auxiliary = past.split()[0]
    return table


def cached(db, word):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conjugaisons'").fetchone():
        return None
    row = db.execute('SELECT formes FROM conjugaisons WHERE lemme=?', (base(word),)).fetchone()
    if row:
        try:
            table = Table(**json.loads(zlib.decompress(row[0])))
            if base(table.verb) == base(word) and table.get('Infinitif', 'Présent') == {'': table.verb}:
                return table
        except (ValueError, TypeError, AttributeError, zlib.error):
            # A damaged cache entry can be replaced on the next explicit lookup.
            return None


def store(db, tables):
    """Save a complete import atomically without committing an outer transaction."""
    def rows():
        for table in tables:
            payload = json.dumps(vars(table), ensure_ascii=False, separators=(',', ':')).encode()
            yield base(table.verb), table.version, table.model or None, zlib.compress(payload)

    db.execute('SAVEPOINT verb_tables')
    try:
        db.execute(SCHEMA)
        db.executemany('''INSERT INTO conjugaisons VALUES (?,?,?,?)
            ON CONFLICT(lemme) DO UPDATE SET version=excluded.version,
                modele=excluded.modele, formes=excluded.formes
            WHERE formes<>excluded.formes''', rows())
    except BaseException:
        db.execute('ROLLBACK TO verb_tables')
        raise
    finally:
        db.execute('RELEASE verb_tables')


def download(path, limit):
    request = Request(SOURCE + '/' + path, headers={'User-Agent': 'Dictionnaire/1.0 (French desktop dictionary)'})
    with urlopen(request, timeout=12) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Unexpected response size')
    return data


def fetch(word):
    """Never accept another verb with the same unaccented slug (e.g. pécher / pêcher)."""
    name = slug(word)
    if not re.fullmatch('[a-z-]+', name):
        return None
    try:
        record = json.loads(download(name + '.json', 64 * 1024))
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    table = parse(record, record.get('version', ''))
    return table if base(table.verb) == base(word) else None


def pattern(word, group):
    """Choose a known model and the fixed prefix to replace throughout its paradigm."""
    for suffix in ('prendre', 'venir', 'traire', 'foutre', 'faire'):
        if word.endswith(suffix) and word != suffix:
            return suffix, '', word[:-len(suffix)]
    if word.endswith('ir') and group.casefold().startswith(('2', 'deux')):
        return 'finir', 'fin', word[:-2]
    if not word.endswith('er') or word == 'aller' or group.casefold().startswith(('3', 'trois')):
        return None
    if word.endswith('cer'):
        return 'placer', 'pla', word[:-3]
    if word.endswith('éger'):
        return 'protéger', 'prot', word[:-4]
    if word.endswith('ger'):
        return 'manger', 'man', word[:-3]
    if re.search(r'é(?:qu|gu|[^aeioué]{1,2})er$', word):
        return 'céder', 'céd', word[:-2]
    if re.search(r'(?<!e)e[^aeiouyh]er$', word):
        return 'mener', 'men', word[:-2]
    if word.endswith('yer'):
        return 'payer', 'pay', word[:-2]
    return 'parler', 'parl', word[:-2]


def elides(word, mute_h=False):
    return word.startswith(tuple('aàâæeéèêëiîïoôœuùûü')) or (mute_h and word.startswith('h'))


def by_model(word, model, old, new):
    """Adapt the final word only. Auxiliary, person and tense slots stay intact."""
    def adapt(value):
        before, _, last = value.rpartition(' ')
        if last.startswith('d’'):
            last = last[2:]
            before += ' de'
        if before.endswith(' de') and elides(word):
            before = before[:-2] + 'd’'
        elif before:
            before += ' '
        if old == 'pay' and last.startswith('pai'):
            return before + new[:-1] + 'i' + last[3:]
        if old in ('céd', 'men') and last[1:2] == 'è':
            new_stem = 'è'.join(new.rsplit('é' if old == 'céd' else 'e', 1))
            return before + new_stem + last[len(old):]
        if not last.startswith(old):
            raise ValueError('Incompatible model')
        return before + new + last[len(old):]

    forms = {m: {t: {p: adapt(v) for p, v in row.items()} for t, row in tenses.items()}
             for m, tenses in model.forms.items()}
    return Table(word, model.group, model.auxiliary, forms, model=model.verb, version=model.version)


def resolve(word, group, lookup):
    """Use a catalog entry first, then a labeled pattern for an uncovered infinitive."""
    lemma = base(word)
    table = lookup(lemma)
    if table is None and normalize(word) != lemma:
        table = lookup(normalize(word))
    # The source supplies only impersonal or incomplete paradigms for these ordinary uses.
    if table is not None and lemma not in ('parfaire', 'douer', 'flotter', 'dégeler', 'discontinuer', 'becter'):
        return table
    if lemma == 'quérir':
        return Table(lemma, 3, '', {'Infinitif': {'Présent': {'': lemma}}}, model='—')
    model = pattern(lemma, group)
    if model:
        source, old, new = model
        if source != lemma and (example := lookup(source)):
            return by_model(lemma, example, old, new)
    return table


# For a change of auxiliary, map each compound tense to the matching simple
# tense of avoir/être. Use only the persons attested in the original table.
COMPOUNDS = {
    'Passé composé': 'Présent', 'Plus-que-parfait': 'Imparfait',
    'Passé antérieur': 'Passé simple', 'Futur antérieur': 'Futur simple',
    'Passé': 'Présent', 'Passé première forme': 'Présent',
    'Passé deuxième forme': 'Imparfait',
}
DUAL = {'passer', 'sortir', 'rentrer', 'monter', 'retourner', 'descendre', 'remonter',
        'redescendre', 'ressortir', 'demeurer', 'ressusciter', 'entrer', 'accourir',
        'apparaître', 'réapparaître', 'disparaître', 'repasser', 'tomber'}
# Indirect reflexives do not trigger agreement with the subject.
INDIRECT = {'parler', 'écrire', 'téléphoner', 'sourire', 'plaire', 'déplaire', 'complaire',
            'ressembler', 'succéder', 'nuire', 'survivre', 'mentir', 'convenir', 'rire',
            'suffire', 'répondre', 'acheter', 'demander', 'permettre', 'dire', 'promettre'}


def auxiliaries(table, word):
    if base(word) != normalize(word) or base(table.verb) != table.verb:
        return ['être']
    if table.verb in DUAL:
        return ['être', 'avoir']
    if table.verb == 'pourrir':
        return ['avoir']
    return [table.auxiliary]


def subject(person, value, mood, mute_h):
    if not person or mood in ('Impératif', 'Participe'):
        return value
    # Some impersonal and reciprocal forms already include their subject.
    if value.startswith(('ça ', 'on ')):
        text = value
    elif person == 'je' and elides(value, mute_h):
        text = 'j’' + value
    else:
        text = person + ' ' + value
    if mood == 'Subjonctif':
        text = ('qu’' if text.startswith(('il', 'on ')) else 'que ') + text
    return text


def reflexive(value, person, extra, mute_h):
    pronoun = {'je': 'me', 'tu': 'te', 'nous': 'nous', 'vous': 'vous'}.get(person, 'se')
    if extra:
        value = extra + ' ' + value
    if pronoun in ('me', 'te', 'se') and (extra or elides(value, mute_h)):
        return pronoun[0] + '’' + value
    return pronoun + ' ' + value


def conjugate(table, word, auxiliary=None):
    """Return labeled display rows, leaving the cached source verb untouched."""
    word = normalize(word)
    pronominal = word != base(word) and table.verb == base(word)
    extra = 'en' if word.startswith('s’en ') else 'y' if word.startswith('s’y ') else ''
    participles = table.get('Participe', 'Passé')
    impersonal = table.impersonal or word == 's’agir'

    def value_for(mood, tense, person, value):
        if mood == 'Participe' and tense == 'Passé' and person != 'composé':
            return value
        if pronominal and mood == 'Impératif':
            if tense == 'Passé':
                return ''
            suffix = {'tu': 'toi', 'nous': 'nous', 'vous': 'vous'}[person]
            if extra:
                suffix = ('t’' if person == 'tu' else suffix + '-') + extra
            return value + '-' + suffix
        if pronominal and mood == 'Tournure de phrase':
            infinitive = reflexive(table.verb, person, extra, table.mute_h)
            return value.split()[0] + (' de ' if tense == 'Passé récent' else ' ') + infinitive
        if auxiliary and tense in COMPOUNDS:
            aux_mood = 'Subjonctif' if tense == 'Passé deuxième forme' else mood
            aux = auxiliary.get(aux_mood, COMPOUNDS[tense]).get(person if person != 'composé' else '')
            agree = auxiliary.verb == 'être' and person in ('nous', 'vous', 'ils')
            if pronominal and (table.verb in INDIRECT or word == 's’en faire'):
                agree = False
            pp = participles.get('masculin pluriel') if agree else None
            pp = pp or participles.get('masculin singulier')
            if not aux or not pp:
                return ''
            value = aux + ' ' + pp
        if pronominal:
            prefix = 'en ' if mood == 'Gérondif' else ''
            value = prefix + reflexive(value.removeprefix(prefix), person, extra, table.mute_h)
        return value

    forms = {}
    for mood, tenses in table.forms.items():
        for tense, row in tenses.items():
            for person, value in row.items():
                if impersonal and person in PERSONS and person != 'il':
                    continue
                text = value_for(mood, tense, person, value)
                if text:
                    forms.setdefault(mood, {}).setdefault(tense, {})[person] = subject(
                        person, text, mood, table.mute_h)
    return forms


def read_letter(data, letter):
    payload = json.loads(data)
    if (payload['lettre'] != letter or payload['licence'] != 'CC0-1.0'
            or len(payload['verbes']) != payload['nombre_verbes'] or not payload['verbes']):
        raise ValueError(f'Invalid catalog for {letter}')
    return [parse(record, payload['version']) for record in payload['verbes']]


def catalog(folder):
    folder.mkdir(parents=True, exist_ok=True)
    tables = {}
    for letter in string.ascii_lowercase:
        path = folder / f'{letter}.json'
        if path.is_file():
            entries = read_letter(path.read_bytes(), letter)
        else:
            data = download(f'data/conjugaisons-{letter}.json', 20 * 1024 * 1024)
            entries = read_letter(data, letter)
            path.write_bytes(data)
        print(f'{letter} · {len(entries)}', flush=True)
        for table in entries:
            key = base(table.verb)
            if key in tables:
                raise ValueError(f'Duplicate infinitive {key}')
            tables[key] = table
    return tables


def preload(db, tables):
    verbs = db.execute("""SELECT l.lemme,coalesce(d.groupe,'') FROM lexemes l
        LEFT JOIN details_lexemes d ON d.lexeme_id=l.id LEFT JOIN frequencies f ON f.word=l.lemme
        WHERE l.categorie='verbe' ORDER BY f.rank IS NULL, f.rank, l.id""")
    ranked = {}
    for word, group in verbs:
        ranked.setdefault(base(word), group)
    missing = []
    for word, group in ranked.items():
        table = resolve(word, group, lambda v: tables.get(base(v)))
        if table is not None:
            tables[word] = table
        else:
            missing.append(word)
    store(db, tables.values())
    top = list(ranked)[:1000]
    modeled = sum(t.model not in ('', '—') for t in tables.values())
    print(f'{len(tables)} tables · {modeled} by model')
    print(f'Dictionary: {len(ranked)-len(missing)}/{len(ranked)} · '
          f'Top: {sum(w in tables for w in top)}/{len(top)}')
    if missing:
        print('Unavailable:', ', '.join(missing))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True, help='Existing dictionary library to update')
    parser.add_argument('--source-dir', type=Path, required=True, help='Resume or download the 26 CC0 files here')
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db.resolve().as_uri() + '?mode=rw', uri=True)) as library:
        preload(library, catalog(args.source_dir))
