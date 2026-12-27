"""Offline lesson revisions, publication, meetings and anonymous follow-up."""
from dataclasses import dataclass
import json
import time
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mission_catalog import content, fold, resolve
from mission_pilot import ACTIVITIES, CHOICES, pilot_ids
from missions_source import digest, resource


def new_id():
    return str(uuid4())


class Conflict(ValueError):
    pass


def check_prompt(private, prompt):
    source = ' '.join(fold(private).split())
    rewritten = ' '.join(fold(prompt).split())
    if not rewritten or source in rewritten:
        raise ValueError('Write a separate prompt.')


@dataclass(frozen=True)
class Step:
    activity_id: str
    minutes: int
    prompt: str
    prompt_en: str = ''
    notes: str = ''


@dataclass(frozen=True)
class Selection:
    position: int
    resource_id: str
    role: str = 'prompt'
    rank: int = 0


@dataclass(frozen=True)
class Draft:
    id: str
    version: int
    steps: tuple
    selections: tuple


def move(steps, selections, start, end):
    """Move an activity together with everything attached to it."""
    order = list(range(1,len(steps)+1))
    order.insert(end-1,order.pop(start-1))
    positions = {old:i for i,old in enumerate(order,1)}
    return ([steps[n-1] for n in order],
            [Selection(positions[s.position],s.resource_id,s.role,s.rank) for s in selections])


def write_steps(db, rid, steps, selections):
    db.execute('DELETE FROM lm_selection WHERE revision_id=?', (rid,))
    db.execute('DELETE FROM lm_step WHERE revision_id=?', (rid,))
    db.executemany('INSERT INTO lm_step VALUES (?,?,?,?,?,?,?)',
                   [(rid,n,s.activity_id,s.minutes,s.prompt,s.prompt_en,s.notes)
                    for n,s in enumerate(steps,1)])
    db.executemany('INSERT INTO lm_selection VALUES (?,?,?,?,?)',
                   [(rid,s.position,s.resource_id,s.role,s.rank) for s in selections])


def projection(packet, audience):
    """Build audience-specific documents before rendering. Never hand the renderer private notes."""
    roles = {'speaker': {'prompt'}, 'partner': {'partner'},
             'teacher': {'prompt','partner','key','reference','facilitator'}}[audience]
    return dict(audience=audience, number=packet['number'], minutes=packet['minutes'],
                steps=[dict(title=s['title'], minutes=s['minutes'], prompt=s['prompt'],
                            support=s['support'], items=[dict(role=x['role'], fr=x['fr'], en=x['en'])
                                                       for x in s['items'] if x['role'] in roles])
                       for s in packet['steps']])


