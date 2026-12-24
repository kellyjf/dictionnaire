"""Guided practice and recognition quizzes for connected French speech."""
import random
from typing import NamedTuple

from .help import bind_help
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout, QLabel,
                             QPushButton, QVBoxLayout)

from .reductions import REDUCTIONS, NOTES

REQUIRED = 'Required liaison'
OPTIONAL = 'Optional liaison'
BLOCKED = 'Forbidden liaison'
CHAIN = 'Enchaînement'
KINDS = (REQUIRED, OPTIONAL, BLOCKED, CHAIN)


class Phrase(NamedTuple):
    rule: str
    marked: str
    ipa: str
    why: str
    alternate: str = ''

    @property
    def text(self):
        return self.marked.replace('|', ' ')


PHRASES = (
    Phrase(REQUIRED, 'les|enfants', 'le.zɑ̃.fɑ̃', 'The determiner les links to the noun with /z/.'),
    Phrase(CHAIN, 'avec|elle', 'a.vɛ.kɛl', 'The /k/ is already audible in avec. Let it start the next syllable.'),
    Phrase(BLOCKED, 'et|elle', 'e.ɛl', 'The conjunction et never contributes a linking /t/. Keep the vowels distinct.'),
    Phrase(OPTIONAL, 'pas|encore', 'pa.ɑ̃.kɔʁ', 'After pas, /z/ is possible. The unlinked form is common in conversation.', 'pa.zɑ̃.kɔʁ'),
    Phrase(REQUIRED, 'mes|outils', 'me.zu.ti', 'The possessive determiner mes supplies /z/ before the vowel.'),
    Phrase(CHAIN, 'il|écoute', 'i.le.kut', 'The /l/ in il is already pronounced. Carry it into the first vowel of écoute.'),
    Phrase(BLOCKED, 'les|héros', 'le.e.ʁo', 'The h aspiré in héros blocks liaison. The h itself is silent.'),
    Phrase(OPTIONAL, 'vraiment|utile', 'vʁɛ.mɑ̃.y.til', 'After a longer adverb, the final /t/ may appear in careful speech.', 'vʁɛ.mɑ̃.ty.til'),
    Phrase(REQUIRED, 'deux|oranges', 'dø.zɔ.ʁɑ̃ʒ', 'The final x of deux supplies /z/ before this noun.'),
    Phrase(CHAIN, 'une|orange', 'y.nɔ.ʁɑ̃ʒ', 'Une already ends in /n/. Say it as the onset of the next syllable.'),
    Phrase(BLOCKED, 'des|haches', 'de.aʃ', 'Hache begins with h aspiré. Do not add /z/ after des.'),
    Phrase(OPTIONAL, 'trop|aimable', 'tʁo.ɛ.mabl', 'A linking /p/ after trop is possible, especially in careful speech.', 'tʁo.pɛ.mabl'),
    Phrase(REQUIRED, 'vous|écoutez', 'vu.ze.ku.te', 'The subject pronoun vous links to its verb with /z/.'),
    Phrase(CHAIN, 'elle|écoute', 'ɛ.le.kut', 'Elle ends in an audible /l/. The same consonant starts the next syllable.'),
    Phrase(BLOCKED, 'le chat|attend', 'lə.ʃa.a.tɑ̃', 'The singular noun chat does not link its silent t to the following verb.'),
    Phrase(OPTIONAL, 'les chats|attendent', 'le.ʃa.a.tɑ̃d', 'A plural noun can link with /z/ in formal speech. The unlinked form is common.', 'le.ʃa.za.tɑ̃d'),
    Phrase(REQUIRED, 'on|ouvre', 'ɔ̃.nuvʁ', 'The subject pronoun on adds /n/ before its verb. Keep the preceding vowel nasal.'),
    Phrase(CHAIN, 'Paul|ouvre', 'pɔ.luvʁ', 'Paul already ends in /l/. It flows into the vowel of ouvre.'),
    Phrase(BLOCKED, 'et|aussi', 'e.o.si', 'Even before a vowel, the t of et stays silent.'),
    Phrase(OPTIONAL, 'il est|absent', 'i.lɛ.ap.sɑ̃', 'A linking /t/ after est is common here but can be omitted.', 'i.lɛ.tap.sɑ̃'),
    Phrase(REQUIRED, 'un petit|avion', 'œ̃.pə.ti.ta.vjɔ̃', 'Before the noun it modifies, petit links with /t/.'),
    Phrase(CHAIN, 'une petite|île', 'yn.pə.ti.til', 'The /t/ is already pronounced in petite. Move it into the syllable with île.'),
    Phrase(BLOCKED, 'un|hamac', 'œ̃.a.mak', 'The h aspiré of hamac blocks /n/ after un.'),
    Phrase(OPTIONAL, 'mais|alors', 'mɛ.a.lɔʁ', 'The conjunction mais can supply /z/. Both patterns occur.', 'mɛ.za.lɔʁ'),
    Phrase(REQUIRED, 'un grand|arbre', 'œ̃.ɡʁɑ̃.taʁbʁ', 'The normally silent d of grand is pronounced /t/ before the noun.'),
    Phrase(CHAIN, 'pour|eux', 'pu.ʁø', 'The final /ʁ/ of pour is always audible and joins the next syllable.'),
    Phrase(BLOCKED, 'le prix|augmente', 'lə.pʁi.oɡ.mɑ̃t', 'The singular noun prix does not supply /z/ before its verb.'),
    Phrase(OPTIONAL, 'jamais|assez', 'ʒa.mɛ.a.se', 'After jamais, a linking /z/ is possible in careful speech.', 'ʒa.mɛ.za.se'),
    Phrase(REQUIRED, 'les|hôtels', 'le.zo.tɛl', 'The h muet of hôtel allows the regular /z/ liaison after les.'),
    Phrase(CHAIN, 'chaque|été', 'ʃa.ke.te', 'Chaque already ends in /k/. Start the following syllable with it.'),
    Phrase(BLOCKED, 'les|halles', 'le.al', 'Halle has an h aspiré. Keep the /z/ silent.'),
    Phrase(OPTIONAL, 'après|elle', 'a.pʁɛ.ɛl', 'The longer preposition après may link with /z/. It usually does not in conversation.', 'a.pʁɛ.zɛl'),
)


