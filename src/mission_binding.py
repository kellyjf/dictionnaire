"""Phase 6. Read the Atlas mirror once, then check the travel exercise without I/O."""
from dataclasses import dataclass, replace

from mission_catalog import fold
from missions_source import ATLAS


# These are specific senses, not spelling matches across the connector catalog.
PILOT = {
    'use-0088': ('sen-0084', 'con-004', 'si', 'indicative'),
    'use-0090': ('sen-0086', 'con-004', 'à condition que', 'subjunctive'),
    'use-0089': ('sen-0085', 'con-008', 'à condition de', 'infinitive'),
}
# The complete reviewed phrases bound the scope of every replacement.
FORMS = {
    'pouvoir': {
        'indicative': ('peux', 'je peux partir'),
        'subjunctive': ('puisse', 'je puisse partir'),
        'infinitive': ('pouvoir', 'pouvoir partir'),
    },
    'avoir': {
        'indicative': ('ai', 'j’ai assez d’argent'),
        'subjunctive': ('aie', 'j’aie assez d’argent'),
        'infinitive': ('avoir', 'avoir assez d’argent'),
    },
}
RESULTS = {'je réserverai': 'réserver', 'je partirai': 'partir', 'je partirai en mai': 'partir',
           'nous réserverons': 'réserver'}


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

    @property
    def dependent(self):
        return next((slot for slot in self.slots if slot not in ('m', 'c')), 's')

    def variant(self, first):
        order = ('c', self.dependent, 'm') if first else ('m', 'c', self.dependent)
        return next((n for n, slots in self.orders.items() if slots == order), None)


def load_uses(db):
    """Only local, active pilot records. Missing evidence never becomes a default rule."""
    uses = {}
    for key in PILOT:
        row = db.execute("""SELECT u.id,u.sense_id,u.construction_id,u.context_id,s.connector_fr,u.review_status
            FROM lm_atlas_use u JOIN lm_atlas_sense s ON s.id=u.sense_id
            JOIN lm_resource r ON r.source_key=u.id AND r.kind='use' AND r.origin=?
            WHERE u.id=? AND r.retired=0 AND r.state<>'rejected' AND u.review_status<>'rejected'
              AND s.review_status<>'rejected' AND s.family_id='fam-007'
              AND NOT EXISTS(SELECT 1 FROM lm_override WHERE resource_id=r.id)""", (ATLAS, key)).fetchone()
        if not row:
            continue
        construction = row[2]
        slots = dict(db.execute("""SELECT slot_id,complement_type FROM lm_atlas_slot
            WHERE construction_id=? ORDER BY position""", (construction,)))
        orders = {}
        for variant, slot in db.execute("""SELECT variant,slot_id FROM lm_atlas_slot_order
                WHERE construction_id=? ORDER BY variant,position""", (construction,)):
            orders.setdefault(variant, []).append(slot)
        rules = db.execute("""SELECT position,slot_id,complement,force,mood FROM lm_atlas_restriction
            WHERE use_id=? ORDER BY position""", (key,))
        uses[key] = Use(*row, slots, {n: tuple(v) for n, v in orders.items()},
                        tuple(Restriction(*r) for r in rules))
    return uses


@dataclass(frozen=True)
class Clause:
    role: str
    surface: str
    subject: str | None = None
    verb: str | None = None
    form: str | None = None
    tense: str | None = None
    complement: str | None = None


def clause(role, text):
    """Recognize only authored examples. Free drafts retain the learner's actual words."""
    key = fold(text).rstrip('.')
    if role == 'result' and key in RESULTS:
        return Clause(role, text, key.split()[0], RESULTS[key], 'indicative', 'future', 'finite')
    if role == 'condition':
        for verb, forms in FORMS.items():
            for form, (_, words) in forms.items():
                if key == fold(words):
                    return Clause(role, text, 'je', verb, form, 'present',
                                  'infinitive' if form == 'infinitive' else 'finite')
    return Clause(role, text)


