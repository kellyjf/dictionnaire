"""Read the Atlas mirror once, then check paired clauses without I/O."""
from dataclasses import dataclass, replace

from mission_catalog import fold
from missions_source import ATLAS
from mission_objectives import BY_WORDS, OBJECTIVES, phrases, simple


# These are specific senses, not spelling matches across the connector catalog.
PILOT = {
    'use-0088': ('sen-0084', 'con-004', 'si', 'indicative'),
    'use-0090': ('sen-0086', 'con-004', 'à condition que', 'subjunctive'),
    'use-0089': ('sen-0085', 'con-008', 'à condition de', 'infinitive'),
}
RESULTS = {'je réserverai': 'réserver', 'je partirai': 'partir', 'je partirai en mai': 'partir',
           'nous réserverons': 'réserver', 'tu réserveras': 'réserver', 'tu partiras': 'partir'}

# Teaching pairs for this two-clause exercise. A shared subject is fine with
# other subjunctive connectors (bien que, pourvu que, jusqu’à ce que, ...).
SHARED_FORMS = {
    'use-0075': ('pour que', 'pour'),
    'use-0077': ('afin que', 'afin de'),
    'use-0083': ('de manière à ce que', 'de manière à'),
    'use-0086': ('de peur que', 'de peur de'),
    'use-0087': ('de crainte que', 'de crainte de'),
    'use-0090': ('à condition que', 'à condition de'),
    'use-0093': ('à moins que', 'à moins de'),
    'use-0144': ('avant que', 'avant de'),
    'use-0229': ('sans que', 'sans'),
}


@dataclass(frozen=True)
class Restriction:
    position: int
    slot: str
    complement: str
    force: str
    mood: str | None


@dataclass(frozen=True)
class Use:
    id: str
    sense: str
    construction: str
    context: str
    connector: str
    review: str
    slots: dict
    orders: dict
    restrictions: tuple

    family: str = 'fam-007'
    nuance: tuple = ('', '')
    example: str = ''
    frame: tuple = ('', '')

    @property
    def objective(self):
        return OBJECTIVES[self.family]

    @property
    def sequence(self):
        return self.construction in ('con-001', 'con-002', 'con-015', 'con-025', 'con-027')

    @property
    def reversed_pair(self):
        # "Même si A, B" and "A. Pourtant, B." attach to different clauses.
        return self.sequence and self.family in ('fam-005', 'fam-007')

    @property
    def dependent(self):
        if self.sequence:
            return 'b' if 'b' in self.slots else 's'
        return next((slot for slot in self.slots if slot not in ('m', 'c')), 's')

    @property
    def main_slot(self):
        if self.sequence:
            return self.dependent if self.reversed_pair else 'a'
        return 'm'

    @property
    def idea_slot(self):
        return 'a' if self.reversed_pair else self.dependent

    @property
    def supported(self):
        return self.sequence or self.construction in (
            'con-004', 'con-005', 'con-006', 'con-008', 'con-026', 'con-028')

    def variant(self, first):
        if not self.supported:
            return None
        if self.sequence:
            if first != self.reversed_pair:
                return None
            order = ('a', 'c', self.dependent)
        else:
            order = ('c', self.dependent, 'm') if first else ('m', 'c', self.dependent)
        return next((n for n, slots in self.orders.items() if slots == order), None)


