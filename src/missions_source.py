"""Read the normalized Atlas catalog and stage its local teaching resources."""
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import sqlite3
import uuid

ATLAS = 'output/atlas.sqlite3'
MIRRORS = ('family', 'construction', 'slot', 'slot_order', 'context', 'sense', 'use',
           'translation', 'restriction', 'example', 'example_segment', 'annotation',
           'channel', 'tag')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def resource_id(kind, origin, key):
    """Keep identity stable across directories, source changes and reimports."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f'atlas/{origin}/{kind}/{key}'))


def resource(db, kind, origin, key, fr, en, content):
    ident = resource_id(kind, origin, key)
    db.execute('''INSERT INTO lm_resource(id,kind,origin,source_key,label_fr,label_en,digest)
                  VALUES (?,?,?,?,?,?,?)''',
               (ident, kind, origin, key, fr, en, digest([fr, en, content])))
    return ident


def columns(db, table):
    return {name: (datatype.upper(), pk)
            for _, name, datatype, _, _, pk in db.execute(f'PRAGMA table_info("{table}")')}


def primary_key(fields):
    return [name for name, (_, rank) in sorted(fields.items(), key=lambda item: item[1][1])
            if rank]


def mirror(source, db, name):
    """Only trusted local column names and SQL are used on the destination."""
    table = 'atlas_' + name
    expected = columns(db, 'lm_' + table)
    actual = columns(source, table)
    invalid = [col for col in expected if expected[col] != actual.get(col)]
    if invalid or primary_key(actual) != primary_key(expected):
        raise ValueError(f'{ATLAS}: {table} column or primary key mismatch: {invalid}')
    keys = primary_key(expected)
    rows = source.execute(f"SELECT {','.join(expected)} FROM {table} ORDER BY {','.join(keys)}")
    insert = f"INSERT INTO lm_{table} VALUES ({','.join('?' for _ in expected)})"
    data = []
    for row in rows:
        key = tuple(row[k] for k in keys)
        try:
            if any(v is None or v == '' for v in key):
                raise ValueError('empty key')
            if 'source_json' in expected:
                json.loads(row['source_json'])
            if 'review_status' in expected and row['review_status'] not in (
                    'approved', 'needs_review', 'rejected'):
                raise ValueError(f"unknown review_status {row['review_status']!r}")
            db.execute(insert, tuple(row))
        except (ValueError, TypeError, sqlite3.IntegrityError) as exc:
            raise ValueError(f'{ATLAS}: {table} {key}: {exc}') from exc
        data.append(dict(row))
    return data


def validate_graph(db):
    # These references cross multiple Atlas tables, beyond the declared foreign keys.
    checks = {
        'use context or family': '''
            SELECT u.id FROM lm_atlas_use u JOIN lm_atlas_sense s ON s.id=u.sense_id
            JOIN lm_atlas_context c ON c.id=u.context_id
            WHERE s.family_id<>c.family_id OR u.construction_id<>c.construction_id''',
        'restriction slot or complement': '''
            SELECT r.use_id,r.slot_id FROM lm_atlas_restriction r
            JOIN lm_atlas_use u ON u.id=r.use_id LEFT JOIN lm_atlas_slot s
            ON s.construction_id=u.construction_id AND s.slot_id=r.slot_id
            WHERE s.slot_id IS NULL OR s.complement_type IS NOT r.complement''',
        'example segment slot': '''
            SELECT r.example_id,r.slot_id FROM lm_atlas_example_segment r
            JOIN lm_atlas_example e ON e.id=r.example_id JOIN lm_atlas_use u ON u.id=e.use_id
            LEFT JOIN lm_atlas_slot s ON s.construction_id=u.construction_id AND s.slot_id=r.slot_id
            WHERE s.slot_id IS NULL''',
        'order variant': '''
            SELECT construction_id,variant FROM lm_atlas_slot_order o GROUP BY construction_id,variant
            HAVING min(position)<>1 OR max(position)<>count(*) OR count(DISTINCT slot_id)<>count(*)
            OR count(*)<>(SELECT count(*) FROM lm_atlas_slot s WHERE s.construction_id=o.construction_id)''',
        'multiple preferred examples': '''
            SELECT use_id FROM lm_atlas_example WHERE is_preferred=1 GROUP BY use_id HAVING count(*)>1''',
    }
    for problem, sql in checks.items():
        bad = db.execute(sql).fetchone()
        if bad:
            raise ValueError(f'{ATLAS}: invalid {problem}: {tuple(bad)}')


def catalog(db, tables):
    # A changed slot, order or restriction changes what the teacher reviewed.
    parents = {name: {r['id']: r for r in tables[name]}
               for name in ('family', 'construction', 'context', 'sense')}
    children = {}
    for name, field in [('slot', 'construction_id'), ('slot_order', 'construction_id'),
                        ('example_segment', 'example_id'),
                        *[(n, 'use_id') for n in ('translation', 'restriction', 'annotation',
                                                  'channel', 'tag')]]:
        children[name] = defaultdict(list)
        for row in tables[name]:
            children[name][row[field]].append(row)
    for row in tables['use']:
        key, construction = row['id'], row['construction_id']
        sense = parents['sense'][row['sense_id']]
        content = [row, sense, parents['family'][sense['family_id']],
                   parents['context'][row['context_id']], parents['construction'][construction],
                   children['slot'][construction], children['slot_order'][construction]]
        content.extend(children[t][key] for t in ('translation', 'restriction', 'annotation',
                                                  'channel', 'tag'))
        resource(db, 'use', ATLAS, key, sense['connector_fr'], row['gloss_en'], content)
    for row in tables['example']:
        resource(db, 'example', ATLAS, row['id'], row['sentence_fr'], row['sentence_en'],
                 [row, children['example_segment'][row['id']]])


def read_atlas(root, db, report):
    path = root / ATLAS
    if not path.is_file():
        raise ValueError(f'{ATLAS}: missing mandatory input')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute('BEGIN')
        tables = {name: mirror(source, db, name) for name in MIRRORS}
        validate_graph(db)
        if source.execute("SELECT 1 FROM sqlite_master WHERE type='view' AND name='atlas_usage'").fetchone():
            fields = ','.join(columns(db, 'lm_atlas_usage'))
            original = [tuple(r) for r in source.execute(f'SELECT {fields} FROM atlas_usage ORDER BY id')]
            if original != db.execute('SELECT * FROM lm_atlas_usage ORDER BY id').fetchall():
                raise ValueError(f'{ATLAS}: atlas_usage differs from normalized records')
            report['usage_verified'] = len(original)
    report['inputs'][ATLAS] = digest(tables)
    report['atlas'] = {name: len(rows) for name, rows in tables.items()}
    report['review'] = {name: dict(Counter(r['review_status'] for r in tables[name]))
                        for name in ('sense', 'use', 'example')}
    report['restrictions'] = dict(Counter(r['force'] for r in tables['restriction']))
    catalog(db, tables)