@dataclass(frozen=True)
class SlotCheck:
    slot: str
    status: str
    reason: str
    source_ids: tuple
    required: str | None = None
    replacement: Clause | None = None


@dataclass(frozen=True)
class Check:
    slots: dict

    @property
    def status(self):
        rank = ('compatible', 'advisory', 'unknown', 'needs_change')
        return max((r.status for r in self.slots.values()), key=rank.index)

    @property
    def replacement(self):
        problems = [r for r in self.slots.values() if r.status in ('unknown', 'needs_change')]
        return problems[0].replacement if len(problems) == 1 else None


def check_binding(use, variant, clauses):
    """Check a slot-ID → Clause binding. The connector comes from the exact Use.

    Conditions and results keep their roles across order changes. Unknown means
    ungraded. A required conflict stays visible even beside an unknown slot.
    """
    sources = (use.id, use.sense, use.construction, use.context)
    dep = use.dependent
    order = use.orders.get(variant)
    expected = PILOT.get(use.id)
    if not order or order not in (('m', 'c', dep), ('c', dep, 'm')) or set(order) != set(use.slots):
        connector = SlotCheck('c', 'needs_change' if use.orders else 'unknown', 'order', sources)
    elif not expected or expected[:3] != (use.sense, use.construction, fold(use.connector)):
        connector = SlotCheck('c', 'unknown', 'source', sources)
    else:
        connector = SlotCheck('c', 'compatible', 'order_ok', sources)

    def assess(slot, role, item):
        rules = [r for r in use.restrictions if r.slot == slot]
        ids = sources + tuple(f'{use.id}/{r.position}' for r in rules)
        rule = rules[0] if len(rules) == 1 else None
        requested = (rule.mood if rule and rule.force != 'inapplicable' else use.slots.get(slot))

        def result(status, reason, replacement=None):
            return SlotCheck(slot, status, reason, ids, requested, replacement)

        if not item:
            return result('unknown', 'empty')
        if item.role != role:
            return result('needs_change', 'role')
        if role == 'result':
            if not all((item.verb, item.tense, item.subject, item.form, item.complement)) or rules:
                return result('unknown', 'review')
            if item.tense != 'future' or item.form != 'indicative' or item.complement != 'finite':
                return result('needs_change', 'future')
            if item != clause('result', item.surface):
                return result('unknown', 'review')
            return result('compatible', 'result_ok')
        if not rule or not requested or rule.complement != use.slots.get(slot):
            return result('unknown', 'no_rule')
        if dep == 'i' or item.complement == 'infinitive':
            main = clauses.get('m')
            if not main or not main.subject or not item.subject:
                return result('unknown', 'who')
            if item.subject != main.subject:
                return result('needs_change', 'subject')
        if not item.complement:
            return result('unknown', 'review')
        wrong_type = item.complement != rule.complement
        if not wrong_type and not all((item.form, item.subject, item.verb, item.tense)):
            return result('unknown', 'review')
        if item.tense and item.tense != 'present':
            return result('needs_change', 'present')
        if not wrong_type and rule.force == 'typical' and item.form != requested:
            return result('advisory', 'typical')
        if wrong_type or (rule.force == 'required' and item.form != requested):
            change = None
            if (expected and requested == expected[3] and item.verb in FORMS
                    and item == clause('condition', item.surface)):
                change = clause('condition', FORMS[item.verb][requested][1])
            return result('needs_change', 'type' if wrong_type else 'mood', change)
        if not expected or expected[3] != requested or item != clause('condition', item.surface):
            return result('unknown', 'review')
        return result('compatible', 'condition_ok')

    return Check({'c': connector, 'm': assess('m', 'result', clauses.get('m')),
                  dep: assess(dep, 'condition', clauses.get(dep))})


