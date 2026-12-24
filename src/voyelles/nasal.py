"""French nasal contrasts. Only identification has an objective answer key."""
import random
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

# IPA symbols with combining tildes must stay whole.
CONTRASTS = {
    ('ɛ̃', 'ɑ̃', 'ɔ̃'): [('vin', 'vent', 'vont'), ('pain', 'pan', 'pont'), ('bain', 'banc', 'bon')],
    ('ɛ̃', 'ɑ̃'): [('vin', 'vent'), ('pain', 'pan'), ('bain', 'banc')],
    ('ɑ̃', 'ɔ̃'): [('sans', 'son'), ('blanc', 'blond'), ('temps', 'thon')],
    ('ɛ̃', 'ɔ̃'): [('main', 'mon'), ('pain', 'pont'), ('fin', 'fond')],
    ('o', 'ɔ̃'): [('beau', 'bon'), ('mot', 'mont'), ('saut', 'son')],
    ('a', 'ɑ̃'): [('bas', 'banc'), ('pas', 'pan'), ('chat', 'chant')],
    ('ɛ', 'ɛ̃'): [('paix', 'pain'), ('lait', 'lin'), ('fait', 'fin')],
    ('ɛ̃', 'œ̃'): [('brin', 'brun'), ('empreint', 'emprunt')],
}
CUES = {
    'ɛ̃': 'Open slightly and keep the lips unrounded. Let air pass through the nose.',
    'ɑ̃': 'Open your jaw and draw the tongue back. Let the vowel resonate through the nose.',
    'ɔ̃': 'Round the lips and keep the tongue back. Maintain the nasal resonance.',
    'œ̃': 'Try rounding your lips from /ɛ̃/ while keeping the nasal resonance.',
    'o': 'Round your lips. Keep the air flowing through your mouth only.',
    'a': 'Open your jaw and keep the vowel oral.',
    'ɛ': 'Keep your tongue forward and your lips unrounded. Keep the vowel oral.',
}


