"""Context practice for a common uvular French R."""
from PyQt5.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QProgressBar,
                             QPushButton, QVBoxLayout, QWidget)

from .articulation import Articulation

PROMPTS = {
    'Initial': [('rue', 'ʁy'), ('rouge', 'ʁuʒ'), ('riz', 'ʁi')],
    'Between vowels': [('Paris', 'paʁi'), ('arriver', 'aʁive'), ('carotte', 'kaʁɔt')],
    'Final': [('mer', 'mɛʁ'), ('partir', 'paʁtiʁ'), ('toujours', 'tuʒuʁ')],
    'Voiceless cluster': [('très', 'tʁɛ'), ('prix', 'pʁi'), ('croire', 'kʁwaʁ')],
    'Voiced cluster': [('bras', 'bʁa'), ('drôle', 'dʁol'), ('grand', 'ɡʁɑ̃')],
}
GUIDES = {
    'Initial': 'Begin with gentle friction at the back of your mouth. Move straight into the vowel.',
    'Between vowels': 'Keep the vowels connected. Briefly narrow the space at the back of the tongue.',
    'Final': 'Let the vowel flow into the final R. Finish without adding an extra vowel.',
    'Voiceless cluster': 'Release the first consonant directly into R. A breathier R here can be natural.',
    'Voiced cluster': 'Join the two consonants without adding a vowel. Try keeping a gentle buzz.',
}


def context(ipa):
    """Choose unambiguous examples with a single R, using the pack's normalized IPA."""
    if ipa.count('ʁ') != 1:
        return None
    left, right = ipa.replace('̃', '').split('ʁ')
    vowels = set('aeɛiɔouyøœəɑ')
    if not left and right and right[0] in vowels:
        return 'Initial'
    if left and left[-1] in vowels:
        if not right:
            return 'Final'
        if right[0] in vowels:
            return 'Between vowels'
    if right and right[0] in vowels:
        if left in ('p','t','k','f'):
            return 'Voiceless cluster'
        if left in ('b','d','ɡ','v'):
            return 'Voiced cluster'
    return None


class FrenchR(QWidget):
    def __init__(self, lab, chart, extra):
        super().__init__()
        self.lab = lab
        self.chart = chart
        self.prompts = {name: list(items) for name, items in PROMPTS.items()}
        seen = {word.casefold() for items in PROMPTS.values() for word,_ in items}
        for word in extra:
            category = context(word.ipa)
            if category and word.word.casefold() not in seen:
                self.prompts[category].append((word.word, word.ipa))
                seen.add(word.word.casefold())
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.group = QComboBox()
        self.group.addItems(list(PROMPTS))
        row.addWidget(self.group)
        self.words = QComboBox()
        row.addWidget(self.words, 1)
        self.count = QLabel()
        row.addWidget(self.count)
        self.next = QPushButton('Next word')
        self.next.clicked.connect(lambda: self.words.setCurrentIndex((self.words.currentIndex()+1)%self.words.count()))
        row.addWidget(self.next)
        self.guide = QLabel()
        self.guide.setObjectName('feedback')
        self.guide.setWordWrap(True)
        layout.addWidget(self.guide)
        view = QHBoxLayout()
        layout.addLayout(view, 1)
        self.diagram = Articulation()
        self.diagram.display('ʁ')
        view.addWidget(self.diagram)
        view.addWidget(self.chart, 1)
        meter = QHBoxLayout()
        layout.addLayout(meter)
        meter.addWidget(QLabel('Little voicing'))
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        meter.addWidget(self.meter, 1)
        meter.addWidget(QLabel('Strong voicing'))
        layout.addWidget(QLabel('Green strip = voicing    ·    Orange = little voicing    ·    Gray = uncertain'))
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        hear = QPushButton('▶ Hear word')
        hear.clicked.connect(lambda: lab.play_key(self.words.currentData(), literal=True))
        self.listen = [hear]
        self.start = QPushButton('Start microphone')
        self.start.setObjectName('primary')
        self.replay = QPushButton('Replay me')
        self.compare = QPushButton('Compare…')
        self.compare.clicked.connect(self.compare_take)
        for button in (hear, self.start, self.replay, self.compare):
            controls.addWidget(button)
        self.group.currentTextChanged.connect(self.populate)
        self.words.currentIndexChanged.connect(self.reset)
        self.populate(self.group.currentText())

    def populate(self, name):
        self.words.blockSignals(True)
        self.words.clear()
        for word, ipa in self.prompts[name]:
            self.words.addItem(f'{word}    /{ipa}/', word)
        self.words.blockSignals(False)
        self.guide.setText(GUIDES[name])
        self.reset()

    def reset(self):
        self.lab.stop_playback()
        self.count.setText(f'{self.words.currentIndex()+1} of {self.words.count()}')
        self.replay.setEnabled(False)
        self.compare.setEnabled(False)
        self.raw = bytearray()
        self.chart.columns.clear()
        self.chart.update()
        self.meter.setValue(0)
        self.status.setText('Listen and record the word once, up to four seconds. Voicing varies with context.')

    def recording(self, active):
        for control in (self.group, self.words, self.next):
            control.setEnabled(not active)
        usable = sum(score is not None for _, score, _ in self.chart.columns) >= 5
        self.compare.setEnabled(not active and usable and len(self.raw) >= self.fmt.bytesForDuration(250_000))
        if not active:
            self.status.setText('Replay your take or choose Compare to add a reference.'
                                if self.compare.isEnabled() else
                                'Too little clear sound. Try again or check the microphone in Audio.')

    def compare_take(self):
        self.lab.open_rhythm(sentence=self.words.currentData(), take=(self.fmt, bytes(self.raw)))