class ConnectedDialog(QDialog):
    def __init__(self, lab):
        super().__init__(lab)
        self.routine_answers = []
        self.lab = lab
        bind_help(self, 'links')
        self.setWindowTitle('Connected speech · Voyelles')
        self.resize(700, 475)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.topic = QComboBox()
        self.topic.addItems(['Liaison & enchaînement', 'Schwa & reductions'])
        top.addWidget(self.topic)
        self.mode = QComboBox()
        self.mode.addItems(['Guided practice', 'Mixed quiz'])
        self.kind = QComboBox()
        self.kind.addItems(['All boundaries', *KINDS])
        self.count = QLabel()
        top.addWidget(self.mode)
        top.addWidget(self.kind)
        top.addStretch()
        top.addWidget(self.count)
        self.instruction = QLabel('What happens at the marked boundary? The bar does not mean a pause.')
        self.instruction.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.instruction)
        self.prompt = QLabel()
        self.prompt.setAlignment(Qt.AlignCenter)
        self.prompt.setStyleSheet('font-size: 27px; font-weight: bold')
        layout.addWidget(self.prompt)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.listen = QPushButton('▶ Hear phrase')
        self.listen.clicked.connect(self.hear)
        self.shadow = QPushButton('Shadow phrase…')
        self.shadow.clicked.connect(lambda: lab.open_rhythm(sentence=self.current.text))
        row.addWidget(self.listen)
        self.short_audio = QPushButton('▶ Try reduced')
        self.short_audio.clicked.connect(lambda: lab.play_key(self.current.short, literal=True))
        self.short_shadow = QPushButton('Shadow reduced…')
        self.short_shadow.clicked.connect(lambda: lab.open_rhythm(sentence=self.current.short))
        row.addWidget(self.short_audio)
        row.addWidget(self.shadow)
        row.addWidget(self.short_shadow)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.answers = []
        for i, rule in enumerate(KINDS):
            button = QPushButton(rule)
            button.clicked.connect(lambda _, b=button: self.answer(b.text()))
            grid.addWidget(button, i//2, i%2)
            self.answers.append(button)
        self.result = QLabel()
        self.result.setObjectName('feedback')
        self.result.setAlignment(Qt.AlignCenter)
        self.result.setWordWrap(True)
        layout.addWidget(self.result, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        bottom = QHBoxLayout()
        layout.addLayout(bottom)
        self.score = QLabel()
        bottom.addWidget(self.score, 1)
        self.previous = QPushButton('Previous')
        self.previous.clicked.connect(lambda: self.present(self.index-1))
        self.next = QPushButton('Next')
        self.next.setObjectName('primary')
        self.next.clicked.connect(self.advance)
        self.close_button = close = QPushButton('Close')
        close.clicked.connect(self.reject)
        for button in (self.previous, self.next, close):
            bottom.addWidget(button)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.topic.currentIndexChanged.connect(self.change_topic)
        self.mode.currentIndexChanged.connect(self.restart)
        self.kind.currentIndexChanged.connect(self.restart)
        self.restart()

    def change_topic(self):
        self.kind.blockSignals(True)
        self.kind.clear()
        self.kind.addItems(['All reductions', *NOTES] if self.topic.currentIndex() else ['All boundaries', *KINDS])
        self.kind.blockSignals(False)
        self.restart()

    def restart(self):
        self.reductions = self.topic.currentIndex() == 1
        self.collection = REDUCTIONS if self.reductions else PHRASES
        self.quiz = self.mode.currentIndex() == 1
        self.kind.setVisible(not self.quiz)
        self.previous.setVisible(not self.quiz)
        self.items = [item for item in self.collection if self.quiz or not self.kind.currentIndex()
                      or item.rule == self.kind.currentText()]
        if self.quiz:
            random.shuffle(self.items)
        self.hits = self.total = self.skips = 0
        self.score.clear()
        self.missed = []
        self.present(0)

    def present(self, index):
        self.lab.stop_playback()
        self.index = index
        self.current = self.items[index]
        self.answered = self.finished = False
        self.previous.setEnabled(index > 0)
        self.count.setText(f'{index+1} / {len(self.items)}   ·   {len(self.collection)} total')
        self.short_audio.setVisible(self.reductions)
        self.short_shadow.setVisible(self.reductions)
        self.short_shadow.setEnabled(not self.quiz)
        self.listen.setEnabled(not (self.reductions and self.quiz))
        self.listen.setText('▶ Hear full' if self.reductions else '▶ Hear phrase')
        self.shadow.setText('Shadow full…' if self.reductions else 'Shadow phrase…')
        choices = KINDS
        if self.reductions:
            self.instruction.setText('Which full phrase matches this pronunciation?' if self.quiz
                                     else 'Compare the full form with one possible spoken version.')
            self.prompt.setText(f'/{self.current.spoken}/' if self.quiz else self.current.text)
            if self.quiz:
                others = [r.text for r in REDUCTIONS if r.rule == self.current.rule and r != self.current]
                choices = [self.current.text, *random.sample(others, 3)]
                random.shuffle(choices)
        else:
            self.instruction.setText('What happens at the marked boundary? The bar does not mean a pause.')
            self.prompt.setText(self.current.marked.replace('|', ' <span style="color:#008571">│</span> '))
        for button, choice in zip(self.answers, choices):
            button.setText(choice)
        self.shadow.setEnabled(not self.quiz)
        for button in self.answers:
            button.setVisible(self.quiz)
            button.setEnabled(True)
        if self.quiz:
            self.next.setText('Skip')
            if self.reductions:
                self.result.setText('Listen to the reduced form or read the IPA above.')
                self.note.setText('Use the IPA as your guide. System voices may misread informal spellings.')
            else:
                self.result.setText('Choose the rule for the marked boundary.')
                self.note.setText('Classify the rule even if the installed voice chooses a different pronunciation.')
        else:
            self.reveal('')

    def hear(self):
        self.listen.setText('▶ Replay full' if self.reductions else '▶ Replay phrase')
        self.lab.play_key(self.current.text, literal=True)

    def no_voice(self):
        self.note.setText('No French voice available. Check Settings or use a WAV in Shadow phrase.')

    def answer(self, choice):
        if self.answered or self.finished:
            return
        self.answered = True
        self.total += 1
        correct = choice == (self.current.text if self.reductions else self.current.rule)
        self.routine_answers.append(correct)
        self.hits += int(correct)
        if not correct:
            self.missed.append(self.current)
        self.score.setText(f'{self.hits}/{self.total} correct   ·   {self.skips} skipped')
        self.reveal('Correct · ' if correct else 'Answer · ')

    def reveal(self, prefix):
        for button in self.answers:
            button.setEnabled(False)
        self.shadow.setEnabled(True)
        entry = self.current
        self.next.setText(('Finish' if self.quiz else 'Start over') if self.index+1 == len(self.items) else 'Next')
        if self.reductions:
            self.listen.setEnabled(True)
            self.short_shadow.setEnabled(True)
            self.result.setText(f'<b>{prefix}{entry.rule}</b><br><br>'
                                f'{entry.text} &nbsp; /{entry.ipa}/<br>'
                                f'<span style="color:#006c64;font-size:19px">{entry.short} &nbsp; /{entry.spoken}/</span>'
                                f'<br><br>{entry.why}')
            self.note.setText(NOTES[entry.rule] + ' System voices may vary.')
            return
        ipa = f'/{entry.ipa}/'
        if entry.alternate:
            ipa += f' &nbsp; or &nbsp; /{entry.alternate}/'
        self.result.setText(f'<b>{prefix}{entry.rule}</b><br><br><span style="font-size:19px">{ipa}</span>'
                            f'<br><br>{entry.why}')
        self.note.setText('Dots mark syllable breaks. ' + {
            REQUIRED: 'A normally silent consonant must sound here.',
            OPTIONAL: 'Both forms are possible. The installed voice may use either one.',
            BLOCKED: 'Keep the silent consonant silent. There is no need to pause.',
            CHAIN: 'A consonant you already hear in the isolated word moves into the next syllable.',
        }[entry.rule])

    def advance(self):
        if self.finished:
            if self.missed:
                self.items, self.missed = self.missed, []
                random.shuffle(self.items)
                self.hits = self.total = self.skips = 0
                self.score.clear()
                self.present(0)
            else:
                self.restart()
            return
        if self.quiz and not self.answered:
            self.skips += 1
            self.score.setText(f'{self.hits}/{self.total} correct   ·   {self.skips} skipped')
        if self.index+1 < len(self.items):
            self.present(self.index+1)
        elif self.quiz:
            self.lab.stop_playback()
            self.finished = True
            self.result.setText(f'Quiz complete · {self.hits} correct out of {self.total} answered · {self.skips} skipped')
            self.next.setText('Retry missed' if self.missed else 'New quiz')
            self.note.setText('Skipped phrases do not count. Retry the ones you missed.' if self.missed
                              else 'Skipped phrases do not count toward the score.')
            for button in self.answers:
                button.setEnabled(False)
        else:
            self.present(0)

    def done(self, result):
        self.lab.stop_playback()
        super().done(result)
