"""Offline lesson revisions, publication, meetings and anonymous follow-up."""
from dataclasses import dataclass, replace
import json
import time
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mission_catalog import content, fold, resolve
from mission_pilot import ACTIVITIES, CHOICES, PAIR_PROMPT, classroom_text, live_cue, pair_template, pilot_ids
from mission_planning import ACTIVITIES as PLANNED, FREE, ORIGIN, RETELL, REVIEW, host_steps
from mission_topics import REVIEW_KINDS, discussion_text
from missions_source import digest, resource, resource_id
from missions_text import MISSIONS


# Earlier travel editions froze these two mission goals without their resource kind.
_TRAVEL_MISSIONS = {resource_id('mission', MISSIONS, key) for key in ('15.1', '15.4')}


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


@dataclass(frozen=True)
class Note:
    id: str
    meeting: str
    position: int | None
    text: str
    status: str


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


def projection(packet, audience, *, handout=False):
    """Build audience-specific documents before rendering. Never hand the renderer private notes."""
    # Legacy audience names are accepted, but neither public route can expose a live cue.
    audience = {'speaker':'participant','partner':'participant','teacher':'animator'}.get(audience,audience)
    roles = {'participant': {'prompt'},
             'animator': {'prompt','partner','key','reference','facilitator'}}[audience]
    if handout:
        roles.add('handout')
    def item(x):
        kind = x.get('kind') or ('mission' if x.get('id') in _TRAVEL_MISSIONS else None)
        fr,en = x['fr'],x['en']
        if x['role']=='partner':
            fr,en = live_cue(fr,en)
        return dict(role=x['role'], kind=kind, fr=fr, en=en)

    return dict(audience=audience, number=packet['number'], minutes=packet['minutes'],
                steps=[dict(title=s['title'], title_en=s.get('title_en'), minutes=s['minutes'],
                            prompt=classroom_text(s['prompt']),support=classroom_text(s['support']),
                            items=[item(x) for x in s['items'] if x['role'] in roles and
                                   (audience=='animator' or x.get('kind') not in ('partner','key'))])
                       for s in packet['steps']])