def load_groups(db):
    """Keep each sense in its own family, even for identical spellings."""
    result = {}
    slots, orders, rules = {}, {}, {}
    for construction,slot,kind in db.execute('SELECT construction_id,slot_id,complement_type FROM lm_atlas_slot'):
        slots.setdefault(construction, {})[slot] = kind
    for construction,variant,slot in db.execute("""SELECT construction_id,variant,slot_id
            FROM lm_atlas_slot_order ORDER BY position"""):
        orders.setdefault(construction, {}).setdefault(variant, []).append(slot)
    for key,*rule in db.execute("""SELECT use_id,position,slot_id,complement,force,mood
            FROM lm_atlas_restriction ORDER BY position"""):
        rules.setdefault(key, []).append(Restriction(*rule))
    for row in db.execute("""SELECT u.id,u.sense_id,u.construction_id,u.context_id,s.connector_fr,
            u.review_status,s.family_id,s.nuance_fr,s.nuance_en,coalesce((
                SELECT e.sentence_fr FROM lm_atlas_example e JOIN lm_resource x
                  ON x.kind='example' AND x.origin=r.origin AND x.source_key=e.id
                WHERE e.use_id=u.id AND e.review_status<>'rejected' AND x.retired=0
                  AND x.state<>'rejected' AND NOT EXISTS(SELECT 1 FROM lm_override WHERE resource_id=x.id)
                ORDER BY e.is_preferred DESC,e.id LIMIT 1),''),c.title_fr,c.title_en
            FROM lm_atlas_use u JOIN lm_atlas_sense s ON s.id=u.sense_id
            JOIN lm_atlas_construction c ON c.id=u.construction_id
            JOIN lm_atlas_context t ON t.id=u.context_id AND t.family_id=s.family_id
                AND t.construction_id=c.id
            JOIN lm_resource r ON r.source_key=u.id AND r.kind='use' AND r.origin=?
            WHERE r.retired=0 AND r.state<>'rejected' AND u.review_status<>'rejected'
              AND s.review_status<>'rejected'
              AND NOT EXISTS(SELECT 1 FROM lm_override WHERE resource_id=r.id)
            ORDER BY u.id""", (ATLAS,)):
        key, construction, family = row[0], row[2], row[6]
        if family not in OBJECTIVES or (key in PILOT and family != 'fam-007'):
            continue
        use = Use(*row[:6], slots.get(construction, {}),
                  {n: tuple(v) for n,v in orders.get(construction, {}).items()},
                  tuple(rules.get(key, ())), family, tuple(row[7:9]), row[9], tuple(row[10:]))
        result.setdefault(family, {})[key] = use
    groups = {}
    for family, goal in OBJECTIVES.items():
        uses = result.get(family, {})
        preferred = [f'use-{n:04d}' for n in goal.preferred]
        keys = [k for k in preferred if k in uses] + [k for k in uses if k not in preferred]
        if any(uses[k].variant(first) is not None for k in keys for first in (True, False)):
            groups[family] = {k: uses[k] for k in keys}
    return groups


def load_uses(db):
    """The original conditional exercise's public interface."""
    return {k: use for k,use in load_groups(db).get('fam-007', {}).items() if k in PILOT}


@dataclass(frozen=True)
class Clause:
    role: str
    surface: str
    subject: str | None = None
    verb: str | None = None
    form: str | None = None
    tense: str | None = None
    complement: str | None = None

    @property
    def answer(self):
        pattern, form = BY_WORDS[simple(self.surface)]
        return pattern.answer(form)

    @property
    def speaker(self):
        """Extract a subject cue without inferring a verb, mood or grade."""
        if self.subject:
            return self.subject
        words = simple(self.surface)
        if words.startswith("j'") and words[2:].strip():
            return 'je'
        parts = words.split(maxsplit=1)
        if len(parts)==2 and parts[0] in ('je','tu','nous','vous'):
            return parts[0]


def clause(role, text, family='fam-007'):
    """Only recognize exact exercise phrases. Keep the learner's original text."""
    key = simple(text)
    if role == 'result' and family == 'fam-007' and key in RESULTS:
        return Clause(role, text, key.split()[0], RESULTS[key], 'indicative', 'future', 'finite')
    if role == 'condition' and key in BY_WORDS:
        pattern, form = BY_WORDS[key]
        if any(simple(pattern.words(f)) in phrases(family,0) for f in pattern.forms):
            tense = form if form in ('future','imperfect') else 'present'
            return Clause(role, text, pattern.subject, pattern.verb,
                          'indicative' if tense != 'present' else form, tense,
                          'infinitive' if form == 'infinitive' else 'finite')
    if key in phrases(family, 0 if role == 'condition' else 1):
        subject = 'je' if key.startswith("j'") else key.split()[0]
        if subject in ('le','les'):
            subject = ' '.join(key.split()[:2])
        return Clause(role, text, subject, None, 'indicative', 'present', 'finite')
    return Clause(role, text)


