"""Compare the spectral energy of sustained French sibilants."""
from collections import deque

import numpy as np
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

PAIRS = {
    'sʃ': (('sous', 'chou'), ('sac', 'chaque'), ('casser', 'cacher')),
    'zʒ': (('case', 'cage'), ('bisou', 'bijou'), ('zèle', 'gel')),
}
COLORS = ('#1764ac', '#b54818')
# Power in 100 Hz bands from 1 to 8 kHz. Exclude most low-frequency voicing.
CENTERS = np.arange(1050, 8000, 100)


def spectrum(frame, rate):
    if np.max(abs(frame)) >= .995:
        return None, 'Clipping. Move farther from the microphone.'
    x = frame-frame.mean()
    if x.std() < .002:
        return None, 'Quiet. Sustain the consonant on its own.'
    power = abs(np.fft.rfft(x*np.hanning(len(x))))**2
    bins = np.fft.rfftfreq(len(x), 1/rate)
    limits = np.searchsorted(bins, np.arange(1000, 8100, 100))
    bands = np.diff(np.r_[0., np.cumsum(power)][limits])
    if bands.sum() < .08*power.sum() or np.count_nonzero(bands > .01*bands.max()) < 5:
        return None, 'Too little broadband hiss. Leave off the vowel and sustain the consonant.'
    return bands/bands.sum(), ''


def center(power):
    return float(power @ CENTERS)


class SpectrumChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(460, 180)
        self.live = None
        self.saved = [None, None]

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#f3f7fa'))
        width, height = self.width()-66, self.height()-65
        def x(hz):
            return 34+(hz-1000)*width/7000
        for k in range(1, 9):
            pos = round(x(1000*k))
            p.setPen(QColor('#d4e2e8'))
            p.drawLine(pos, 28, pos, height+30)
            p.setPen(QColor('#365168'))
            p.drawText(pos-15, self.height()-10, f'{k} kHz')
        p.drawText(15, 18, 'Relative energy · dashed lines show the center of each spectrum')
        if self.live is None and all(item is None for item in self.saved):
            p.drawText(self.rect(), Qt.AlignCenter, 'Start the microphone and hold one consonant')
        for power, color in zip([*self.saved, self.live], (*COLORS, '#007363')):
            if power is None:
                continue
            db = 10*np.log10(np.maximum(power/power.max(), .0001))
            curve = QPolygonF([QPointF(x(f), 29-height*y/40) for f,y in zip(CENTERS, db)])
            p.setPen(QPen(QColor(color), 2))
            p.drawPolyline(curve)
            p.setPen(QPen(QColor(color), 2, Qt.DashLine))
            pos = round(x(center(power)))
            p.drawLine(pos, 28, pos, height+30)


class Fricatives(QWidget):
    def __init__(self, lab, pairs):
        super().__init__()
        self.pairs = pairs
        self.frames = deque(maxlen=10)
        layout = QVBoxLayout(self)
        choices = QHBoxLayout()
        layout.addLayout(choices)
        self.pair = QComboBox()
        for key in PAIRS:
            self.pair.addItem(f'/{key[0]}/  vs  /{key[1]}/', key)
        choices.addWidget(self.pair)
        self.words = QComboBox()
        choices.addWidget(self.words, 1)
        self.count = QLabel()
        choices.addWidget(self.count)
        advance = QPushButton('Next pair')
        advance.clicked.connect(lambda: self.words.setCurrentIndex((self.words.currentIndex()+1)%self.words.count()))
        choices.addWidget(advance)
        self.guide = QLabel()
        self.guide.setObjectName('feedback')
        self.guide.setWordWrap(True)
        layout.addWidget(self.guide)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.listen = []
        for i in range(2):
            button = QPushButton()
            button.clicked.connect(lambda _, side=i: lab.play_key(self.words.currentData()[side], literal=True))
            self.listen.append(button)
            row.addWidget(button)
        self.chart = SpectrumChart()
        layout.addWidget(self.chart, 1)
        markers = QHBoxLayout()
        layout.addLayout(markers)
        self.pins = []
        for i, color in enumerate(COLORS):
            button = QPushButton()
            button.setStyleSheet(f'QPushButton:enabled {{ color: {color}; font-weight: bold; }}')
            button.clicked.connect(lambda _, side=i: self.pin(side))
            self.pins.append(button)
            markers.addWidget(button)
        clear = QPushButton('Clear comparison')
        clear.clicked.connect(self.reset)
        markers.addWidget(clear)
        self.comparison = QLabel()
        self.comparison.setWordWrap(True)
        layout.addWidget(self.comparison)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Start microphone')
        self.start.setObjectName('primary')
        self.replay = QPushButton('Replay last 4 s')
        self.replay.setEnabled(False)
        buttons.addWidget(self.start)
        buttons.addWidget(self.replay)
        self.pair.currentIndexChanged.connect(self.change_pair)
        self.words.currentIndexChanged.connect(self.show_words)
        self.change_pair()

    def change_pair(self):
        key = self.pair.currentData()
        self.words.blockSignals(True)
        self.words.clear()
        for words in self.pairs[key]:
            self.words.addItem('   ·   '.join(words), words)
        self.words.blockSignals(False)
        self.show_words()
        self.reset()
        self.clear_live()
        self.status.setText('The green curve shows your live sound. Hold each consonant and pin its curve.')
        voice = 'Keep both sounds unvoiced.' if key == 'sʃ' else 'Keep a gentle buzz for both sounds.'
        self.guide.setText(f'{voice} Start with /{key[0]}/. Move the tongue slightly back and round the lips '
                           f'for /{key[1]}/. Listen for a lower hiss and watch for a shift to the left.')

    def show_words(self):
        self.count.setText(f'{self.words.currentIndex()+1} of {self.words.count()}')
        for i, word in enumerate(self.words.currentData()):
            self.listen[i].setText(f'▶  {word}   /{self.pair.currentData()[i]}/')

    def reset(self):
        self.chart.saved = [None, None]
        for button, sound in zip(self.pins, self.pair.currentData()):
            button.setText(f'Pin /{sound}/')
        self.comparison.setText('Compare the two energy centers using the same microphone and distance.')
        self.chart.update()

    def clear_live(self):
        self.frames.clear()
        self.chart.live = None
        for button in self.pins:
            button.setEnabled(False)
        self.chart.update()

    def feed(self, frame, rate):
        bands, error = spectrum(frame, rate)
        if bands is None:
            self.clear_live()
            self.status.setText(error)
            return
        self.frames.append(bands)
        self.chart.live = np.mean(self.frames, axis=0)
        for button in self.pins:
            button.setEnabled(len(self.frames) >= 5)
        self.status.setText(f'Live center   {center(self.chart.live):,.0f} Hz   ·   Hold steady and pin the sound you are making.')
        self.chart.update()

    def pin(self, side):
        key = self.pair.currentData()
        self.chart.saved[side] = self.chart.live.copy()
        self.pins[side].setText(f'Replace /{key[side]}/   {center(self.chart.live):,.0f} Hz')
        if all(p is not None for p in self.chart.saved):
            a,b = map(center, self.chart.saved)
            self.comparison.setText(f'/{key[0]}/   {a:,.0f} Hz     ·     /{key[1]}/   {b:,.0f} Hz     ·     Shift {b-a:+,.0f} Hz')
        else:
            self.comparison.setText(f'Now sustain /{key[1-side]}/ and pin its curve.')
        self.clear_live()
