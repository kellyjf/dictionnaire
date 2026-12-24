"""Estimate positive voice onset time for isolated word-initial stops."""
import numpy as np
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QSpinBox,
                             QVBoxLayout, QWidget)

from . import devices
from .rhythm import fundamental

WORDS = (('pas', 'pa'), ('tas', 'ta'), ('cas', 'ka'),
         ('pou', 'pu'), ('tout', 'tu'), ('cou', 'ku'),
         ('port', 'pɔʁ'), ('tort', 'tɔʁ'), ('corps', 'kɔʁ'))


def boundaries(samples, rate):
    """Find a burst followed by sustained periodicity. Return integer ms."""
    if len(samples) < rate//4:
        raise ValueError('Too little input. Check the microphone in Audio.')
    if np.max(abs(samples)) >= .995:
        raise ValueError('Clipping. Move a little farther from the microphone.')
    # Uniform 1 ms bins for release timing, 8 kHz for pitch analysis.
    t = np.arange(-48, 49)*7200/rate
    kernel = np.sinc(t)*np.hamming(len(t))
    x = np.interp(np.arange(0, len(samples), rate/8000), np.arange(len(samples)),
                  np.convolve(samples, kernel/kernel.sum(), mode='same'))
    x -= x.mean()
    bins = x[:len(x)//8*8].reshape(-1, 8)
    level = np.sqrt(np.mean(bins**2, axis=1))
    edges = np.std(np.diff(bins, axis=1), axis=1)
    noise = np.percentile(level[:60], 80)
    gate = max(.003, 4*noise, .055*np.percentile(level, 98))
    bursts = np.flatnonzero((level >= gate) & (edges > max(.002, 4*np.median(edges[:60]))))
    if not len(bursts):
        raise ValueError('No clear release. Pause briefly, then say the word once close to the microphone.')
    release = int(bursts[0])
    if release < 60:
        raise ValueError('Leave a short silence before the word so the release can be found.')
    # A voiced vowel should repeat over several cycles. Verify the beginning
    # of each candidate window too, so a vowel later in it cannot hide a gap.
    for ms in range(release, min(release+181, len(level)-59)):
        if level[ms] < gate:
            continue
        frame = x[8*ms:8*ms+480]
        hz = fundamental(frame[:400])
        if not np.isfinite(hz):
            continue
        period = round(8000/hz)
        a = frame[:period]
        b = frame[period:2*period]
        if 2*(a@b)/(a@a+b@b+1e-12) < .58:
            continue
        if not np.isfinite(fundamental(frame[80:])):
            continue
        if ms-release < 5:
            raise ValueError('Release and voicing are hard to separate. Try again with a clear initial stop.')
        return release, ms
    raise ValueError('Could not separate the burst and a steady vowel. Say one word and sustain its vowel briefly.')


class Waveform(QWidget):
    moved = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 170)
        self.samples = None
        self.drag = None
        self.markers = (0, 0)
        self.setToolTip('Drag the blue release or orange voicing line to refine the estimate.')

    def show_clip(self, samples, rate, release):
        self.left = max(0, release-45)
        self.right = min(int(1000*len(samples)/rate), release+235)
        data = samples[round(self.left*rate/1000):round(self.right*rate/1000)]
        self.samples = data/max(.001, np.max(abs(data)))
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#f2f7f8'))
        p.setPen(QColor('#294767'))
        if self.samples is None:
            p.drawText(self.rect(), Qt.AlignCenter, 'Record a word to inspect the first part of the sound.')
            return
        width, mid = self.width()-80, self.height()//2
        scale = width/(self.right-self.left)
        x1, x2 = [40+round((ms-self.left)*scale) for ms in self.markers]
        p.fillRect(x1, 24, x2-x1, self.height()-50, QColor('#cfe9e2'))
        for ms in range(self.left, self.right+1, 40):
            x = 40+round((ms-self.left)*scale)
            label = f'{ms} ms'
            p.drawText(x-p.fontMetrics().horizontalAdvance(label)//2, self.height()-7, label)
        p.setPen(QColor('#52738e'))
        indices = np.linspace(0, len(self.samples), width+1, dtype=int)
        for x, (a,b) in enumerate(zip(indices, indices[1:]), 40):
            part = self.samples[a:max(a+1,b)]
            p.drawLine(x, mid-int(max(0,part.max())*(mid-28)),
                       x, mid-int(min(0,part.min())*(mid-28)))
        for x,color in ((x1,'#1764ac'),(x2,'#c34e18')):
            p.setPen(QPen(QColor(color), 2))
            p.drawLine(x, 9, x, self.height()-24)

    def time_at(self, event):
        return round(self.left+(event.x()-40)*(self.right-self.left)/(self.width()-80))

    def mousePressEvent(self, event):
        if self.samples is not None and event.button() == Qt.LeftButton:
            self.drag = min(range(2), key=lambda i: abs(self.markers[i]-self.time_at(event)))
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.moved.emit(self.drag, self.time_at(event))

    def mouseReleaseEvent(self, event):
        self.mouseMoveEvent(event)
        self.drag = None


class Aspiration(QWidget):
    def __init__(self, lab):
        super().__init__()
        self.lab = lab
        self.mic = None
        self.last = {}
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.capture)
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        layout.addLayout(top)
        self.words = QComboBox()
        for word, ipa in WORDS:
            self.words.addItem(f'{word}    /{ipa}/', word)
        top.addWidget(self.words, 1)
        self.listen = QPushButton('▶ Hear word')
        self.listen.clicked.connect(lambda: lab.play_key(self.words.currentData(), literal=True))
        top.addWidget(self.listen)
        self.next = QPushButton('Next word')
        self.next.clicked.connect(lambda: self.words.setCurrentIndex((self.words.currentIndex()+1)%len(WORDS)))
        top.addWidget(self.next)
        self.tip = QLabel('Release the consonant and start the vowel promptly. Try a smaller puff of air '
                          'on your second take. Compare the same word at the same pace.')
        self.tip.setObjectName('feedback')
        self.tip.setWordWrap(True)
        layout.addWidget(self.tip)
        self.chart = Waveform()
        layout.addWidget(self.chart, 1)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.times = []
        for label, color in (('Release', '#1764ac'), ('Voicing', '#c34e18')):
            title = QLabel(label)
            title.setStyleSheet(f'color:{color}; font-weight:bold')
            row.addWidget(title)
            spin = QSpinBox()
            spin.setSuffix(' ms')
            spin.valueChanged.connect(self.update_gap)
            row.addWidget(spin)
            self.times.append(spin)
        self.chart.moved.connect(lambda i, ms: self.times[i].setValue(ms))
        self.reset = QPushButton('Reset markers')
        self.reset.clicked.connect(self.restore)
        row.addWidget(self.reset)
        self.gap = QLabel()
        self.gap.setStyleSheet('font-size:18px; font-weight:bold')
        layout.addWidget(self.gap)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.record = QPushButton('Record 2 s')
        self.record.setObjectName('primary')
        self.record.clicked.connect(self.start)
        self.replay = QPushButton('Replay me')
        self.replay.clicked.connect(lambda: lab.play_pcm(self.fmt, bytes(self.raw)))
        for button in (self.record, self.replay):
            controls.addWidget(button)
        self.words.currentIndexChanged.connect(self.clear)
        self.clear()

    def clear(self):
        self.lab.stop_playback()
        self.chart.samples = self.chart.drag = None
        self.chart.update()
        for widget in (*self.times, self.reset, self.replay):
            widget.setEnabled(False)
        self.gap.setText('Voice onset time   —')
        self.note.setText('After pressing Record, pause briefly and say the word once.')

    def start(self):
        self.clear()
        try:
            self.mic, self.stream, self.fmt = devices.start_input(self.lab.audio_names[0])
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.raw = bytearray()
        self.ticks = 0
        for widget in (self.record, self.next, self.words, self.listen):
            widget.setEnabled(False)
        self.note.setText('Listening… Pause briefly, then say the word.')
        self.timer.start(50)

    def capture(self):
        if self.mic is None:
            return
        self.raw.extend(self.stream.readAll().data())
        self.ticks += 1
        if self.ticks < 40:
            return
        self.stop()
        self.replay.setEnabled(bool(self.raw))
        samples = np.frombuffer(devices.mono(self.raw, self.fmt.channelCount()), '<i2')/32768.
        try:
            self.detected = boundaries(samples, self.fmt.sampleRate())
        except ValueError as exc:
            self.note.setText(str(exc))
            return
        self.previous = self.last.get(self.words.currentData())
        self.chart.show_clip(samples, self.fmt.sampleRate(), self.detected[0])
        self.restore()
        self.note.setText('Check the blue release burst and orange start of repeating waves. Drag either line to adjust.')

    def restore(self):
        for spin, value in zip(self.times, self.detected):
            spin.blockSignals(True)
            spin.setEnabled(True)
            spin.setRange(self.chart.left, self.chart.right)
            spin.setValue(value)
            spin.blockSignals(False)
        self.reset.setEnabled(True)
        self.update_gap()

    def update_gap(self):
        release, voiced = [s.value() for s in self.times]
        self.times[0].setMaximum(voiced-1)
        self.times[1].setMinimum(release+1)
        self.chart.markers = (release, voiced)
        self.chart.update()
        gap = voiced-release
        self.last[self.words.currentData()] = gap
        label = 'Estimated' if self.chart.markers == self.detected else 'Adjusted'
        delta = '' if self.previous is None else f'    ·    {gap-self.previous:+d} ms vs previous take'
        self.gap.setText(f'{label} voice onset time   {gap} ms{delta}')

    def stop(self):
        self.timer.stop()
        if self.mic is not None:
            self.mic.stop()
            self.mic = None
            self.note.setText('Recording stopped.')
        for widget in (self.record, self.next, self.words, self.listen):
            widget.setEnabled(True)
