"""Portable, read-only minimal-pair practice. No dictionary imports."""
from contextlib import closing
from pathlib import Path
import random
import sqlite3
from typing import NamedTuple

from .help import bind_help
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QPushButton, QVBoxLayout, QWidget)

from . import devices, listening


class Word(NamedTuple):
    word: str
    ipa: str
    pos: str
    level: str
    rank: int
    english: str
    example: str


def read_pack(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if (db.execute('PRAGMA application_id').fetchone()[0] != 0x564F5950 or
                db.execute('PRAGMA user_version').fetchone()[0] != 1):
            raise ValueError('Choose a Voyelles pronunciation pack.')
        words = {i: Word(*row) for i, *row in db.execute(
            'SELECT id,word,ipa,pos,level,rank,english,example FROM words')}
        groups = [(kind, contrast, [words[i] for i in ids if i is not None])
                  for kind, contrast, *ids in db.execute('SELECT kind,contrast,a,b,c FROM exercises')]
    if not groups or any(len(group) not in (2, 3) for _, _, group in groups):
        raise ValueError('No usable exercises.')
    return sorted(groups, key=lambda item: max(w.rank or 10**9 for w in item[2]))


def pack_paths(db):
    profile = db.execute('PRAGMA database_list').fetchone()[2]
    saved = db.execute('SELECT path FROM vocabulary_pack WHERE id=1').fetchone()
    root = Path(__file__).resolve().parent.parent
    for path in (Path(saved[0]) if saved else None,
                 Path(profile).with_name('pronunciation_pack.db') if profile else None,
                 root/'data/pronunciation_pack.db',
                 root.parent/'data/pronunciation_pack.db' if root.name == 'src' else None):
        if path and path.is_file():
            yield path


class PackBrowser(QDialog):
    def __init__(self, lab):
        super().__init__(lab)
        self.routine_answers = []
        bind_help(self, 'pairs')
        self.setWindowTitle('Minimal pairs · Voyelles')
        self.resize(890, 580)
        self.groups = self.matches = []
        self.session = []
        self.hits = self.total = 0
        self.mic = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.capture)
        self.lab = lab
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.load = QPushButton('Open pack…')
        self.load.clicked.connect(self.choose)
        top.addWidget(self.load)
        self.count = QLabel()
        top.addWidget(self.count)
        top.addStretch()
        self.score = QLabel()
        top.addWidget(self.score)
        self.controls = QWidget()
        layout.addWidget(self.controls, 1)
        content = QVBoxLayout(self.controls)
        content.setContentsMargins(0, 0, 0, 0)
        filters = QHBoxLayout()
        content.addLayout(filters)
        actions = QHBoxLayout()
        content.addLayout(actions)
        self.assess = QPushButton('Listening assessment · 30')
        self.assess.clicked.connect(lambda: self.begin(True))
        self.review = QPushButton('Adaptive review · 10')
        self.review.clicked.connect(lambda: self.begin(False))
        self.end = QPushButton('End session')
        self.end.clicked.connect(self.finish_session)
        self.end.hide()
        for button in (self.assess, self.review, self.end):
            actions.addWidget(button)
        self.progress = QLabel()
        actions.addWidget(self.progress, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Find a word')
        self.search.textChanged.connect(self.filter)
        filters.addWidget(self.search, 1)
        self.kind, self.contrast, self.level, self.frequency, self.pos = [QComboBox() for _ in range(5)]
        for box in (self.kind, self.contrast, self.level, self.frequency, self.pos):
            filters.addWidget(box)
        self.level.addItem('All CECR')
        for level in ('A1','A2','B1','B2','C1','C2'):
            self.level.addItem('Up to '+level, level)
        self.frequency.addItem('All ranks')
        for n in (500, 1000, 2500, 5000, 10000, 20000):
            self.frequency.addItem(f'Top {n:,}', n)
        self.kind.currentIndexChanged.connect(self.contrasts)
        for box in (self.contrast, self.level, self.frequency, self.pos):
            box.currentIndexChanged.connect(self.filter)
        body = QHBoxLayout()
        content.addLayout(body, 1)
        self.rows = QListWidget()
        self.rows.setUniformItemSizes(True)
        self.rows.currentRowChanged.connect(self.select)
        body.addWidget(self.rows, 2)
        practice = QVBoxLayout()
        body.addLayout(practice, 3)
        self.activity = QComboBox()
        self.activity.addItems(['Identify the word', 'Listen and repeat'])
        self.activity.currentIndexChanged.connect(lambda: self.select(self.rows.currentRow()))
        practice.addWidget(self.activity)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        self.note.setObjectName('feedback')
        practice.addWidget(self.note)
        self.listen = QPushButton('▶ Hear target')
        self.listen.clicked.connect(self.hear)
        practice.addWidget(self.listen)
        self.buttons = []
        self.details = []
        for i in range(3):
            button = QPushButton()
            button.clicked.connect(lambda _, index=i: self.answer(index))
            practice.addWidget(button)
            self.buttons.append(button)
            label = QLabel()
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            practice.addWidget(label)
            self.details.append(label)
        self.shadow = QPushButton('Practice target sentence…')
        self.shadow.clicked.connect(lambda: self.lab.open_rhythm(sentence=self.words[self.target].example))
        self.shadow.hide()
        practice.addWidget(self.shadow)
        practice.addStretch()
        self.record = QPushButton('Record 3 s')
        self.record.clicked.connect(self.start)
        self.replay = QPushButton('Replay me')
        self.replay.clicked.connect(lambda: self.lab.play_pcm(self.fmt, bytes(self.audio)))
        practice.addWidget(self.record)
        practice.addWidget(self.replay)
        self.next = QPushButton('Next exercise')
        self.next.clicked.connect(self.advance)
        practice.addWidget(self.next)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.setTextFormat(Qt.PlainText)
        layout.addWidget(self.message)
        self.close_button = close = QPushButton('Close')
        close.clicked.connect(self.reject)
        layout.addWidget(close, alignment=Qt.AlignRight)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.controls.setEnabled(False)
        self.message.setText('Open pronunciation_pack.db to practice. Your other exercises work without a pack.')
        for path in pack_paths(lab.db):
            if self.load_pack(path):
                break

    def choose(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Open pronunciation pack', '', 'SQLite (*.db *.sqlite)')
        if filename and self.load_pack(Path(filename)):
            self.lab.write_profile([('INSERT OR REPLACE INTO vocabulary_pack VALUES(1,?)', (filename,))])

    def load_pack(self, path):
        try:
            groups = read_pack(path)
        except (OSError, sqlite3.Error, KeyError, ValueError, TypeError):
            self.message.setText('Could not read this pack. Choose a valid Voyelles pronunciation pack.')
            return False
        self.groups = groups
        self.controls.setEnabled(True)
        self.hits = self.total = 0
        self.score.clear()
        self.fill(self.kind, 'All sounds', {k for k, _, _ in groups})
        self.fill(self.pos, 'Any part of speech', {w.pos for _, _, group in groups for w in group})
        self.search.clear()
        self.contrasts()
        self.message.setText(f'{path.name}   ·   Levels and ranks apply to every word. Part of speech matches any member.')
        return True

    @staticmethod
    def fill(box, label, values):
        box.blockSignals(True)
        box.clear()
        box.addItem(label)
        for value in sorted(values):
            box.addItem(value, value)
        box.blockSignals(False)

    def contrasts(self):
        kind = self.kind.currentData()
        self.fill(self.contrast, 'All contrasts', {c for k,c,_ in self.groups if not kind or k == kind})
        self.filter()

    def filter(self):
        kind, contrast, level, rank, pos = (box.currentData() for box in
                                           (self.kind,self.contrast,self.level,self.frequency,self.pos))
        query = self.search.text().strip().casefold()
        self.filtered = [(k,c,group) for k,c,group in self.groups
                        if (not kind or kind == k) and (not contrast or contrast == c)
                        and (not level or all(w.level and w.level <= level for w in group))
                        and (not rank or all(w.rank and w.rank <= rank for w in group))
                        and (not pos or any(w.pos == pos for w in group))
                        and (not query or any(query in w.word.casefold() for w in group))]
        self.matches = [g for _,_,g in self.filtered]
        self.assess.setEnabled(bool(self.matches))
        self.review.setEnabled(bool(self.matches))
        self.count.setText(f'{len(self.matches):,} of {len(self.groups):,} exercises')
        self.rows.blockSignals(True)
        self.rows.clear()
        self.rows.addItems(['   /   '.join(w.word for w in group) for group in self.matches])
        self.rows.blockSignals(False)
        if self.matches:
            self.rows.setCurrentRow(0)
        else:
            self.select(-1)

    def begin(self, assessment):
        self.session = listening.plan(self.lab.db, self.filtered, assessment)
        if not self.session:
            self.message.setText('No new or due targets. Try a broader filter or come back tomorrow.')
            return
        self.activity.setCurrentIndex(0)
        self.hits = self.total = 0
        self.score.clear()
        self.session_name = 'Assessment' if assessment else 'Review'
        self.index = 0
        self.results = []
        self.by_kind = {}
        self.skipped = 0
        for widget in (self.search, self.kind, self.contrast, self.level, self.frequency,
                       self.pos, self.load, self.activity, self.rows):
            widget.setEnabled(False)
        self.assess.hide()
        self.review.hide()
        self.end.show()
        self.message.setText('Replay as needed. Skip unclear prompts without affecting your score.')
        self.present()

    def present(self):
        row, target = self.session[self.index]
        self.rows.blockSignals(True)
        self.rows.setCurrentRow(row)
        self.rows.blockSignals(False)
        self.select(row)
        self.target = target
        self.progress.setText(f'{self.session_name}   ·   {self.index+1} of {len(self.session)}')
        self.next.setText('Skip')
        self.hear()

    def finish_session(self):
        self.lab.stop_playback()
        hits = sum(hit for _, hit in self.results)
        missed = {}
        for contrast, hit in self.results:
            if not hit:
                missed[contrast] = missed.get(contrast, 0)+1
        focus = sorted(missed, key=missed.get, reverse=True)[:3]
        summary = f'{self.session_name}   ·   {hits}/{len(self.results)} correct' if self.results else 'No scored answers'
        summary += f'   ·   {self.skipped} skipped'
        if focus:
            summary += '   ·   Missed contrasts   ' + ', '.join(focus)
            summary += '   ·   Choose Adaptive review to practice.'
        self.session = []
        for widget in (self.search, self.kind, self.contrast, self.level, self.frequency,
                       self.pos, self.load, self.activity, self.rows):
            widget.setEnabled(True)
        self.assess.show()
        self.review.show()
        self.end.hide()
        self.progress.clear()
        self.next.setText('Next exercise')
        self.select(self.rows.currentRow())
        if self.by_kind:
            summary += '\n' + '     ·     '.join(f'{kind} {hits}/{total}'
                                                for kind,(hits,total) in sorted(self.by_kind.items()))
        self.message.setText(summary)

    def select(self, row):
        self.lab.stop_playback()
        self.words = self.matches[row] if row >= 0 else []
        self.target = random.randrange(len(self.words)) if self.words else None
        self.quiz = self.activity.currentIndex() == 0
        self.shadow.hide()
        self.answered = False
        self.audio = bytearray()
        self.listen.setText('▶ Hear target')
        self.listen.setEnabled(bool(self.words))
        self.next.setEnabled(bool(self.words))
        if not self.words:
            self.note.setText('No matches. Try a broader filter.')
        elif self.quiz:
            self.note.setText('Play the target, then choose the word you heard.')
        else:
            self.note.setText(f'Target   {self.words[self.target].word}   ·   Record yourself to compare.')
        for i, (button, label) in enumerate(zip(self.buttons, self.details)):
            button.setVisible(i < len(self.words))
            label.setVisible(False)
            if i < len(self.words):
                button.setText(self.words[i].word)
                button.setEnabled(not self.quiz)
        self.record.setVisible(not self.quiz and bool(self.words))
        self.replay.setVisible(not self.quiz and bool(self.words))
        self.replay.setEnabled(False)
        if not self.quiz and self.words:
            self.reveal()

    def reveal(self):
        self.shadow.setVisible(bool(self.words[self.target].example))
        for i, word in enumerate(self.words):
            self.buttons[i].setText(f'▶ {word.word}    /{word.ipa}/')
            self.details[i].setText(f'{word.pos}  ·  {word.level or "—"}  ·  Rank {word.rank or "—"}  ·  '
                                    f'{word.english or ""}\n{word.example or ""}')
            self.details[i].show()

    def no_voice(self):
        self.note.setText('Voice unavailable. Check the French voice in Settings, then retry or skip this exercise.')
        if self.quiz and not self.answered:
            for button in self.buttons:
                button.setEnabled(False)

    def hear(self):
        quiz = self.quiz and not self.answered
        if quiz:
            for button in self.buttons:
                button.setEnabled(False)

        def report(ok):
            self.listen.setText('▶ Replay target' if ok else '▶ Retry target')
            if not ok:
                self.no_voice()
                return
            for button in self.buttons:
                button.setEnabled(True)
            if quiz:
                self.note.setText('Choose the word you heard.')
            elif not self.quiz:
                self.note.setText(f'Target   {self.words[self.target].word}   ·   Compare by ear.')

        self.lab.request_playback(self.words[self.target].word, report, literal=True)

    def answer(self, i):
        if not self.buttons[i].isEnabled():
            return
        if not self.quiz or self.answered:
            self.lab.play_key(self.words[i].word, literal=True)
            return
        self.lab.stop_playback()
        self.answered = True
        self.total += 1
        self.hits += int(i == self.target)
        self.routine_answers.append(i == self.target)
        contrast = self.filtered[self.rows.currentRow()][1]
        if not self.lab.write_profile([listening.result(contrast, self.words[self.target], i == self.target)]):
            self.message.setText('Could not save listening progress. Check your local profile.')
        if self.session:
            self.results.append((contrast, i == self.target))
            kind = self.filtered[self.rows.currentRow()][0]
            hits, count = self.by_kind.get(kind, (0, 0))
            self.by_kind[kind] = (hits + int(i == self.target), count+1)
            self.next.setText('Finish' if self.index+1 == len(self.session) else 'Next')
        self.note.setText(('Correct! ' if i == self.target else 'Target: '+self.words[self.target].word+'. ')
                          + 'Click any word to compare.')
        self.score.setText(f'{self.hits} of {self.total} correct this session')
        self.reveal()

    def advance(self):
        if self.session:
            self.skipped += int(not self.answered)
            if self.index+1 == len(self.session):
                self.finish_session()
            else:
                self.index += 1
                self.present()
            return
        if len(self.matches) == 1:
            self.select(0)
        else:
            self.rows.setCurrentRow((self.rows.currentRow()+1) % len(self.matches))
        self.hear()

    def start(self):
        self.lab.stop_playback()
        try:
            self.mic, self.stream, self.fmt = devices.start_input(self.lab.audio_names[0])
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.audio.clear()
        self.controls.setEnabled(False)
        self.load.setEnabled(False)
        self.note.setText('Recording… Say the word.')
        self.ticks = 0
        self.timer.start(100)

    def capture(self):
        self.audio.extend(self.stream.readAll().data())
        self.ticks += 1
        if self.ticks >= 30:
            self.stop()
            self.controls.setEnabled(True)
            self.load.setEnabled(True)
            self.replay.setEnabled(bool(self.audio))
            self.note.setText(f'Target   {self.words[self.target].word}   ·   Compare by ear with Replay me.'
                              if self.audio else 'No audio captured.')

    def stop(self):
        self.timer.stop()
        if self.mic is not None:
            self.mic.stop()
            self.mic = None

    def done(self, result):
        self.stop()
        self.lab.stop_playback()
        super().done(result)
