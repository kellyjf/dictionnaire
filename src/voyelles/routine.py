"""Daily practice planner and local activity history."""
from datetime import date, timedelta
import time
from uuid import uuid4

from .help import bind_help
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QGridLayout, QHBoxLayout,
                             QLabel, QPushButton, QVBoxLayout, QWidget)

from .connected import ConnectedDialog, PHRASES
from .pack import PackBrowser
from .rhythm import RhythmDialog
from .voicing import VoicingDialog

SKIP_ACTIVITY = QDialog.Accepted + 1

# Relative minutes in a twenty-minute session.
ACTIVITIES = {
    'warm': ('Vowel warm-up', 2),
    'pairs': ('Adaptive minimal pairs', 4),
    'consonants': ('Consonant practice', 3),
    'connected': ('Connected speech', 3),
    'shadow': ('Sentence shadowing', 5),
    'weak': ('Weak-spot review', 3),
}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS routine_settings(
            id INTEGER PRIMARY KEY, minutes INTEGER, activities TEXT);
        CREATE TABLE IF NOT EXISTS routine_log(
            session TEXT, activity TEXT, day TEXT, seconds INTEGER,
            hits INTEGER, answers INTEGER, PRIMARY KEY(session,activity));
        CREATE INDEX IF NOT EXISTS routine_days ON routine_log(day);
    """)


def allocate(minutes, selected):
    weights = {k:w for k, (_, w) in ACTIVITIES.items() if k in selected}
    total = sum(weights.values())
    result = {}
    elapsed = cumulative = 0
    for key, weight in weights.items():
        cumulative += weight
        end = round(minutes*60*cumulative/total)
        result[key] = end-elapsed
        elapsed = end
    return result


def clock(seconds):
    return f'{seconds//60}:{seconds%60:02d}'


def weekly(db, today):
    days = dict(db.execute('SELECT day,sum(seconds) FROM routine_log GROUP BY day'))
    cursor = today if today.isoformat() in days else today-timedelta(days=1)
    streak = 0
    while cursor.isoformat() in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak, [days.get((today-timedelta(days=i)).isoformat(), 0) for i in range(6,-1,-1)]


class Dashboard(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setObjectName('feedback')
        layout.addWidget(self.summary)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.days = []
        for _ in range(7):
            label = QLabel()
            label.setAlignment(Qt.AlignCenter)
            row.addWidget(label)
            self.days.append(label)
        self.details = QLabel()
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        layout.addStretch()

    def refresh(self):
        today = date.today()
        streak, week = weekly(self.db, today)
        self.summary.setText(f'Daily routine   ·   {streak} day streak   ·   Last 7 days   {clock(sum(week))} min:sec')
        for i, (label, seconds) in enumerate(zip(self.days, week)):
            day = today-timedelta(days=6-i)
            label.setText(day.strftime('%a %d')+'\n'+(clock(seconds) if seconds else '—'))
            color = '#cfece5' if seconds else '#edf1f2'
            label.setStyleSheet(f'background: {color}; padding: 12px 3px; border-radius: 6px')
        lines = []
        for key, seconds, hits, answers in self.db.execute("""
                SELECT activity,sum(seconds),sum(hits),sum(answers) FROM routine_log
                WHERE day BETWEEN ? AND ? GROUP BY activity ORDER BY sum(seconds) DESC""",
                ((today-timedelta(days=6)).isoformat(),today.isoformat())):
            score = f'   ·   {hits}/{answers} correct' if answers else '   ·   unscored'
            name = 'Listening workout' if key == 'listening' else ACTIVITIES[key][0]
            lines.append(f'{name}   {clock(seconds)}{score}')
        if not lines:
            lines.append('Choose Daily routine in Practice to begin tracking activities.')
        lines.append('')
        lines.append('Repeated vowel confusions · last 30 days across drills and workouts')
        misses = list(self.db.execute("""SELECT skill,target,heard,count(*) FROM vowel_attempts
            WHERE target<>heard AND day>=? GROUP BY skill,target,heard HAVING count(*)>=2
            ORDER BY count(*) DESC LIMIT 5""", ((today-timedelta(days=29)).isoformat(),)))
        lines.extend(f'{skill}   /{target}/ → /{heard}/   ×{n}' for skill,target,heard,n in misses)
        if not misses:
            lines.append('No repeated confusions recorded.')
        self.details.setText('\n'.join(lines))


class Routine(QDialog):
    def __init__(self, lab, game_type):
        super().__init__(lab)
        self.lab = lab
        self.game_type = game_type
        bind_help(self, 'daily')
        self.setWindowTitle('Daily routine · Voyelles')
        self.setMinimumWidth(545)
        self.session = uuid4().hex
        self.running = False
        self.in_lab = False
        self.index = 0
        self.completed = {}
        self.fallback = False
        self.skipped = 0
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        top.addWidget(QLabel('Practice time'))
        self.minutes = QComboBox()
        for n in (10,20,30):
            self.minutes.addItem(f'{n} minutes', n)
        top.addWidget(self.minutes)
        top.addStretch()
        self.today = QLabel()
        top.addWidget(self.today)
        self.refresh()
        stored = lab.db.execute('SELECT minutes,activities FROM routine_settings WHERE id=1').fetchone()
        self.minutes.setCurrentIndex(self.minutes.findData(stored[0] if stored else 20))
        selected = stored[1].split(',') if stored else ACTIVITIES
        grid = QGridLayout()
        layout.addLayout(grid)
        self.checks, self.targets, self.results = {}, {}, {}
        for row, (key,(name,_)) in enumerate(ACTIVITIES.items()):
            box = self.checks[key] = QCheckBox(name)
            box.setChecked(key in selected)
            self.targets[key] = QLabel()
            self.results[key] = QLabel()
            grid.addWidget(box,row,0)
            grid.addWidget(self.targets[key],row,1)
            grid.addWidget(self.results[key],row,2)
            box.toggled.connect(self.preview)
        self.minutes.currentIndexChanged.connect(self.preview)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName('feedback')
        layout.addWidget(self.note)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.go = QPushButton('Start routine')
        self.go.setObjectName('primary')
        self.go.clicked.connect(self.launch)
        self.skip = QPushButton('Skip activity')
        self.skip.clicked.connect(self.skip_activity)
        self.skip.hide()
        self.close_button = QPushButton('Close')
        self.close_button.clicked.connect(self.reject)
        for button in (self.go,self.skip,self.close_button):
            buttons.addWidget(button)
        self.preview()

    def refresh(self):
        streak, week = weekly(self.lab.db, date.today())
        self.today.setText(f'{streak} day streak   ·   Today {clock(week[-1])}')

    def preview(self):
        self.plan = allocate(self.minutes.currentData(), [k for k,b in self.checks.items() if b.isChecked()])
        for key, label in self.targets.items():
            label.setText(clock(self.plan[key]) if key in self.plan else '—')
        self.go.setEnabled(bool(self.plan))
        self.note.setText('Times are guides. Finish each activity when ready. No recording is cut short.'
                          if self.plan else 'Select at least one activity.')

    def launch(self):
        if not self.running:
            if not self.lab.write_profile([('INSERT OR REPLACE INTO routine_settings VALUES(1,?,?)',
                                            (self.minutes.currentData(), ','.join(self.plan)))]):
                self.note.setText('Could not save settings. Check your local profile.')
                return
            self.running = True
            for widget in (*self.checks.values(), self.minutes):
                widget.setEnabled(False)
            self.skip.show()
            self.close_button.setText('End routine')
        self.key = list(self.plan)[self.index]
        key = self.key
        self.started = time.monotonic()
        child = None
        if key == 'warm':
            child = self.game_type(self.lab)
        elif key == 'pairs':
            browser = PackBrowser(self.lab)
            if browser.groups:
                child = browser
            else:
                self.fallback = True
                browser.deleteLater()
        elif key == 'consonants':
            child = VoicingDialog(self.lab)
            child.tabs.setCurrentIndex(date.today().toordinal()%child.tabs.count())
        elif key == 'connected':
            child = ConnectedDialog(self.lab)
            child.topic.setCurrentIndex(date.today().toordinal()%2)
            child.mode.setCurrentIndex(1)
        elif key == 'shadow':
            child = RhythmDialog(self.lab)
            child.text.setText(getattr(self, 'phrase', PHRASES[date.today().toordinal()%len(PHRASES)].text))
        if child is None:
            self.in_lab = True
            self.hide()
            self.lab.budget_label.show()
            self.lab.toggle_workout(weak=True, listen_only=key=='pairs')
            if key == 'pairs':
                self.checks[key].setText('Listening workout')
            self.clock.start(1000)
            self.tick()
            return
        header = QHBoxLayout()
        self.remaining = QLabel()
        header.addWidget(self.remaining,1)
        child.close_button.hide()
        skip = QPushButton('Skip activity')
        skip.setAutoDefault(False)
        skip.clicked.connect(lambda: child.done(SKIP_ACTIVITY))
        header.addWidget(skip)
        done = QPushButton('Finish activity')
        done.setAutoDefault(False)
        done.clicked.connect(child.accept)
        header.addWidget(done)
        hint = QLabel('Finish saves time. Skip or close adds no time. Answered questions stay scored.')
        hint.setWordWrap(True)
        child.layout().insertWidget(0,hint)
        child.layout().insertLayout(0,header)
        self.started = time.monotonic()
        self.clock.start(1000)
        self.tick()
        if key == 'pairs':
            child.begin(False)
            child.end.hide()
        result = child.exec_()
        self.clock.stop()
        if key == 'connected':
            self.phrase = child.current.text
        answers = getattr(child, 'routine_answers', [])
        child.deleteLater()
        if result == QDialog.Accepted:
            self.complete(sum(answers),len(answers))
        elif result == SKIP_ACTIVITY:
            self.skip_activity()
        else:
            self.note.setText('No activity logged. Reopen it and choose Finish activity, or skip it.')
            self.go.setText('Resume activity')

    def tick(self):
        left = max(0, self.plan[self.key]-int(time.monotonic()-self.started))
        label = clock(left) if left else 'Time reached'
        if self.in_lab:
            name = 'Listening workout · vocabulary pack unavailable' if self.key == 'pairs' else ACTIVITIES[self.key][0]
            self.lab.budget_label.setText(f'{name}   ·   {label}   ·   Skip adds no time. Answers stay scored.')
        else:
            self.remaining.setText(f'{ACTIVITIES[self.key][0]}   ·   {label}')

    def returned(self, scores, *, skip=False):
        self.clock.stop()
        self.in_lab = False
        self.lab.budget_label.hide()
        self.open()
        if skip:
            self.skip_activity()
        elif scores:
            self.complete(sum(hit for _,hit in scores),len(scores))
        else:
            self.note.setText('No answers scored. Retry or skip this activity.')
            self.go.setText('Retry activity')

    def complete(self, hits, answers):
        elapsed = max(1,round(time.monotonic()-self.started))
        activity = 'listening' if self.key == 'pairs' and self.fallback else self.key
        saved = self.lab.write_profile([('INSERT INTO routine_log VALUES(?,?,?,?,?,?)',
            (self.session,activity,date.today().isoformat(),elapsed,hits,answers))])
        self.completed[self.key] = (elapsed,hits,answers)
        score = f'{hits}/{answers}' if answers else 'Practice'
        self.results[self.key].setText(f'{clock(elapsed)}   ·   {score}' + ('' if saved else ' · Unsaved'))
        self.refresh()
        self.advance()

    def skip_activity(self):
        self.results[list(self.plan)[self.index]].setText('Skipped')
        self.skipped += 1
        self.advance()

    def advance(self):
        self.index += 1
        if self.index == len(self.plan):
            self.summary()
        else:
            key = list(self.plan)[self.index]
            self.go.setText('Start '+ACTIVITIES[key][0].lower())
            self.note.setText(f'Next   ·   {ACTIVITIES[key][0]}   ·   {clock(self.plan[key])}')

    def summary(self):
        elapsed = sum(t for t,_,_ in self.completed.values())
        hits = sum(h for _,h,_ in self.completed.values())
        answers = sum(n for _,_,n in self.completed.values())
        self.note.setText(f'{len(self.completed)} of {len(self.plan)} activities completed   ·   {clock(elapsed)} practiced'
                          + (f'   ·   {hits}/{answers} scored answers correct' if answers else '')
                          + (f'   ·   {self.skipped} skipped' if self.skipped else ''))
        self.go.hide()
        self.skip.hide()
        self.close_button.setText('Close')
        self.running = False

    def reject(self):
        if self.running:
            self.summary()
        else:
            super().reject()
