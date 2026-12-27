"""Atlas handout and conversation formats. Resolve links only after staging the graph."""
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import re

from missions_source import resource

CONTEXTS = 'data/handouts/mission-contexts.psv'
MISSIONS = 'data/handouts/missions.psv'
GOALS = 'data/handouts/mission-goals-en.psv'
REFERENCE = 'data/handouts/reference-missions.psv'
VARIATIONS = 'data/handouts/mission-variations.psv'
FUNCTIONS = 'data/handouts/starter-functions.psv'
LABELS = 'data/handouts/mission-starter-labels-en.psv'
PATTERNS = 'data/conversation/patterns.psv'
STARTERS = 'data/conversation/starter-sets.psv'
REQUIRED = (CONTEXTS, MISSIONS, GOALS, REFERENCE, VARIATIONS, FUNCTIONS, PATTERNS, STARTERS)
ACTIVITIES = ('data/handouts/five-meeting.json', 'data/handouts/five-turns.json',
              'data/handouts/conversation-exercises.json')
# Atlas src/atlas/starter_sets.py LINKS. Codes are editorial keys, not literal connectors.
CONNECTORS = dict(si='0088', car='0013', mais='0044', donc='0029', pour='0074', avant='0143',
                  quand='0138', meme='0062', puis='0134', et='0001', depuis='0151')


@dataclass
class Line:
    where: str
    fields: list[str]