class Lessons:
    def __init__(self, db, *, require_review=True):
        self.db = db
        self.require_review = require_review
        self.note_positions = any(row[1]=='position' for row in db.execute('PRAGMA table_info(lm_note)'))
        db.execute('PRAGMA foreign_keys=ON')
        if not db.execute('PRAGMA foreign_keys').fetchone()[0]:
            raise ValueError('Enable foreign keys before opening a lesson.')

    def create(self, title, course=None, zone='America/Denver', sample=True, minutes=90,
               course_title='Conversation', *, proposal=None, hosted=True, free=True):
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
            theme = proposal.review.context.id if proposal else ids['next-year']
            db.execute('INSERT INTO lm_lesson VALUES (?,?,?,?)', (lesson,theme,title,minutes))
            db.execute('''INSERT INTO lm_plan SELECT ?,coalesce(max(position),0)+1,?
                          FROM lm_plan WHERE course_id=?''', (course,lesson,course))
            db.execute("INSERT INTO lm_revision VALUES (?,?,1,'draft',0,NULL,NULL)", (rid,lesson))
            if proposal:
                write_steps(db,rid,*proposal.materialize(db,minutes))
            else:
                steps = [Step(ids[key],m,fr,en) for key,m,_,_,fr,en,_ in ACTIVITIES] if sample else []
                choices = [Selection(n,ids[code],role,i) for i,(n,code,role) in enumerate(CHOICES)] if sample else []
                if hosted:
                    steps,choices = host_steps(db,steps,choices,minutes,free)
                write_steps(db,rid,steps,choices)
            if sample and not proposal:
                db.execute('''INSERT INTO lm_objective SELECT ?,id,1 FROM lm_target
                              WHERE resource_id=?''', (rid,ids['condition']))
        return course, lesson

    def add_host_steps(self,draft,free):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            lesson,_ = self.check(draft)
            minutes, = db.execute('SELECT minutes FROM lm_lesson WHERE id=?',(lesson,)).fetchone()
            steps,picks = host_steps(db,draft.steps,draft.selections,minutes,free)
            write_steps(db,draft.id,steps,picks)
            db.execute('UPDATE lm_revision SET version=version+1 WHERE id=?',(draft.id,))
            return self.draft(lesson)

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
        steps = tuple(Step(a,m,classroom_text(fr),classroom_text(en),notes)
                      for a,m,fr,en,notes in self.db.execute('''SELECT activity_id,minutes,prompt,prompt_en,notes
            FROM lm_step WHERE revision_id=? ORDER BY position''', (rid,)))
        selections = tuple(Selection(*r) for r in self.db.execute('''SELECT position,resource_id,role,rank
            FROM lm_selection WHERE revision_id=? ORDER BY position,rank,resource_id''', (rid,)))
        # Keep the original pair template's number in sync after replacing its mission.
        # Leave customized instructions and earlier published editions alone.
        pair = resource_id('activity',ORIGIN,'round')
        if any(s.activity_id==pair for s in steps):
            codes = {}
            for pos,key in self.db.execute("""SELECT s.position,r.source_key FROM lm_selection s
                JOIN lm_resource r ON r.id=s.resource_id WHERE revision_id=? AND role='prompt'
                AND r.kind='mission' ORDER BY s.rank,s.resource_id""",(rid,)):
                codes.setdefault(pos,'  ·  '+key)
            fr,en = map(classroom_text,PAIR_PROMPT)
            steps = tuple(replace(s,prompt=fr+codes.get(n,''),prompt_en=en+codes.get(n,''))
                          if s.activity_id==pair and pair_template(s.prompt,fr) and pair_template(s.prompt_en,en)
                          else s for n,s in enumerate(steps,1))
        if any(s.activity_id==FREE for s in steps):
            extra = self.free_questions(lesson,rid,steps)
            fr,en = PLANNED['free'][2]
            steps = tuple(replace(s,prompt=s.prompt+extra,prompt_en=s.prompt_en+extra)
                          if s.activity_id==FREE and (s.prompt,s.prompt_en)==(fr,en) else s for s in steps)
        return Draft(rid,version,steps,selections)

    def free_questions(self,lesson,rid,steps):
        theme, = self.db.execute('''SELECT r.source_key FROM lm_lesson l
            JOIN lm_resource r ON r.id=l.theme_id WHERE l.id=?''',(lesson,)).fetchone()
        if theme=='next-year' and not any(s.activity_id==RETELL for s in steps):
            # Manual agendas share the pilot's storage default, even outside the travel lesson.
            context = self.db.execute('''SELECT r.source_key FROM lm_selection s
                JOIN lm_mission m ON m.resource_id=s.resource_id JOIN lm_resource r ON r.id=m.context_id
                WHERE s.revision_id=? ORDER BY s.position,s.rank LIMIT 1''',(rid,)).fetchone()
            theme = context[0] if context else 'general'
        return discussion_text(theme)

    def check(self, expected):
        row = self.db.execute("""SELECT lesson_id,number FROM lm_revision
            WHERE id=? AND version=? AND status='draft'""", (expected.id,expected.version)).fetchone()
        if not row:
            raise Conflict()
        return row

    def save_draft(self, expected_revision, steps, selections, *, cue=None):
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            lesson,_ = self.check(expected_revision)
            if cue is not None:
                position,previous,text = cue
                selections = list(selections)
                if previous:
                    selections.remove(previous)
                if text:
                    # Keep the existing private role in SQLite. Never change a resource
                    # shared with an older edition or another activity.
                    rid = resource(db,'partner','local/live-cues',new_id(),text,None,text)
                    selections.append(Selection(position,rid,'partner',previous.rank if previous else len(selections)))
            self.replace_steps(expected_revision,steps,selections)
            return self.draft(lesson)

    def replace_steps(self,expected,steps,selections):
        """Save a whole agenda inside the caller's draft transaction."""
        changed = self.db.execute("""UPDATE lm_revision SET version=version+1
            WHERE id=? AND status='draft' AND version=?""",(expected.id,expected.version))
        if not changed.rowcount:
            raise Conflict()
        write_steps(self.db,expected.id,steps,selections)

    def build(self, expected, *, allow_overrun=False, for_review=False):
        """The private review preview may contain pending text. Publication always rebuilds it."""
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
                picks = [p for p in draft.selections if p.position==n]
                steps.append(self.activity_content(step,picks,for_review=for_review))
            except ValueError as exc:
                raise ValueError(f'{n} · {exc}') from exc
        return dict(schema=1,number=number,minutes=total,steps=steps)

    def activity_content(self, step, picks, *, for_review=False, preview_template=None):
        """Use the same wording for one private preview and for a published lesson."""
        if for_review and preview_template:
            # Planner templates are installed only on first use. Preview is read-only.
            (title,title_en),_,_,(cue,cue_en) = PLANNED[preview_template]
            signature = None
        else:
            activity = resolve(self.db,step.activity_id)
            if activity.kind!='activity' or (self.require_review and not for_review and not activity.eligible):
                raise ValueError(activity.key)
            title,_ = content(self.db,activity)
            signature = activity.digest
            cue, = self.db.execute('SELECT finish FROM lm_activity WHERE resource_id=?',
                                   (activity.id,)).fetchone()
            planned = activity.origin==ORIGIN
            cue_en = PLANNED[activity.key][3][1] if planned else ''
            title_en = activity.en if planned else None
        items = []
        for pick in picks:
            r = resolve(self.db,pick.resource_id)
            if ((self.require_review and not for_review and not r.eligible)
                    or (r.kind in ('partner','key') and pick.role != r.kind)):
                raise ValueError(f'{r.key} · {r.fr}')
            fr,en = content(self.db,r)
            role = pick.role
            if step.activity_id==REVIEW and role=='prompt' and r.kind in REVIEW_KINDS:
                role = 'handout'
            items.append(dict(id=r.id,digest=r.digest,kind=r.kind,role=role,fr=fr,en=en))
        items.append(dict(role='facilitator',fr=cue,en=cue_en))
        result = dict(title=title,activity=step.activity_id,digest=signature,
                      minutes=step.minutes,prompt=step.prompt,support=step.prompt_en,items=items)
        if title_en is not None:
            result['title_en'] = title_en
        return result

    def publish(self, expected, reviewed_digest, *, allow_overrun=False, reviewed=()):
        """Freeze only a checked preview, then fork a fresh editable revision."""
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            included = {s.activity_id for s in expected.steps} | {p.resource_id for p in expected.selections}
            for original in reviewed if self.require_review else ():
                if original.id not in included or resolve(db,original.id)!=original:
                    raise Conflict()
                if not original.eligible:
                    content(db,original)
                    db.execute("UPDATE lm_resource SET state='approved',release_ok=1 WHERE id=?",(original.id,))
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

    def start(self, course, rid, *, details=None, scheduled=False):
        if details and not self.note_positions:
            raise ValueError('Upgrade the trial journal with import_atlas.py --journal-only.')
        mid = new_id()
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('''SELECT 1 FROM lm_plan JOIN lm_revision USING(lesson_id)
                WHERE course_id=? AND id=?''', (course,rid)).fetchone():
                raise ValueError('Choose a revision from this course.')
            seconds = self.frozen(rid)['steps'][0]['minutes']*60
            if scheduled and not details:
                raise ValueError('Set the meeting date, time, duration and location.')
            db.execute("INSERT INTO lm_meeting VALUES (?,?,?,?,?,1,?)",
                       (mid,course,rid,details.starts_at if details else int(time.time()),
                        'scheduled' if scheduled else 'running',seconds))
            if details:
                db.execute("INSERT INTO lm_meeting_details VALUES (?,?,?,?)",
                           (mid,details.minutes,details.location,details.zone))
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

    def notes(self, mid):
        column = 'position' if self.note_positions else 'NULL'
        return [Note(*row) for row in self.db.execute(f'''SELECT id,meeting_id,{column},private_text,status
            FROM lm_note WHERE meeting_id=? ORDER BY rowid DESC''',(mid,))]

    def change_note(self, expected, text=None, *, position=None):
        """Edit the private observation, or delete it and any still-queued rewrite."""
        if not self.note_positions:
            raise ValueError('Upgrade the trial journal with import_atlas.py --journal-only.')
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if expected not in self.notes(expected.meeting):
                raise Conflict()
            if text is None:
                db.execute('DELETE FROM lm_note_link WHERE note_id=?',(expected.id,))
                db.execute('DELETE FROM lm_note WHERE id=?',(expected.id,))
            else:
                if not text.strip():
                    raise ValueError('Write an observation.')
                db.execute('UPDATE lm_note SET private_text=?,position=? WHERE id=?',
                           (text.strip(),position if position is not None else expected.position,expected.id))

    def observe(self, mid, private, prompt=None, links=(), *, position=None):
        """Only a distinct, explicitly provided rewrite may enter the course queue."""
        if not private.strip():
            raise ValueError('Write an observation.')
        if not self.note_positions:
            raise ValueError('Upgrade the trial journal with import_atlas.py --journal-only.')
        if prompt is not None:
            check_prompt(private, prompt)
        nid = new_id()
        with self.db as db:
            db.execute("""INSERT INTO lm_note(id,meeting_id,private_text,public_prompt,status,position)
                          VALUES (?,?,?,?,?,coalesce(?,(SELECT position FROM lm_meeting WHERE id=?)))""",
                       (nid,mid,private,prompt,'queued' if prompt else 'private',position,mid))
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