@dataclass(frozen=True)
class SlotCheck:
    slot: str
    status: str
    reason: str
    source_ids: tuple
    required: str | None = None
    replacement: Clause | None = None
    alternative: str | None = None


@dataclass(frozen=True)
class Check:
    slots: dict

    @property
    def status(self):
        rank = ('compatible', 'advisory', 'unknown', 'needs_change', 'blocked')
        return max((r.status for r in self.slots.values()), key=rank.index)

    @property
    def replacement(self):
        problems = [r for r in self.slots.values() if r.status not in ('compatible', 'advisory')]
        return problems[0].replacement if len(problems) == 1 else None

    @property
    def alternative(self):
        return next((s.alternative for s in self.slots.values() if s.alternative), None)


def check_binding(use, variant, clauses):
    """Check a slot-ID → Clause binding. The connector comes from the exact Use.

    Conditions and results keep their roles across order changes. Unknown means
    ungraded. A required conflict stays visible even beside an unknown slot.
    """
    sources = (use.id, use.sense, use.construction, use.context)
    dep = use.dependent
    order = use.orders.get(variant)
    expected = PILOT.get(use.id)
    if not use.supported:
        connector = SlotCheck('c', 'unknown', 'frame', sources)
    elif (not order or set(order) != set(use.slots) or
          variant not in (use.variant(True), use.variant(False))):
        connector = SlotCheck('c', 'needs_change' if use.orders else 'unknown', 'order', sources)
    elif expected and expected[:3] != (use.sense, use.construction, fold(use.connector)):
        connector = SlotCheck('c', 'unknown', 'source', sources)
    else:
        connector = SlotCheck('c', 'compatible', 'order_ok', sources)

    def assess(slot, role, item):
        rules = [r for r in use.restrictions if r.slot == slot]
        ids = sources + tuple(f'{use.id}/{r.position}' for r in rules)
        rule = rules[0] if len(rules) == 1 else None
        requested = rule.mood if rule and rule.force != 'inapplicable' else use.slots.get(slot)

        def result(status, reason, replacement=None):
            return SlotCheck(slot, status, reason, ids, requested, replacement)

        if not item:
            return result('unknown', 'empty')
        if item.role != role:
            return result('needs_change', 'role')
        if connector.reason in ('frame', 'source'):
            return result('unknown', connector.reason)
        main = clauses.get(use.main_slot)
        pair = SHARED_FORMS.get(use.id)
        if (role == 'condition' and pair and fold(use.connector) == pair[0]
                and rule and rule.force == 'required' and requested == 'subjunctive'
                and rule.complement == use.slots.get(slot) == 'finite'
                and main and main.speaker and main.speaker == item.speaker):
            return SlotCheck(slot, 'blocked', 'shared_subject', ids, requested, alternative=pair[1])
        if not item.complement:
            return result('unknown', 'review')
        if role == 'result':
            if rules and not (use.sequence and rule and rule.mood == item.form
                              and rule.complement == item.complement):
                return result('unknown', 'review')
            if use.family == 'fam-007' and (item.tense != 'future' or item.form != 'indicative'
                                            or item.complement != 'finite'):
                return result('needs_change', 'future')
            if item != clause(role, item.surface, use.family):
                return result('unknown', 'review')
            return result('compatible', 'result_ok' if use.family == 'fam-007' else 'fits')
        pattern = BY_WORDS.get(simple(item.surface))

        def change_to(form):
            if (pattern and form in pattern[0].forms and
                    item == clause(role, item.surface, use.family)):
                return clause(role, pattern[0].words(form), use.family)

        if use.sequence and slot in ('a','b') and not rules:
            # A subordinate verb cannot simply be copied to an independent
            # assertion, e.g. « bien qu’il pleuve » → « il pleut. Pourtant… ».
            if item.complement != 'finite' or item.form == 'subjunctive':
                return result('needs_change', 'finite', change_to('indicative'))
            if item != clause(role, item.surface, use.family):
                return result('unknown', 'review')
            return result('compatible', 'fits')
        if (not rule or not requested or rule.complement != use.slots.get(slot)
                or (expected and requested != expected[3])):
            return result('unknown', 'no_rule')
        if dep == 'i' or item.complement == 'infinitive':
            if not main or not main.subject or not item.subject:
                return result('unknown', 'who')
            if item.subject != main.subject:
                return result('needs_change', 'subject')
        if use.id in PILOT and item.tense != 'present':
            return result('needs_change', 'present', change_to(requested))
        if use.id in ('use-0122','use-0234') and item.tense != 'imperfect':
            return result('needs_change', 'imperfect', change_to('imperfect'))
        if use.family == 'fam-009' and use.id != 'use-0122' and item.tense == 'imperfect':
            return result('advisory', 'comparison')
        if item.complement != rule.complement:
            return result('needs_change', 'type', change_to(requested))
        if item.form != requested:
            if rule.force == 'typical':
                return result('advisory', 'typical')
            # Indicative and subjunctive have the same written form here.
            if not (requested == 'subjunctive' and simple(item.surface) in
                    ('le train arrive en gare', 'les invités arrivent')):
                return result('needs_change', 'mood', change_to(requested))
        if item != clause(role, item.surface, use.family):
            return result('unknown', 'review')
        return result('compatible', 'condition_ok' if use.family == 'fam-007' else 'fits')

    return Check({'c': connector,
                  use.main_slot: assess(use.main_slot, 'result', clauses.get(use.main_slot)),
                  use.idea_slot: assess(use.idea_slot, 'condition', clauses.get(use.idea_slot))})


