"""Live fricative comparison. Periodicity is a cue, never a word score."""
from collections import deque
import sqlite3

import numpy as np
from .help import bind_help
from PyQt5.QtCore import Qt, QTimer, QRect
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QProgressBar,
                             QPushButton, QVBoxLayout, QWidget, QTabWidget)

from . import devices
from .aspiration import Aspiration
from .french_r import FrenchR
from .fricatives import Fricatives, PAIRS as SIBILANTS
from .pack import pack_paths, read_pack


PAIRS = {
    'sz': (('poisson', 'poison'), ('coussin', 'cousin'), ('dessert', 'désert')),
    'ʃʒ': (('chou', 'joue'), ('choix', 'joie'), ('bouche', 'bouge')),
    'fv': (('fin', 'vin'), ('fou', 'vous'), ('fil', 'ville')),
}
CUES = {
    'sz': 'Keep the tongue close to the ridge behind your upper teeth.',
    'ʃʒ': 'Round the lips slightly and draw the tongue back from /s/.',
    'fv': 'Let your upper teeth lightly touch your lower lip.',
}
COLUMNS = 200  # Four seconds, one column per 20 ms.
BINS = 160


def examples(db):
    pairs = {key: list(words) for key, words in {**PAIRS, **SIBILANTS}.items()}
    vocabulary = set()
    for path in pack_paths(db):
        try:
            groups = read_pack(path)
        except (OSError, sqlite3.Error, KeyError, ValueError, TypeError):
            continue
        for _, contrast, group in groups:
            vocabulary.update(group)
            key = contrast.replace(' – ', '')
            words = tuple(w.word for w in group)
            if key in pairs and len(words) == 2 and min(map(len, words)) > 1 and words not in pairs[key]:
                pairs[key].append(words)
        break
    return pairs, sorted(vocabulary, key=lambda w: (w.rank or 10**9, w.word))