class Lessons:
    def __init__(self, db):
        self.db = db
        db.execute('PRAGMA foreign_keys=ON')
        if not db.execute('PRAGMA foreign_keys').fetchone()[0]:
            raise ValueError('Enable foreign keys before opening a lesson.')

    def create(self, title, course=None, zone='America/Denver', sample=True, minutes=90,
               course_title='Conversation'):
        try:
            ZoneInfo(zone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f'Unknown IANA time zone · {zone}') from exc
        if not title.strip() or not course_title.strip():
            raise ValueError('Choose a title.')
        lesson, rid = new_id(), new_id()
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            ids = pilot_ids(db)
            if course is None:
                course = new_id()
                db.execute('INSERT INTO lm_course VALUES (?,?,?)', (course,course_title,zone))
            db.execute('INSERT INTO lm_lesson VALUES (?,?,?,?)', (lesson,ids['next-year'],title,minutes))
            db.execute('''INSERT INTO lm_plan SELECT ?,coalesce(max(position),0)+1,?
                          FROM lm_plan WHERE course_id=?''', (course,lesson,course))
            db.execute("INSERT INTO lm_revision VALUES (?,?,1,'draft',0,NULL,NULL)", (rid,lesson))
            if sample:
                steps = [Step(ids[key],m,fr,en) for key,m,_,_,fr,en,_ in ACTIVITIES]
                choices = [Selection(n,ids[code],role,i) for i,(n,code,role) in enumerate(CHOICES)]
                write_steps(db,rid,steps,choices)
                db.execute('''INSERT INTO lm_objective SELECT ?,id,1 FROM lm_target
                              WHERE resource_id=?''', (rid,ids['condition']))
        return course, lesson

    def plan(self, course):
        return self.db.execute('''SELECT l.id,l.title FROM lm_plan p JOIN lm_lesson l ON p.lesson_id=l.id
                                  WHERE course_id=? ORDER BY p.position''', (course,)).fetchall()

    def reorder(self, course, expected, ordered):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if [lid for lid,_ in self.plan(course)] != expected or sorted(expected)!=sorted(ordered):
                raise Conflict()
            db.execute('DELETE FROM lm_plan WHERE course_id=?', (course,))
            db.executemany('INSERT INTO lm_plan VALUES (?,?,?)',
                           [(course,i,lid) for i,lid in enumerate(ordered,1)])

    def draft(self, lesson):
        rid,version = self.db.execute("""SELECT id,version FROM lm_revision
            WHERE lesson_id=? AND status='draft'""", (lesson,)).fetchone()
        steps = tuple(Step(*r) for r in self.db.execute('''SELECT activity_id,minutes,prompt,prompt_en,notes
            FROM lm_step WHERE revision_id=? ORDER BY position''', (rid,)))
        selections = tuple(Selection(*r) for r in self.db.execute('''SELECT position,resource_id,role,rank
            FROM lm_selection WHERE revision_id=? ORDER BY position,rank,resource_id''', (rid,)))
        return Draft(rid,version,steps,selections)

    def check(self, expected):
        row = self.db.execute("""SELECT lesson_id,number FROM lm_revision
            WHERE id=? AND version=? AND status='draft'""", (expected.id,expected.version)).fetchone()
        if not row:
            raise Conflict()
        return row

    def save_draft(self, expected_revision, steps, selections):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            lesson,_ = self.check(expected_revision)
            write_steps(db,expected_revision.id,steps,selections)
            db.execute('UPDATE lm_revision SET version=version+1 WHERE id=?', (expected_revision.id,))
            return self.draft(lesson)

    def build(self, expected, *, allow_overrun=False):
        lesson,number = self.check(expected)
        draft = self.draft(lesson)
        if draft != expected:
            raise Conflict()
        limit, = self.db.execute('SELECT minutes FROM lm_lesson WHERE id=?',(lesson,)).fetchone()
        total = sum(s.minutes for s in draft.steps)
        if not total or (total>limit and not allow_overrun):
            raise ValueError(f'{total} / {limit} min')
        steps = []
        for n,step in enumerate(draft.steps,1):
            try:
                activity = resolve(self.db,step.activity_id)
                if activity.kind!='activity' or not activity.eligible:
                    raise ValueError(activity.key)
                title,_ = content(self.db,activity)
            except ValueError as exc:
                raise ValueError(f'{n} · {exc}') from exc
            items = []
            for pick in draft.selections:
                if pick.position != n:
                    continue
                try:
                    r = resolve(self.db,pick.resource_id)
                    if not r.eligible or (r.kind in ('partner','key') and pick.role != r.kind):
                        raise ValueError(f'{r.key} · {r.fr}')
                    fr,en = content(self.db,r)
                except ValueError as exc:
                    raise ValueError(f'{n} · {exc}') from exc
                items.append(dict(id=r.id,digest=r.digest,role=pick.role,fr=fr,en=en))
            cue, = self.db.execute('SELECT finish FROM lm_activity WHERE resource_id=?',
                                   (activity.id,)).fetchone()
            items.append(dict(role='facilitator',fr=cue,en=''))
            steps.append(dict(title=title,activity=activity.id,digest=activity.digest,
                              minutes=step.minutes,prompt=step.prompt,
                              support=step.prompt_en,items=items))
        return dict(schema=1,number=number,minutes=total,steps=steps)

    def publish(self, expected, reviewed_digest, *, allow_overrun=False):
        """Freeze only a checked preview, then fork a fresh editable revision."""
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            packet = self.build(expected,allow_overrun=allow_overrun)
            if digest(packet) != reviewed_digest:
                raise Conflict()
            lesson,number = self.check(expected)
            db.execute("""UPDATE lm_revision SET status='published',digest=?,packet_json=?
                          WHERE id=?""", (reviewed_digest,json.dumps(packet,ensure_ascii=False),expected.id))
            rid = new_id()
            db.execute("INSERT INTO lm_revision VALUES (?,?,?,'draft',0,NULL,NULL)", (rid,lesson,number+1))
            write_steps(db,rid,expected.steps,expected.selections)
            db.execute('''INSERT INTO lm_objective SELECT ?,target_id,required FROM lm_objective
                          WHERE revision_id=?''', (rid,expected.id))
        return expected.id

    def frozen(self, rid):
        row = self.db.execute("""SELECT packet_json,digest FROM lm_revision
                                 WHERE id=? AND status='published'""", (rid,)).fetchone()
        if not row or digest(data := json.loads(row[0])) != row[1]:
            raise ValueError('Missing or invalid published revision.')
        return data

    def start(self, course, rid):
        mid = new_id()
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('''SELECT 1 FROM lm_plan JOIN lm_revision USING(lesson_id)
                WHERE course_id=? AND id=?''', (course,rid)).fetchone():
                raise ValueError('Choose a revision from this course.')
            seconds = self.frozen(rid)['steps'][0]['minutes']*60
            db.execute("INSERT INTO lm_meeting VALUES (?,?,?,?,'running',1,?)",
                       (mid,course,rid,int(time.time()),seconds))
        return mid

    def record(self, mid, position, seconds, status, *, close=False):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("""SELECT s.minutes FROM lm_meeting m JOIN lm_step s USING(revision_id)
                WHERE m.id=? AND m.state<>'closed' AND s.position=?""", (mid,position)).fetchone()
            if not row or status not in ('paused','done','skipped'):
                raise ValueError('Invalid meeting or activity.')
            db.execute('''INSERT INTO lm_run VALUES (?,?,?,?) ON CONFLICT(meeting_id,position)
                          DO UPDATE SET seconds=excluded.seconds,status=excluded.status''',
                       (mid,position,seconds,status))
            remaining = max(0,row[0]*60-seconds) if status=='paused' else 0
            db.execute('UPDATE lm_meeting SET position=?,remaining_sec=?,state=? WHERE id=?',
                       (position,remaining,'closed' if close else 'paused',mid))

    def observe(self, mid, private, prompt=None, links=()):
        """Only a distinct, explicitly provided rewrite may enter the course queue."""
        if not private.strip():
            raise ValueError('Write an observation.')
        if prompt is not None:
            check_prompt(private, prompt)
        nid = new_id()
        with self.db as db:
            db.execute("""INSERT INTO lm_note VALUES (?,?,NULL,?,?,?)""",
                       (nid,mid,private,prompt,'queued' if prompt else 'private'))
            db.executemany('INSERT INTO lm_note_link VALUES (?,?)',[(nid,i) for i in links])
        return nid

    def promote(self, mid, nid, prompt, links=()):
        """Queue a separate teaching prompt, keeping the original note private."""
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("""SELECT private_text FROM lm_note
                WHERE id=? AND meeting_id=? AND status='private'""", (nid, mid)).fetchone()
            if not row:
                raise Conflict()
            check_prompt(row[0], prompt)
            db.executemany('''INSERT INTO lm_note_link VALUES (?,?)
                ON CONFLICT(note_id,resource_id) DO NOTHING''', [(nid,i) for i in links])
            db.execute("UPDATE lm_note SET public_prompt=?,status='queued' WHERE id=?",
                       (prompt.strip(), nid))

    def queue(self, course):
        return self.db.execute("""SELECT n.id,n.public_prompt FROM lm_note n JOIN lm_meeting m
            ON n.meeting_id=m.id WHERE m.course_id=? AND n.status='queued'
            ORDER BY m.starts_at,n.rowid""", (course,)).fetchall()

    def take(self, course, nid, expected, position):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            lesson,_ = self.check(expected)
            prompt = dict(self.queue(course)).get(nid)
            if not prompt or lesson not in dict(self.plan(course)):
                raise Conflict()
            rid = resource(db,'follow_up','local/queue',nid,prompt,None,nid)
            db.execute("INSERT INTO lm_selection VALUES (?,?,?,'prompt',?)",
                       (expected.id,position,rid,len(expected.selections)))
            db.execute('UPDATE lm_revision SET version=version+1 WHERE id=?',(expected.id,))
            db.execute("UPDATE lm_note SET status='used' WHERE id=?",(nid,))
            return self.draft(lesson)