@dataclass(frozen=True)
class Draft:
    use_id: str
    first: bool
    main: Clause
    condition: Clause

    def check(self, use):
        return check_binding(use, use.variant(self.first), {'m': self.main, use.dependent: self.condition})

    def parts(self, use):
        """Punctuation belongs to the spoken order. Never mutate the source clauses."""
        main, condition = (c.surface.strip().removesuffix('.') for c in (self.main, self.condition))
        connector = use.connector.lower()
        if fold(main) in RESULTS:
            main = main.lower()
        if self.condition.verb:
            condition = condition.lower()
        if condition.lower().startswith(('il ', 'ils ')) and connector == 'si':
            connector = 's’'
        elif condition and condition[0].lower() in 'aeiouyéèêâîôû' and connector.endswith((' que', ' de')):
            connector = connector[:-1] + '’'
        if self.first:
            return connector, condition + ',', main + '.'
        return main, connector, condition + '.'

    def sentence(self, use):
        parts = self.parts(use)
        index = 0 if self.first else 1
        join = '' if parts[index].endswith('’') else ' '
        pair = join.join(parts[index:index+2])
        text = pair + ' ' + parts[2] if self.first else parts[0] + ' ' + pair
        return text[:1].upper() + text[1:]

    def contrast(self, original):
        """Offer the two recorded forms only after the new phrase has been shown."""
        before, after = original.condition, self.condition
        if before.verb in FORMS and before.verb == after.verb and before.form != after.form:
            forms = FORMS[before.verb]
            return forms[before.form][0], forms[after.form][0]


def matches_completion(text, draft, use, change):
    """Allow a verb, a condition or a dictated sentence in this exact order."""
    def normalized(value):
        return ' '.join(fold(value).rstrip('.,!?…').replace(',', ' ').split())

    model = replace(draft, condition=change)
    answers = (FORMS[change.verb][change.form][0], change.surface, model.sentence(use))
    return normalized(text) in {normalized(s) for s in answers}


class Workshop:
    """A private rehearsal. Only explicit acceptance or movement changes the binding."""

    def __init__(self, uses):
        self.uses = uses
        self.history = []
        self.assisted = False
        self.start('je réserverai', 'je peux partir')

    def start(self, main, condition):
        self.original = Draft('use-0088', True, clause('result', main), clause('condition', condition))
        self.current = self.original
        self.history.clear()
        self.assisted = False

    def edit(self, main, condition):
        self.history.append((self.original, self.current))
        self.original = self.current = replace(self.current, main=main, condition=condition)

    def preview(self, key, answer=None, *, reveal=False):
        use = self.uses[key]
        check = self.current.check(use)
        proposed = replace(self.current, use_id=key)
        if reveal:
            self.assisted = True
        if check.replacement and (reveal or answer is not None):
            change = check.replacement
            word = FORMS[change.verb][change.form][0]
            if reveal or fold(answer) in (word, fold(change.surface)):
                proposed = replace(proposed, condition=change)
        return proposed

    def try_phrases(self, key, *, main=None, condition=None):
        """Check the edited blocks without changing the accepted draft or revealing a form."""
        use = self.uses[key]
        draft = replace(self.current, use_id=key)
        if main is not None:
            draft = replace(draft, main=clause('result', main.strip()))
        if condition is not None:
            change = draft.check(use).slots[use.dependent].replacement
            if change and matches_completion(condition, draft, use, change):
                answer = change
            else:
                answer = clause('condition', condition.strip())
            draft = replace(draft, condition=answer)
        check = draft.check(use)
        if check.status == 'needs_change' or check.slots['c'].status != 'compatible':
            return None
        if main is not None and check.slots['m'].status == 'unknown':
            return None
        if condition is not None and check.slots[use.dependent].status == 'unknown':
            return None
        return draft

    def accept(self, draft, *, same_subject=False, ungraded=False):
        use = self.uses[draft.use_id]
        result = draft.check(use)
        if result.slots['c'].status != 'compatible' or draft == self.current:
            return False
        if result.status == 'needs_change' or (result.status == 'unknown' and not ungraded):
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