def records(files, name, width=None):
    for number, line in enumerate(files.get(name, '').splitlines(), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        row = Line(f'{name}:{number}', line.split('|'))
        if not row.fields[0].strip() or (width and len(row.fields) != width):
            raise ValueError(f'{row.where}: invalid key or field count (expected {width})')
        yield row


def indexed(rows):
    result = {}
    for row in rows:
        key = row.fields[0]
        if key in result:
            raise ValueError(f'{row.where}: duplicate {key} (also {result[key].where})')
        result[key] = row
    return result


def sections(files, name, header_size, row_size):
    headers = {}
    for row in records(files, name):
        if row.fields[0].startswith('@'):
            row.fields[0] = row.fields[0][1:]
            key = row.fields[0]
            if not key or key in headers or len(row.fields) != header_size:
                raise ValueError(f'{row.where}: invalid or duplicate section {key!r}')
            children = []
            headers[key] = (row, children)
        elif not headers or len(row.fields) != row_size:
            raise ValueError(f'{row.where}: expected a section and {row_size} fields')
        else:
            children.append(row)
    for header, children in headers.values():
        if not children:
            raise ValueError(f'{header.where}: empty section')
        yield header, indexed(children)


def missions(db, files):
    source = indexed(records(files, MISSIONS, 3))
    for key, row in source.items():
        if not re.fullmatch(r'[1-9]\d*\.[1-4]', key):
            raise ValueError(f'{row.where}: invalid mission ID {key!r}')
    related = []
    for name, width in ((GOALS, 2), (REFERENCE, 4), (VARIATIONS, 3)):
        rows = indexed(records(files, name, width))
        for key in rows.keys() - source.keys():
            raise ValueError(f'{rows[key].where}: unknown mission {key}')
        for key in source.keys() - rows.keys():
            raise ValueError(f'{source[key].where}: missing {name} for {key}')
        related.append(rows)
    goals, dialogue, variations = related
    pages = {}
    assigned = {}
    for row in records(files, CONTEXTS):
        group = row.fields[0]
        if len(row.fields) < 4 or not re.fullmatch(r'[1-9]\d*(,[1-9]\d*)*', group):
            raise ValueError(f'{row.where}: invalid mission group {group!r}')
        _, fr, en, *labels = row.fields
        for page in group.split(','):
            if page in pages:
                raise ValueError(f'{row.where}: ambiguous page {page} (also {pages[page]})')
            pages[page] = row.where
        keys = [key for key in source if key.split('.')[0] in group.split(',')]
        if len(labels) != len(keys):
            raise ValueError(f'{row.where}: {len(labels)} labels for {len(keys)} missions')
        context = resource(db, 'conversation_context', CONTEXTS, group, fr, en, group)
        for key, label in zip(keys, labels):
            assigned[key] = (context, label)
    ids = {}
    for key, row in source.items():
        if key not in assigned:
            raise ValueError(f'{row.where}: no context for mission {key}')
        context, en = assigned[key]
        _, fr, goal = row.fields
        goal_en = goals[key].fields[1]
        _, opening, reply, close = dialogue[key].fields
        _, alternate, followup = variations[key].fields
        ident = resource(db, 'mission', MISSIONS, key, fr, en,
                         [context, goal, goal_en, opening, reply, close, alternate, followup])
        ids[key] = ident
        # Atlas supplies goals. A separate completion criterion is for the teacher.
        db.execute('INSERT INTO lm_mission VALUES (?,?,?,?,NULL)', (ident, context, goal, goal_en))
        turns = [('shared', 1, 'A', opening, [['reference', 2], ['variation', 2]]),
                 ('reference', 2, 'B', reply, [['reference', 3]]),
                 ('reference', 3, 'A', close, []),
                 ('variation', 2, 'B', alternate, [['variation', 3]]),
                 ('variation', 3, 'A', followup, [])]
        for branch, pos, speaker, prompt, destinations in turns:
            if not prompt.strip():
                origin = variations if branch == 'variation' else dialogue
                raise ValueError(f'{origin[key].where}: empty turn for {key}')
            db.execute('INSERT INTO lm_turn VALUES (?,?,?,?,?,NULL,?)',
                       (ident, branch, pos, speaker, prompt, json.dumps(destinations)))
    return ids


def frame(db, ident, stem, form=None, parent=None, english=None, icon=None):
    db.execute('''INSERT INTO lm_frame(resource_id,starter_id,stem_fr,slot_kind,form_en,icon)
                  VALUES (?,?,?,?,?,?)''', (ident, parent, stem, form, english, icon))


def ending(db, ident, pos, fr, en=None, *, example=None, context=None, context_en=None,
           form=None, code=None, use=None, tail=None, translation=None):
    markers = {char: [i for i, c in enumerate(fr) if c == char] for char in '^~' if char in fr}
    db.execute('''INSERT INTO lm_ending(frame_id,position,example_id,text_fr,text_en,form,
                  marker_json,context_fr,context_en,connector_code,use_id,tail_fr,tail_en)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
               (ident, pos, example, fr, en, form, json.dumps(markers), context, context_en,
                code, use, tail, translation))


def starters(db, files, report):
    uses = {r[0] for r in db.execute('SELECT id FROM lm_atlas_use')}
    for row in indexed(records(files, FUNCTIONS, 5)).values():
        key, stem, function, chunks, example = row.fields
        ident = resource(db, 'function', FUNCTIONS, key, function, None, row.fields)
        frame(db, ident, stem)
        ending(db, ident, 1, chunks, form='chunks')
        ending(db, ident, 2, example, form='example')
    for header, goals in sections(files, STARTERS, 2, 20):
        key, stem = header.fields
        starter = resource(db, 'starter', STARTERS, key, stem, None, key)
        frame(db, starter, stem)
        for row in goals.values():
            slug, fr, en, icon, form, english, *fields = row.fields
            ident = resource(db, 'semantic_goal', STARTERS, f'{key}/{slug}', fr, en, [stem, row.fields])
            frame(db, ident, stem, form, starter, english, icon)
            for pos, offset in enumerate((0, 5, 10, 12), 1):
                text, gloss = fields[offset:offset+2]
                code = use = tail = translation = None
                if pos <= 2:
                    code, tail, translation = fields[offset+2:offset+5]
                    if code in CONNECTORS:
                        use = 'use-' + CONNECTORS[code]
                        if use not in uses:
                            raise ValueError(f'{row.where}: {code} references missing {use}')
                    else:
                        report['unresolved'].append(f'{row.where}: unknown connector code {code!r}')
                ending(db, ident, pos, text, gloss, form=form, code=code,
                       use=use, tail=tail, translation=translation)


def patterns(db, files, ids, report):
    labels = {k: r.fields[1] for k, r in indexed(records(files, LABELS, 2)).items()}
    links = defaultdict(list)
    missing_labels = set()
    for header, examples in sections(files, PATTERNS, 5, 4):
        key, stem, form, goal, refs = header.fields
        ident = resource(db, 'pattern', PATTERNS, key, goal, labels.get(goal), header.fields)
        frame(db, ident, stem, form)
        for ref in refs.split():
            mission, _, number = ref.rpartition('.')
            if mission not in ids or not re.fullmatch(r'[1-9]|1[0-2]', number):
                raise ValueError(f'{header.where}: invalid mission row {ref!r}')
            links[ref].append((ids[mission], int(number), ident, header.where))
        for pos, row in enumerate(examples.values(), 1):
            local, context, fr, en = row.fields
            if context not in labels:
                missing_labels.add(context)
            example = resource(db, 'example', PATTERNS, f'ex-{key}-{local}', fr, en,
                               [stem, form, context, labels.get(context)])
            ending(db, ident, pos, fr, en, example=example, context=context,
                   context_en=labels.get(context), form=form)
    report['ambiguous_rows'] = []
    for ref, matches in links.items():
        if len(matches) > 1:
            report['ambiguous_rows'].append(ref)
            report['unresolved'].extend(f'{m[3]}: ambiguous mission row {ref}' for m in matches)
        else:
            db.execute('INSERT INTO lm_pattern_row VALUES (?,?,?)', matches[0][:3])
    report['untranslated_context_labels'] = sorted(missing_labels)


def read_text(root, db, report):
    files = {}
    report['activities'] = {}
    for name in (*REQUIRED, LABELS, *ACTIVITIES):
        path = root / name
        if not path.is_file():
            if name in REQUIRED:
                raise ValueError(f'{name}: missing mandatory input')
            report['optional_missing'].append(name)
            continue
        raw = path.read_bytes()
        report['inputs'][name] = hashlib.sha256(raw).hexdigest()
        text = raw.decode('utf-8-sig')
        if name in ACTIVITIES:
            try:
                data = json.loads(text)
            except ValueError as exc:
                raise ValueError(f'{name}: {exc}') from exc
            if not isinstance(data, dict):
                raise ValueError(f'{name}: expected a JSON object')
            report['activities'][name] = {k: len(v) for k, v in data.items() if isinstance(v, list)}
        else:
            if name in REQUIRED and not any(records({name: text}, name)):
                raise ValueError(f'{name}: no records')
            files[name] = text
    ids = missions(db, files)
    starters(db, files, report)
    patterns(db, files, ids, report)
