"""Session-only state for a finite conversation, separate from the immutable script."""
from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from mission_scenes import FINISH, FREE, STARTS
from missions_source import digest

LIMIT = 6
MAX_FILE = 2_000_000
SUFFIX = '.conversation.json'
OUTCOMES = ('unjudged', 'confirmed', 'unresolved')
RATINGS = ('unjudged', 'used', 'retry')


@dataclass(frozen=True)
class Draft:
    intent: int = 0
    guided: bool = False
    frame: int = -1
    ending: int = -1
    text: str = ''
    aid: int = 0  # 0 = independent, 1 = openings shown, 2 = completions shown

    def answer(self, node):
        if not self.guided:
            return self.text.strip()
        if self.ending < 0:
            return None
        frame = node.choices[self.intent].frames[self.frame]
        return frame.stem + ' ' + frame.endings[self.ending]


@dataclass(frozen=True)
class Run:
    node: str
    answers: tuple = ()
    draft: Draft = Draft()
    outcome: str = OUTCOMES[0]
    rating: str = RATINGS[0]
    recorded: bool = False

    @property
    def aid(self):
        return max((d.aid for d in self.answers), default=0)


@dataclass(frozen=True)
class Result:
    mission: str
    aid: int
    outcome: str
    rating: str


def destination(node, draft, count):
    key = node.choices[draft.intent].destination
    return FREE if count >= LIMIT and key != FINISH else key


def validate_draft(node, draft):
    """Reject impossible or stale selections, including attempts to lower recorded help."""
    if (type(draft.guided) is not bool or not isinstance(draft.text, str) or len(draft.text) > 500
            or any(type(i) is not int for i in (draft.intent, draft.frame, draft.ending, draft.aid))
            or not 0 <= draft.intent < len(node.choices) or not 0 <= draft.aid <= 2):
        raise ValueError('Invalid answer')
    frames = node.choices[draft.intent].frames
    if (draft.guided and (not frames or draft.aid < 1) or not -1 <= draft.frame < len(frames)
            or (draft.frame >= 0 and draft.aid != 2)):
        raise ValueError('Invalid opening')
    endings = frames[draft.frame].endings if draft.frame >= 0 else ()
    if not -1 <= draft.ending < len(endings):
        raise ValueError('Invalid completion')


