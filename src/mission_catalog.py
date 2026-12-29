"""Local teaching relationships and teacher-only discovery. No Atlas checkout required."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from unicodedata import normalize

from missions_source import ATLAS
from mission_pilot import EARLIER_MOOD_KEY, MOOD_KEY, MOOD_GUIDE, ORIGIN as TRAVEL
from mission_topics import REVIEW_KINDS


@dataclass(frozen=True)
class Resource:
    id: str
    kind: str
    origin: str
    key: str
    fr: str
    en: str
    digest: str
    state: str
    cleared: bool
    conflict: bool
    source_state: str

    @classmethod
    def from_row(cls, row):
        # Use the corrected stock answer in new drafts on older copies.
        # Do not rewrite stored resources, prior editions or teacher edits.
        if tuple(row[1:6]) == ('key',TRAVEL,'mood',EARLIER_MOOD_KEY,MOOD_GUIDE):
            return cls(*row[:4], MOOD_KEY, *row[5:])
        return cls(*row)

    def label(self, language):
        return self.en if language == 'en' and self.en else self.fr

    @property
    def eligible(self):
        return self.state == 'approved' and self.cleared and not self.conflict


@dataclass(frozen=True)
class Match:
    resource: Resource
    label: str
    reasons: tuple
    score: int
    pinned: bool


@dataclass(frozen=True)
class Results:
    rows: tuple
    matched: int
    total: int
    missing_pins: tuple


def fold(text):
    return normalize('NFC', text.strip().casefold()).replace('’', "'")


def rows(db, where='', params=()):
    return db.execute("""SELECT r.id,r.kind,r.origin,r.source_key,r.label_fr,coalesce(r.label_en,''),
        r.digest,r.state,r.release_ok,c.id IS NOT NULL,coalesce(u.review_status,e.review_status,'')
        FROM lm_resource r LEFT JOIN lm_conflict c ON r.id=c.id
        LEFT JOIN lm_atlas_use u ON r.kind='use' AND r.source_key=u.id
        LEFT JOIN lm_atlas_example e ON r.kind='example' AND r.origin=? AND r.source_key=e.id
        WHERE r.retired=0 AND r.state<>'rejected' """ + where, (ATLAS,*params))


def resolve(db, rid):
    row = rows(db, 'AND r.id=?', (rid,)).fetchone()
    if not row:
        raise ValueError(f'Resource unavailable · {rid}')
    r = Resource.from_row(row)
    if r.origin == ATLAS and not r.source_state:
        raise ValueError(f'Missing Atlas source · {r.key}')
    return r


def content(db, r):
    """Return only the reviewed text fields. Never copy a source record into a packet."""
    if r.kind not in {'mission','use','example','starter','pattern','function','semantic_goal',
                      'conversation_context','goal','situation','theme','vocabulary','activity',
                      'partner','key','follow_up',*REVIEW_KINDS}:
        raise ValueError(f'Unsupported teaching resource · {r.kind}')
    if r.conflict or db.execute('SELECT 1 FROM lm_override WHERE resource_id=?', (r.id,)).fetchone():
        raise ValueError(f'Resolve local edits first · {r.key}')
    if r.kind == 'mission':
        goal = db.execute('SELECT goal_fr,goal_en FROM lm_mission WHERE resource_id=?', (r.id,)).fetchone()
        if not goal:
            raise ValueError(f'Missing mission · {r.key}')
        return r.fr + ' · ' + goal[0], ' · '.join(filter(None, (r.en, goal[1])))
    if r.kind in ('function','starter','semantic_goal','pattern'):
        if not db.execute('SELECT 1 FROM lm_frame WHERE resource_id=?', (r.id,)).fetchone():
            raise ValueError(f'Missing frame · {r.key}')
    if r.kind == 'example' and r.origin != ATLAS:
        if not db.execute('SELECT 1 FROM lm_ending WHERE example_id=?', (r.id,)).fetchone():
            raise ValueError(f'Missing example · {r.key}')
    return r.fr, r.en


def example_context(db,r,english):
    """Identify the connector or sentence pattern behind a model, using the imported copy."""
    if r.origin==ATLAS:
        row = db.execute('''SELECT e.use_id,u.connector_fr,u.context_fr FROM lm_atlas_example e
            LEFT JOIN lm_atlas_usage u ON u.id=e.use_id WHERE e.id=?''',(r.key,)).fetchone()
    else:
        row = db.execute('''SELECT f.stem_fr,e.context_fr,e.context_en FROM lm_ending e
            JOIN lm_frame f ON f.resource_id=e.frame_id WHERE e.example_id=?''',(r.id,)).fetchone()
        if row:
            row = row[0],(row[2] if english and row[2] else row[1])
    return ' · '.join(filter(None,row or ()))


def source_details(db, r, *, show_review=True):
    """Local original, including material which must stay off participant pages."""
    lines = [r.origin + '  /  ' + r.key, r.fr, r.en, r.source_state if show_review else '']
    if r.kind=='example':
        lines.append(example_context(db,r,False))
    if r.kind == 'mission':
        lines.extend(db.execute('SELECT goal_fr,goal_en,finish FROM lm_mission WHERE resource_id=?',
                                (r.id,)).fetchone() or ())
        lines.extend(' · '.join(row) for row in db.execute(
            'SELECT branch,speaker,prompt_fr FROM lm_turn WHERE mission_id=? ORDER BY position,branch',
            (r.id,)))
    if r.kind == 'use':
        lines.extend(' · '.join(filter(None, row)) for row in db.execute("""
            SELECT family_fr,context_fr,nuance_fr,construction_id,priority,cecr
            FROM lm_atlas_usage WHERE id=?""", (r.key,)))
        lines.extend(' · '.join(filter(None, row)) for row in db.execute("""
            SELECT s.slot_id,s.role_fr,s.complement_type,coalesce(x.force,'?'),x.mood
            FROM lm_atlas_use u JOIN lm_atlas_slot s ON u.construction_id=s.construction_id
            LEFT JOIN lm_atlas_restriction x ON x.use_id=u.id AND x.slot_id=s.slot_id
            WHERE u.id=? ORDER BY s.position""", (r.key,)))
        lines.extend(' · '.join(row if show_review else (row[0],row[2])) for row in db.execute(
            'SELECT id,review_status,sentence_fr FROM lm_atlas_example WHERE use_id=?', (r.key,)))
    lines.extend(' · '.join(filter(None, row)) for row in db.execute("""
        SELECT stem_fr,slot_kind,text_fr FROM lm_frame LEFT JOIN lm_ending ON frame_id=resource_id
        WHERE resource_id=? ORDER BY position""", (r.id,)))
    return '\n\n'.join(filter(None, lines))


def review(db, original, approved, cleared):
    """The two decisions apply only to this exact version, never to related examples."""
    review_items(db,[(original,approved,cleared)])


def review_items(db, decisions):
    with db:
        db.execute('BEGIN IMMEDIATE')
        for original, approved, cleared in decisions:
            if resolve(db, original.id) != original:
                raise ValueError('Source changed. Reopen the preview.')
            if approved or cleared:
                content(db, original)
            db.execute('UPDATE lm_resource SET state=?,release_ok=? WHERE id=?',
                       ('approved' if approved else 'pending', int(cleared), original.id))


class Catalog:
    def __init__(self, db):
        self.db = db
        self.version = None
        self.search = lru_cache(maxsize=64)(self._find)

    def refresh(self):
        version, = self.db.execute('SELECT version FROM lm_catalog_revision').fetchone()
        if self.version == version:
            return
        self.items = {row[0]: Resource.from_row(row) for row in rows(self.db)}
        self.edges = defaultdict(list)
        for a, b, weight, fr, en in self.db.execute("""
                SELECT from_id,to_id,weight,reason,reason_en FROM lm_edge
                WHERE state='approved' ORDER BY from_id,to_id,relation"""):
            if a in self.items and b in self.items:
                self.edges[a].append((b,weight,fr,en))
                self.edges[b].append((a,weight,fr,en))
        # Find links can also follow explicit source references. These do not
        # change the curated Link filters or confer approval on either end.
        self.references = defaultdict(list)
        for sql,fr,en in (
            ('SELECT context_id,resource_id FROM lm_mission','Contexte de la mission','Mission context'),
            ('SELECT DISTINCT mission_id,pattern_id FROM lm_pattern_row','Modèle de la mission','Mission pattern'),
            ('SELECT frame_id,example_id FROM lm_ending WHERE example_id IS NOT NULL',
             'Exemple du modèle','Pattern example'),
            ('''SELECT u.id,x.id FROM lm_atlas_example e JOIN lm_resource u ON u.kind='use' AND u.source_key=e.use_id
                JOIN lm_resource x ON x.kind='example' AND x.source_key=e.id AND x.origin=u.origin''',
             'Exemple du connecteur','Connector example')):
            for a,b in self.db.execute(sql):
                if a in self.items and b in self.items and not any(row[0]==b for row in self.edges[a]):
                    self.references[a].append((b,3,fr,en))
                    self.references[b].append((a,3,fr,en))
        self.version = version
        self.search.cache_clear()

    def find_resources(self, filters, pins=()):
        self.refresh()
        return self.search(tuple(filters.get('roots', ())), filters.get('kind'), fold(filters.get('query','')),
                           filters.get('language','fr'), filters.get('preview',False), filters.get('all',False),
                           frozenset(filters.get('gaps', ())), frozenset(filters.get('carry', ())), tuple(pins),
                           bool(filters.get('anchor')))

    def paths(self, root, language, allowed, references=False):
        found = defaultdict(list)

        def visit(visited, score, reasons):
            if len(visited) == 4:
                return
            for other, weight, fr, en in self.edges[visited[-1]]:
                if other in visited or other not in allowed:
                    continue
                total = score + weight - (3 if reasons else 0)
                path = (*reasons, en if language == 'en' and en else fr)
                found[other].append((total, ' → '.join(path)))
                visit((*visited,other), total, path)

        if root in allowed:
            visit((root,), 0, ())
            if references:
                # A shared context does not make all its missions interchangeable.
                # Follow a pattern through to its examples, but do not expand siblings.
                for other,weight,fr,en in self.references[root]:
                    if other not in allowed:
                        continue
                    reason = en if language=='en' else fr
                    found[other].append((weight,reason))
                    if self.items[other].kind!='pattern':
                        continue
                    target = {'mission':'example','example':'mission'}.get(self.items[root].kind)
                    for dest,_,fr,en in self.references[other]:
                        if dest in allowed and self.items[dest].kind==target:
                            found[dest].append((weight-1,reason+' → '+(en if language=='en' else fr)))
        return found

    def _find(self, roots, kind, query, language, preview, show_all, gaps, carry, pins, references):
        allowed = {rid for rid,r in self.items.items() if preview or (r.state=='approved' and not r.conflict)}
        # A situation or intention used as a filter is not itself a release selection.
        anchors = set(roots) & self.items.keys()
        paths = [self.paths(root,language,allowed | anchors,references) for root in roots]
        matches = []
        for rid in allowed:
            r = self.items[rid]
            if kind and kind != r.kind or query not in fold(' '.join((r.fr,r.en,r.key))):
                continue
            if not all(rid in path for path in paths):
                continue
            options = sorted((p for path in paths for p in path[rid]), reverse=True)
            score = options[0][0] if options else 0
            reasons = list(dict.fromkeys(reason for _,reason in options))
            if rid in gaps:
                score += 2
                reasons.append('+2 · ' + ('Coverage gap' if language=='en' else 'Objectif à pratiquer'))
            if rid in carry:
                score += 1
                reasons.append('+1 · ' + ('Follow-up' if language=='en' else 'À reprendre'))
            matches.append(Match(r, r.label(language), tuple(reasons), score, rid in pins))
        matches.sort(key=lambda x: (not x.pinned, -x.score, fold(x.resource.fr), x.resource.id))
        # An extra path through a pending item can even change a reviewed
        # item's rank. Keep the actual reviewed shortlist when expanding.
        reviewed = set()
        if preview and not show_all:
            baseline = self.search(roots, kind, query, language, False, False, gaps, carry, pins, references)
            reviewed = {match.resource.id for match in baseline.rows}
        counts = Counter()
        visible = []
        for match in matches:
            resource = match.resource
            group = (resource.kind, resource.state == 'approved' and not resource.conflict)
            counts[group] += 1
            if show_all or match.pinned or resource.id in reviewed or counts[group] <= 5:
                visible.append(match)
        return Results(tuple(visible), len(matches), len(self.items), tuple(i for i in pins if i not in allowed))