@dataclass(frozen=True)
class Draft:
    use_id: str
    first: bool
    main: Clause
    condition: Clause

    def check(self, use):
        return check_binding(use, use.variant(self.first),
                             {use.main_slot: self.main, use.idea_slot: self.condition})

    def parts(self, use):
        """Punctuation belongs to the spoken order. Never mutate the source clauses."""
        main, condition = (c.surface.strip().rstrip('.!?') for c in (self.main, self.condition))
        connector = use.connector.lower()
        if self.main.complement:
            main = main.lower()
        if self.condition.complement:
            condition = condition.lower()
        if use.reversed_pair:
            main, condition = condition, main
        if condition.lower().startswith(('il ', 'ils ')) and (connector == 'si' or connector.endswith(' si')):
            connector = connector[:-1] + '’'
        elif condition and condition[0].lower() in 'aeiouyéèêâîôû' and connector.endswith(('que', ' de')):
            connector = connector[:-1] + '’'
        if use.sequence:
            if use.construction == 'con-027':
                main += ','
            elif use.construction != 'con-001':
                main += '.'
                connector = connector[:1].upper() + connector[1:]
                if use.construction == 'con-002':
                    connector += ','
            return main, connector, condition + '.'
        if self.first:
            return connector, condition + ',', main + '.'
        return main, connector, condition + '.'

    def sentence(self, use):
        parts = self.parts(use)
        index = 0 if self.first and not use.sequence else 1
        join = '' if parts[index].endswith('’') else ' '
        pair = join.join(parts[index:index+2])
        text = pair + ' ' + parts[2] if index == 0 else parts[0] + ' ' + pair
        return text[:1].upper() + text[1:]

    def contrast(self, original):
        """Offer the two recorded forms only after the new phrase has been shown."""
        before, after = original.condition, self.condition
        a, b = (BY_WORDS.get(simple(c.surface)) for c in (before,after))
        if a and b and a[0] == b[0] and a != b:
            return before.answer, after.answer