def analyze_frame(frame, rate):
    """Return the spectrum and low-band periodicity for a 60 ms frame."""
    centered = frame - frame.mean()
    window = np.hanning(len(frame))
    magnitude = abs(np.fft.rfft(centered*window)) * (2/window.sum())
    # 60 ms gives three FFT bins per 50 Hz band at every supported rate.
    bands = magnitude[:BINS*3].reshape(BINS, 3).max(axis=1)
    spectrum = np.clip((20*np.log10(np.maximum(bands, 1e-5))+85)*3.4, 0, 255).astype('uint8')
    if np.max(abs(frame)) >= .995:
        return spectrum, None, 'Clipping'
    if centered.std() < .002:
        return spectrum, None, 'Quiet'
    # Suppress high-frequency frication before looking for a repeating pulse.
    coeff = np.fft.rfft(centered)
    coeff[:4] = 0
    coeff[61:] = 0
    if np.linalg.norm(coeff)/len(frame) < max(.001, .055*centered.std()):
        return spectrum, 0., 'Little voicing'
    low = np.fft.irfft(coeff, n=len(frame))[::max(1,rate//4000)]
    sample_rate = rate/max(1,rate//4000)
    lag = np.arange(round(sample_rate/450), round(sample_rate/70)+1)
    energy = np.r_[0., np.cumsum(low*low)]
    corr = np.correlate(low, low, 'full')[len(low)-1+lag]
    score = float(np.clip(np.max(2*corr/(energy[-lag-1]+energy[-1]-energy[lag]+1e-12)), 0, 1))
    return spectrum, score, ('Voicing detected' if score >= .62 else
                             'Little voicing' if score < .4 else 'Uncertain')


class Spectrogram(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 225)
        self.columns = deque(maxlen=COLUMNS)
        self.palette_rgb = np.array([np.interp(np.arange(256), [0, 85, 170, 255], channel)
                                     for channel in ((14, 35, 25, 255), (32, 74, 171, 208),
                                                     (55, 135, 161, 100))], dtype='uint8').T

    def paintEvent(self, event):
        painter = QPainter(self)
        width, height = self.width()-70, self.height()-58
        painter.fillRect(48, 10, width, height, QColor('#0e2037'))
        if self.columns:
            levels, scores, _ = zip(*self.columns)
            pixels = np.ascontiguousarray(self.palette_rgb[np.stack(levels, axis=1)[::-1]])
            image = QImage(pixels.data, len(levels), BINS, pixels.strides[0], QImage.Format_RGB888)
            left = 48+round(width*(1-len(levels)/COLUMNS))
            painter.drawImage(QRect(left, 10, width+48-left, height), image)
            for j, score in enumerate(scores):
                if score is None:
                    continue
                x = 48 + round(width*(COLUMNS-len(scores)+j)/COLUMNS)
                color = '#008571' if score >= .62 else '#cc7727' if score < .4 else '#8994a1'
                painter.fillRect(x, height+15, int(np.ceil(width/COLUMNS)), 9, QColor(color))
        else:
            painter.setPen(QColor('#ecf3f6'))
            painter.drawText(QRect(48,10,width,height), Qt.AlignCenter, 'Start the microphone to see your sound')
        painter.setPen(QColor('#345067'))
        for k in range(5):
            painter.drawText(0, 14+round(k*height/4), f'{8-2*k} kHz')
            painter.drawText(41+round(k*width/4), height+45, f'{k-4} s' if k < 4 else '0 s')


class VoicingDialog(QDialog):
    def __init__(self, lab):
        super().__init__(lab)
        self.lab = lab
        bind_help(self, 'consonants')
        self.setWindowTitle('Consonants · Voyelles')
        self.resize(760, 545)
        pairs, vocabulary = examples(lab.db)
        self.pairs = {k:pairs[k] for k in PAIRS}
        outer = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet('QTabBar::tab { padding: 10px 14px; min-width: 100px; }')
        outer.addWidget(self.tabs)
        fricatives = QWidget()
        self.tabs.addTab(fricatives, 'Voicing')
        self.aspiration = Aspiration(lab)
        self.tabs.addTab(self.aspiration, 'Aspiration   /p t k/')
        self.sibilants = Fricatives(lab, pairs)
        self.tabs.addTab(self.sibilants, 'Fricatives')
        self.french_r = FrenchR(lab, Spectrogram(), vocabulary)
        self.tabs.addTab(self.french_r, 'French R   /ʁ/')
        layout = QVBoxLayout(fricatives)
        selectors = QHBoxLayout()
        layout.addLayout(selectors)
        self.pair = QComboBox()
        for key in PAIRS:
            self.pair.addItem(f'/{key[0]}/  vs  /{key[1]}/', key)
        selectors.addWidget(self.pair)
        self.words = QComboBox()
        selectors.addWidget(self.words, 1)
        self.count = QLabel()
        selectors.addWidget(self.count)
        self.next_pair = QPushButton('Next pair')
        self.next_pair.clicked.connect(self.advance)
        selectors.addWidget(self.next_pair)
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
        self.chart = Spectrogram()
        layout.addWidget(self.chart, 1)
        layout.addWidget(QLabel('Brighter = stronger sound     ·     <b style="color:#008571">Green</b> voiced'
                               '     ·     <b style="color:#ad5c0f">Orange</b> little voicing     ·     Gray uncertain'))
        meter_row = QHBoxLayout()
        layout.addLayout(meter_row)
        meter_row.addWidget(QLabel('Little voicing'))
        self.meter = QProgressBar()
        self.meter.setTextVisible(False)
        self.meter.setStyleSheet('QProgressBar {background:#e6edf1; border:none; height:16px}'
                                 'QProgressBar::chunk {background:#008571}')
        meter_row.addWidget(self.meter, 1)
        meter_row.addWidget(QLabel('Strong voicing'))
        self.status = QLabel('Hold each consonant alone, then say the words. Vowels also trigger the meter.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Start microphone')
        self.start.setObjectName('primary')
        self.replay = QPushButton('Replay last 4 s')
        self.replay.setEnabled(False)
        for panel in (self, self.sibilants, self.french_r):
            panel.start.clicked.connect(self.toggle)
            panel.replay.clicked.connect(lambda _, p=panel: lab.play_pcm(p.fmt, bytes(p.raw)))
        self.close_button = close = QPushButton('Close')
        close.clicked.connect(self.reject)
        for button in (self.start, self.replay, close):
            buttons.addWidget(button)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.read)
        self.mic = None
        self.pair.currentIndexChanged.connect(self.change_pair)
        self.words.currentIndexChanged.connect(self.show_words)
        self.change_pair()
        self.tabs.currentChanged.connect(self.switch_tab)

    def switch_tab(self):
        if self.mic is not None:
            self.stop()
            self.capture_panel.status.setText('Microphone stopped.')
        self.aspiration.stop()
        self.lab.stop_playback()

    def change_pair(self):
        self.words.blockSignals(True)
        self.words.clear()
        for pair in self.pairs[self.pair.currentData()]:
            self.words.addItem('   ·   '.join(pair), pair)
        self.words.blockSignals(False)
        self.show_words()

    def show_words(self):
        key = self.pair.currentData()
        self.count.setText(f'{self.words.currentIndex()+1} of {self.words.count()}')
        self.guide.setText(f'{CUES[key]} Sustain /{key[0]}/ with air alone. '
                           f'Keep the same mouth position and add a buzz for /{key[1]}/.')
        for i, button in enumerate(self.listen):
            button.setText(f'▶  {self.words.currentData()[i]}     /{key[i]}/')

    def advance(self):
        self.words.setCurrentIndex((self.words.currentIndex()+1) % self.words.count())

    def no_voice(self):
        label = (self.status, self.aspiration.note, self.sibilants.status, self.french_r.status)[self.tabs.currentIndex()]
        label.setText('Voice unavailable. Check your French voice in Settings.')

    def toggle(self):
        tab = self.tabs.currentWidget()
        panel = tab if tab in (self.sibilants, self.french_r) else self
        self.capture_panel = panel
        if self.mic is not None:
            self.read()
            if self.mic is None:
                return
            self.stop()
            if panel is not self.french_r:
                panel.status.setText('Microphone stopped. Replay your attempt or choose another pair.'
                                     if panel.raw else 'No input received. Check the microphone in Audio.')
            return
        self.lab.stop_playback()
        try:
            self.mic, self.stream, panel.fmt = devices.start_input(self.lab.audio_names[0])
        except ValueError as error:
            panel.status.setText(str(error))
            return
        panel.raw = bytearray()
        self.pending = bytearray()
        self.empty_reads = 0
        if panel is self.sibilants:
            panel.clear_live()
        else:
            panel.chart.columns.clear()
            panel.chart.update()
            panel.meter.setValue(0)
        if panel is self.french_r:
            panel.recording(True)
        panel.start.setText('Stop microphone')
        panel.replay.setEnabled(False)
        for button in panel.listen:
            button.setEnabled(False)
        if panel is self.french_r:
            panel.status.setText('Listening… Say the word once. Recording stops after four seconds.')
        elif panel is self.sibilants:
            panel.status.setText('Listening… Sustain the first sound and pin its green curve.')
        else:
            panel.status.setText('Listening… Alternate the consonants and watch the meter.')
        self.timer.start(50)

    def read(self):
        if self.mic is None:
            return
        panel = self.capture_panel
        data = self.stream.readAll().data()
        if not data:
            self.empty_reads += 1
            if self.empty_reads >= 20:
                self.stop()
                if panel is not self.sibilants:
                    panel.meter.setValue(0)
                panel.status.setText('Microphone stopped. No input arrived. Check permissions and test it in Audio.')
            return
        self.empty_reads = 0
        rate = panel.fmt.sampleRate()
        channels = panel.fmt.channelCount()
        limit = 4*rate*channels*2
        if panel is self.french_r:
            data = data[:limit-len(panel.raw)]
        panel.raw.extend(data)
        del panel.raw[:-limit]
        self.pending.extend(data)
        hop = rate//50*channels*2
        del self.pending[:max(0, len(self.pending)//hop-COLUMNS-2)*hop]
        while len(self.pending) >= 3*hop:
            block = devices.mono(self.pending[:3*hop], channels)
            frame = np.frombuffer(block, '<i2') / 32768.
            if panel is self.sibilants:
                panel.feed(frame, rate)
            else:
                panel.chart.columns.append(analyze_frame(frame, rate))
            del self.pending[:hop]
        if panel is not self.sibilants and panel.chart.columns:
            _, score, state = panel.chart.columns[-1]
            panel.meter.setValue(round(100*(score or 0)))
            panel.status.setText({'Quiet':'Quiet · Sustain the consonant a little louder.',
                                 'Clipping':'Clipping · Move back or reduce the microphone gain.'}.get(state, state))
            panel.chart.update()
        if panel is self.french_r and len(panel.raw) >= limit:
            self.stop()

    def stop(self):
        self.timer.stop()
        if self.mic is not None:
            panel = self.capture_panel
            self.mic.stop()
            self.mic = None
            if panel is self.sibilants:
                panel.clear_live()
            if panel is self.french_r:
                panel.recording(False)
            panel.start.setText('Start microphone')
            panel.replay.setEnabled(bool(panel.raw))
            for button in panel.listen:
                button.setEnabled(True)

    def done(self, result):
        self.aspiration.stop()
        self.stop()
        self.lab.stop_playback()
        super().done(result)
