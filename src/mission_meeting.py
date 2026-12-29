"""Live meeting state for a frozen edition. Only whole active seconds go to SQLite."""
import time

from mission_catalog import content, resolve
from mission_lessons import Conflict, projection


CHECKPOINT = 15


class Meeting:
    def __init__(self, lessons, mid, *, start=False, clock=time.monotonic):
        self.db, self.id, self.clock = lessons.db, mid, clock
        self.lessons = lessons
        self.saved = self._snapshot()
        (self.revision, state, self.position, self.left), self.runs = self.saved
        if state == 'closed':
            raise ValueError('Meeting already closed.')
        self.packet = lessons.frozen(self.revision)
        self.steps = self.packet['steps']
        self.public = projection(self.packet, 'participant')['steps']
        self.anchor = None
        self.fraction = 0
        self.closed = False
        if start:
            self.resume()
        elif state == 'running':
            # A crash can leave a running flag. Never charge time between sessions.
            self.pause()

    def _snapshot(self):
        row = self.db.execute('''SELECT revision_id,state,position,remaining_sec
            FROM lm_meeting WHERE id=?''', (self.id,)).fetchone()
        if not row:
            raise ValueError('Meeting unavailable.')
        runs = {pos: (seconds, status) for pos, seconds, status in self.db.execute(
            'SELECT position,seconds,status FROM lm_run WHERE meeting_id=?', (self.id,))}
        return tuple(row), runs

    @property
    def running(self):
        return self.anchor is not None

    @property
    def scheduled(self):
        return self.saved[0][1]=='scheduled'

    @property
    def step(self):
        return self.steps[self.position-1]

    @property
    def current(self):
        return self.runs.get(self.position, (0, 'paused'))

    def _delta(self, now):
        return self.fraction + (max(0, now-self.anchor) if self.running else 0)

    def times(self):
        delta = int(self._delta(self.clock()))
        return self.current[0] + delta, max(0, self.left-delta)

    def _save(self, state, *, mark=None, target=None, repeat=False):
        """Commit both sides of a transition together. Never overwrite another console."""
        now = self.clock()
        delta = self._delta(now)
        seconds = self.current[0] + int(delta)
        left = max(0, self.left-int(delta))
        status = mark or ('running' if state == 'running' else 'paused')
        if mark in (None, 'paused') and not repeat and self.current[1] in ('done', 'skipped'):
            status = self.current[1]
        position = self.position
        updates = {position: (seconds, status)}
        if target is not None:
            if not 1 <= target <= len(self.steps) or target == position:
                raise ValueError('Invalid activity.')
            position = target
            spent, prior = self.runs.get(target, (0, 'paused'))
            if prior in ('done', 'skipped'):
                state, left = 'paused', 0
            else:
                left = max(0, self.steps[target-1]['minutes']*60 - spent)
                updates[target] = (spent, state)
        elif repeat:
            left = self.step['minutes']*60
        elif status in ('done', 'skipped'):
            left = 0
        with self.db as db:
            db.execute('BEGIN IMMEDIATE')
            if self._snapshot() != self.saved:
                raise Conflict('Meeting changed in another window.')
            db.executemany('''INSERT INTO lm_run VALUES (?,?,?,?) ON CONFLICT(meeting_id, position)
                DO UPDATE SET seconds=excluded.seconds,status=excluded.status''',
                [(self.id, p, sec, flag) for p,(sec,flag) in updates.items()])
            db.execute('UPDATE lm_meeting SET position=?,remaining_sec=?,state=? WHERE id=?',
                       (position, left, state, self.id))
        self.position, self.left = position, left
        self.runs = {**self.runs, **updates}
        self.saved = (self.revision, state, position, left), self.runs
        self.closed = state == 'closed'
        self.anchor = now if state == 'running' else None
        self.fraction = 0 if target or repeat else delta-int(delta)

    def checkpoint(self):
        if self.running and self._delta(self.clock()) >= CHECKPOINT:
            self._save('running')
            return True
        return False

    def pause(self):
        self._save('paused')

    def resume(self):
        self._save('running', repeat=self.current[1] in ('done', 'skipped'))

    def repeat(self):
        self._save('running', repeat=True)

    def go(self, target, mark='paused'):
        if mark not in ('paused', 'done', 'skipped'):
            raise ValueError('Invalid status.')
        self._save('running' if self.running else 'paused', mark=mark, target=target)

    def finish(self):
        self._save('closed', mark='skipped' if self.current[1]=='skipped' else 'done')

    def presentation(self):
        """Return only shared participant text, subject to current clearance."""
        step = self.step
        activity = resolve(self.db, step['activity'])
        if ((self.lessons.require_review and not activity.eligible) or activity.digest != step['digest'] or
                content(self.db, activity)[0] != step['title']):
            raise ValueError('Activity requires review.')
        for item in step['items']:
            if item['role'] != 'prompt':
                continue
            source = resolve(self.db, item['id'])
            if (source.kind in ('partner','key') or (self.lessons.require_review and not source.eligible) or
                    source.digest != item['digest'] or content(self.db, source) != (item['fr'],item['en'])):
                raise ValueError('Prompt requires review.')
        return self.public[self.position-1]