def matches_completion(text, draft, use, change):
    """Allow a verb, a condition or a dictated sentence in this exact order."""
    def normalized(value):
        return ' '.join(fold(value).rstrip('.,!?…').replace(',', ' ').split())

    model = replace(draft, condition=change)
    answers = (change.answer, change.surface, model.sentence(use))
    return normalized(text) in {normalized(s) for s in answers}


class Workshop:
    """A private rehearsal. Only explicit acceptance or movement changes the binding."""

    def __init__(self, uses):
        self.uses = uses
        self.history = []
        self.assisted = False
        self.family = next(iter(uses.values())).family if uses else 'fam-007'
        self.objective = OBJECTIVES[self.family]
        self.start(*reversed(self.objective.pairs()[0]))

    def start(self, main, condition):
        left = clause('condition', condition, self.family)
        right = clause('result', main, self.family)
        # Keep the intended relationship even if it requires a correction.
        first = self.family in ('fam-007','fam-005','fam-010')
        self.original = self.available(Draft(next(iter(self.uses),'use-0088'), first, right, left))
        self.current = self.original
        self.history.clear()
        self.assisted = False

    def available(self, draft):
        """Re-evaluate the connector when a learner changes the subjects."""
        for key in dict.fromkeys((draft.use_id,*self.uses)):
            use = self.uses.get(key)
            if not use or (use.variant(True) is None and use.variant(False) is None):
                continue
            first = draft.first if use.variant(draft.first) is not None else not draft.first
            candidate = replace(draft, use_id=key, first=first)
            if candidate.check(use).status != 'blocked':
                return candidate
        return draft

    def edit(self, main, condition):
        self.history.append((self.original, self.current))
        self.original = self.current = self.available(replace(self.current, main=main, condition=condition))

    def preview(self, key, answer=None, *, reveal=False):
        use = self.uses[key]
        proposed = replace(self.current, use_id=key)
        if use.variant(proposed.first) is None and use.variant(not proposed.first) is not None:
            proposed = replace(proposed, first=not proposed.first)
        check = proposed.check(use)
        if reveal:
            self.assisted = True
        if check.replacement and (reveal or answer is not None):
            change = check.replacement
            word = change.answer
            if reveal or fold(answer) in (word, fold(change.surface)):
                proposed = replace(proposed, condition=change)
        return proposed

    def try_phrases(self, key, *, main=None, condition=None):
        """Check the edited blocks without changing the accepted draft or revealing a form."""
        use = self.uses[key]
        draft = self.preview(key)
        if main is not None:
            draft = replace(draft, main=clause('result', main.strip(), self.family))
        if condition is not None:
            change = draft.check(use).slots[use.idea_slot].replacement
            if change and matches_completion(condition, draft, use, change):
                answer = change
            else:
                answer = clause('condition', condition.strip(), self.family)
            draft = replace(draft, condition=answer)
        check = draft.check(use)
        if check.status in ('blocked','needs_change') or check.slots['c'].status != 'compatible':
            return None
        if main is not None and check.slots[use.main_slot].status == 'unknown':
            return None
        if condition is not None and check.slots[use.idea_slot].status == 'unknown':
            return None
        return draft

    def accept(self, draft, *, same_subject=False, ungraded=False):
        use = self.uses[draft.use_id]
        result = draft.check(use)
        if result.slots['c'].status != 'compatible' or draft == self.current:
            return False
        if result.status in ('blocked','needs_change') or (result.status == 'unknown' and not ungraded):
            return False
        if use.dependent == 'i' and not same_subject:
            return False
        self.history.append((self.original, self.current))
        self.current = draft
        return True

    def swap(self):
        draft = replace(self.current, first=not self.current.first)
        use = self.uses[draft.use_id]
        if use.variant(draft.first) is None:
            return False
        self.history.append((self.original, self.current))
        self.current = draft
        return True

    def undo(self):
        if self.history:
            self.original, self.current = self.history.pop()