class Conversation:
    """Each starting scene has its own stack of paths. Revisiting an answer forks a path."""
    def __init__(self, script, start='15.1'):
        self.script = script.validate()
        self.version = digest(asdict(script))
        self.paths = {key: [Run(key)] for key in STARTS}
        self.results = []
        self.select(start)
        self.dirty = False

    def select(self, key):
        if key not in self.paths:
            raise ValueError('Unknown conversation')
        self.start = key

    @property
    def run(self):
        return self.paths[self.start][-1]

    @property
    def node(self):
        return self.script.node(self.run.node)

    @property
    def mission(self):
        if self.run.node not in (FINISH, FREE):
            return self.node.mission
        turns = self.turns()
        return next((n.mission for n, _ in reversed(turns) if n.mission), self.start)

    @property
    def can_restore(self):
        return len(self.paths[self.start]) > 1

    def turns(self):
        entries = []
        key = self.start
        for i, answer in enumerate(self.run.answers, 1):
            node = self.script.node(key)
            entries.append((node, answer))
            key = destination(node, answer, i)
        return entries

    def _update(self, **fields):
        run = replace(self.run, **fields)
        if run != self.run:
            self.paths[self.start][-1] = run
            self.dirty = True

    def change(self, *, intent=None, frame=None, discard=False):
        """Return False before dropping an incompatible selection. Preserve independent text."""
        d = self.run.draft
        previous = self.node.choices[d.intent]
        index = d.intent if intent is None else intent
        if not 0 <= index < len(self.node.choices):
            raise ValueError('Unknown intention')
        options = self.node.choices[index].frames
        if frame is None:
            stem = previous.frames[d.frame].stem if d.frame >= 0 else None
            frame = next((i for i, f in enumerate(options) if f.stem == stem), -1)
        if not -1 <= frame < len(options):
            raise ValueError('Unknown opening')
        endings = options[frame].endings if frame >= 0 else ()
        old = previous.frames[d.frame].endings[d.ending] if d.ending >= 0 else None
        ending = endings.index(old) if old in endings else -1
        if not discard and ((old and ending < 0) or (d.frame >= 0 and frame < 0)):
            return False
        guided = d.guided and bool(options)
        self._update(draft=replace(d, intent=index, frame=frame, ending=ending, guided=guided,
                                   aid=2 if frame >= 0 else d.aid))
        return True

    def compose(self, *, guided=None, text=None, ending=None):
        d = self.run.draft
        if guided is not None:
            d = replace(d, guided=guided, aid=max(d.aid, int(guided)))
        if text is not None:
            d = replace(d, text=text)
        if ending is not None:
            d = replace(d, ending=ending)
        validate_draft(self.node, d)
        self._update(draft=d)

    def advance(self):
        d = self.run.draft
        validate_draft(self.node, d)
        if d.answer(self.node) is None:
            raise ValueError('Choose an ending')
        answers = self.run.answers + (d,)
        self._update(node=destination(self.node, d, len(answers)), answers=answers, draft=Draft())

    def revise(self, index):
        turns = self.turns()
        if not 0 <= index < len(turns):
            raise ValueError('Unknown turn')
        node, answer = turns[index]
        self.paths[self.start].append(Run(node.key, self.run.answers[:index], answer))
        self.dirty = True

    def restart(self):
        if self.run != Run(self.start):
            self.paths[self.start].append(Run(self.start))
            self.dirty = True

    def restore(self):
        if self.can_restore:
            self.paths[self.start].pop()
            self.dirty = True

    def assess(self, outcome, rating):
        if self.run.node != FINISH or outcome not in OUTCOMES or rating not in RATINGS:
            raise ValueError('Invalid reflection')
        self._update(outcome=outcome, rating=rating, recorded=False)

    def record(self):
        if self.run.node != FINISH or self.run.recorded:
            raise ValueError('Unfinished or already recorded exchange')
        self.results.append(Result(self.mission, self.run.aid, self.run.outcome, self.run.rating))
        self._update(recorded=True)

    def save(self, path):
        """Explicit, private local file. Store answers and choices, never script or teacher data."""
        path = Path(path)
        if not path.name.endswith(SUFFIX):
            raise ValueError('Expected ' + SUFFIX)
        payload = dict(version=self.version, start=self.start,
                       paths={k: [asdict(p) for p in paths] for k, paths in self.paths.items()},
                       results=[asdict(r) for r in self.results])
        data = json.dumps(payload, ensure_ascii=False).encode()
        if len(data) > MAX_FILE:
            raise ValueError('Conversation too large')
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            name = Path(tmp.name)
            try:
                tmp.write(data)
                tmp.close()
                os.replace(name, path)
            finally:
                name.unlink(missing_ok=True)
        self.dirty = False

    @classmethod
    def load(cls, script, path):
        """Replay picks against the same script before replacing any open session."""
        with Path(path).open('rb') as f:
            raw = f.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise ValueError('Conversation too large')
        try:
            data = json.loads(raw)
            session = cls(script, data['start'])
            if data['version'] != session.version or data['paths'].keys() != session.paths.keys():
                raise ValueError('Conversation version changed')
            for start, paths in data['paths'].items():
                if not isinstance(paths, list) or not paths:
                    raise ValueError('Missing conversation')
                session.paths[start] = [session._decode(start, path) for path in paths]
            for row in data['results']:
                r = Result(**row)
                if (r.mission not in STARTS or type(r.aid) is not int or r.aid not in range(3)
                        or r.outcome not in OUTCOMES or r.rating not in RATINGS):
                    raise ValueError('Invalid result')
                session.results.append(r)
            return session
        except (KeyError, AttributeError, TypeError, RecursionError, StopIteration) as exc:
            raise ValueError('Invalid conversation') from exc

    def _decode(self, start, raw):
        run = Run(**dict(raw, draft=Draft(**raw['draft']),
                         answers=tuple(Draft(**d) for d in raw['answers'])))
        key = start
        for count, d in enumerate(run.answers, 1):
            node = self.script.node(key)
            validate_draft(node, d)
            if d.answer(node) is None:
                raise ValueError('Incomplete answer')
            key = destination(node, d, count)
        if (key != run.node or run.outcome not in OUTCOMES or run.rating not in RATINGS
                or type(run.recorded) is not bool):
            raise ValueError('Invalid conversation state')
        if key == FINISH:
            if run.draft != Draft():
                raise ValueError('Unexpected draft')
        else:
            validate_draft(self.script.node(key), run.draft)
            if run.outcome != OUTCOMES[0] or run.rating != RATINGS[0] or run.recorded:
                raise ValueError('Premature outcome')
        return run