class NasalPractice(QWidget):
    def __init__(self, lab):
        super().__init__()
        self.lab = lab
        self.setObjectName('nasal')
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet('QWidget#nasal { background: #edf5f4; border-radius: 10px; }')
        layout = QVBoxLayout(self)
        choices = QHBoxLayout()
        layout.addLayout(choices)
        self.activity = QComboBox()
        self.activity.addItems(['Identify the word', 'Listen and repeat'])
        choices.addWidget(self.activity)
        self.contrast = QComboBox()
        self.contrast.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.contrast.setMinimumContentsLength(10)
        for sounds, sets in CONTRASTS.items():
            title = ' – '.join(f'/{v}/' for v in sounds) + '     ' + ' · '.join(sets[0])
            self.contrast.addItem(title + ('  (optional)' if 'œ̃' in sounds else ''))
        choices.addWidget(self.contrast, 1)
        self.counter = QLabel()
        choices.addWidget(self.counter)
        self.note = QLabel()
        self.note.setAlignment(Qt.AlignCenter)
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        layout.addStretch()
        self.question = QLabel()
        self.question.setAlignment(Qt.AlignCenter)
        self.question.setStyleSheet('font-size: 24px; color: #006c64; font-weight: bold')
        layout.addWidget(self.question)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.buttons = []
        for n in range(3):
            b = QPushButton()
            b.setStyleSheet('background: white; padding: 14px; font-size: 21px')
            b.clicked.connect(lambda _, i=n: self.select(i))
            row.addWidget(b)
            self.buttons.append(b)
        self.cue = QLabel()
        self.cue.setAlignment(Qt.AlignCenter)
        self.cue.setWordWrap(True)
        layout.addWidget(self.cue)
        layout.addStretch()
        self.contrast.currentIndexChanged.connect(self.start)
        self.activity.currentIndexChanged.connect(self.start)

    def start(self):
        self.sounds = list(CONTRASTS)[self.contrast.currentIndex()]
        self.quiz = self.activity.currentIndex() == 0
        self.rounds = [(words, i) for words in CONTRASTS[self.sounds] for i in range(len(words))]
        random.shuffle(self.rounds)
        self.index = self.hits = self.total = 0
        self.note.setText('Some voices merge /ɛ̃/ and /œ̃/. Compare both words in Listen and repeat first.'
                          if 'œ̃' in self.sounds else
                          'For nasal vowels, keep the vowel continuous. Avoid adding a final n or m sound.')
        self.present()

    def present(self):
        lab = self.lab
        lab.stop_playback()
        self.words, self.target = self.rounds[self.index]
        self.answered = False
        self.counter.setText(f'{self.index+1} / {len(self.rounds)}')
        self.question.setText('Which word did you hear?' if self.quiz else 'Repeat the target word')
        self.cue.clear()
        for i, b in enumerate(self.buttons):
            b.setVisible(i < len(self.words))
            if i < len(self.words):
                b.setText(self.words[i])
        lab.rec.setVisible(not self.quiz)
        lab.rec.setEnabled(True)
        lab.rec.setText('Record word · 2 s')
        lab.play.setVisible(not self.quiz)
        lab.play.setEnabled(False)
        lab.skip.setEnabled(True)
        lab.advance.setText('Next' if self.index+1 < len(self.rounds) else 'Finish')
        lab.advance.setEnabled(not self.quiz)
        lab.status.setText('Choose the word you heard. Replay target repeats it.' if self.quiz else
                           'Listen to both sides, record the whole target word and compare with Replay me.')
        if not self.quiz:
            self.reveal()
        self.hear()

    def hear(self):
        quiz = self.quiz and not self.answered
        if quiz:
            for button in self.buttons:
                button.setEnabled(False)

        def report(ok):
            self.lab.listen.setText('Replay target' if ok else 'Retry target')
            for button in self.buttons:
                button.setEnabled(ok or not quiz)
            if not ok:
                self.lab.status.setText('No target audio. Check Audio, retry the target or skip without scoring.')
            elif quiz:
                self.lab.status.setText('Choose the word you heard. Replay target repeats it.')

        self.lab.request_playback(self.words[self.target], report)

    def reveal(self):
        sound = self.sounds[self.target]
        self.cue.setText(CUES[sound])
        self.question.setText(f'{self.words[self.target]}   /{sound}/')
        for b, word, v in zip(self.buttons, self.words, self.sounds):
            b.setText(f'▶ {word}  /{v}/')

    def select(self, i):
        lab = self.lab
        if not self.buttons[i].isEnabled():
            return
        if not self.quiz or self.answered:
            lab.play_key(self.words[i])
            return
        lab.stop_playback()
        self.answered = True
        correct = i == self.target
        self.hits += correct
        self.total += 1
        self.reveal()
        lab.advance.setEnabled(True)
        lab.skip.setEnabled(False)
        lab.status.setText(('Correct. ' if correct else f'The word was « {self.words[self.target]} ». ')
                           + 'Click a word to compare.  ' + f'{self.hits}/{self.total} correct.')
        lab.write_profile([("""INSERT INTO drill_counts VALUES(date('now','localtime'),'Nasal listening',?,?,1)
            ON CONFLICT(day,source,target,heard) DO UPDATE SET attempts=attempts+1""",
            (self.sounds[self.target], self.sounds[i]))])

    def advance_round(self):
        if self.index == len(self.rounds):
            self.start()
            return
        self.lab.stop_playback()
        self.index += 1
        if self.index < len(self.rounds):
            self.present()
            return
        self.answered = True
        self.lab.skip.setEnabled(False)
        self.lab.advance.setText('New set')
        self.lab.advance.setEnabled(True)
        self.lab.status.setText(f'Listening complete. {self.hits} correct out of {self.total} answered.'
                                if self.quiz else 'Repetition complete. Compare your recordings by ear.')
        self.reveal()
