"""Local pitch and timing comparison for two recordings of the same sentence."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from typing import NamedTuple
import wave

import numpy as np
from .help import bind_help
from PyQt5.QtCore import QPointF, QProcess, Qt, QTimer, pyqtSignal
from PyQt5.QtMultimedia import QAudio
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
                             QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)

from . import devices
from .shadowing import passage

COLORS = ('#2164ad', '#c34e18')
NAMES = ('Reference', 'My voice')
LIMIT = 20


class Contour(NamedTuple):
    pitch: np.ndarray
    median: float
    pauses: list
    ending: float
    offset: float = 0.

    @property
    def duration(self):
        return len(self.pitch)/100


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return edges.reshape(-1, 2)


def fundamental(frame):
    """Normalized autocorrelation for a 50 ms frame at 8 kHz."""
    x = frame - frame.mean()
    energy = np.r_[0., np.cumsum(x*x)]
    lag = np.arange(15, 126)
    denom = energy[-lag-1] + energy[-1] - energy[lag]
    ac = np.correlate(x, x, 'full')[len(x)-1+lag]
    scores = 2*ac / np.maximum(denom, 1e-12)
    peaks = np.flatnonzero((scores[1:-1] > scores[:-2]) &
                           (scores[1:-1] >= scores[2:])) + 1
    if not len(peaks):
        return np.nan
    good = peaks[scores[peaks] >= max(.60, .9*scores[peaks].max())]
    if not len(good):
        return np.nan
    k = good[0]
    a, b, c = scores[k-1:k+2]
    return 8000 / (lag[k] + .5*(a-c)/(a-2*b+c))


def analyze(samples, rate):
    if not 8000 <= rate <= 96000 or not rate//4 <= len(samples) <= LIMIT*rate:
        raise ValueError('Use a 0.25–20 second recording at 8–96 kHz.')
    # Smooth before reducing to a common rate. Each bin represents 10 ms.
    if rate != 8000:
        t = np.arange(-48, 49)*7200/rate
        kernel = np.sinc(t)*np.hamming(len(t))
        samples = np.convolve(samples, kernel/kernel.sum(), mode='same')
        samples = np.interp(np.arange(0, len(samples), rate/8000), np.arange(len(samples)), samples)
    energy = samples[:len(samples)//80*80].reshape(-1, 80).std(axis=1)
    active = energy > max(.003, np.percentile(energy, 95)*.05)
    indices = np.flatnonzero(active)
    if len(indices) < 15:
        raise ValueError('Too little speech. Move closer or check the microphone in Audio.')
    start, end = indices[0], indices[-1]+1
    active = active[start:end]
    pauses = [(a/100, b/100) for a,b in runs(~active) if b-a >= 18]
    padded = np.pad(samples, 160)
    hz = np.full(len(active), np.nan)
    for i in np.flatnonzero(active):
        offset = (i+start)*80
        hz[i] = fundamental(padded[offset:offset+400])
    voiced = np.isfinite(hz)
    if voiced.sum() < 12:
        raise ValueError('No reliable pitch. Use clear, voiced speech with less background noise.')
    # Suppress isolated octave jumps without bridging unvoiced consonants.
    for a,b in runs(voiced):
        if b-a < 3:
            hz[a:b] = np.nan
        else:
            hz[a:b] = np.median(np.lib.stride_tricks.sliding_window_view(
                np.pad(hz[a:b], 2, mode='edge'), 5), axis=1)
    spans = runs(np.isfinite(hz))
    if not len(spans):
        raise ValueError('Pitch was intermittent. Try a steadier speaking voice.')
    median = float(np.nanmedian(hz))
    a, b = spans[-1]
    return Contour(12*np.log2(hz/median), median, pauses, (b-a)/100, start/100)


class PitchChart(QWidget):
    selected = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.traces = [None, None]
        self.align = True
        self.selection = self.drag = self.cursor_position = None
        self.setCursor(Qt.CrossCursor)
        self.setToolTip('Drag across the chart to select a passage. Click to clear.')
        self.setMinimumSize(560, 265)

    def fraction(self, event):
        return min(1., max(0., (event.x()-52)/(self.width()-86)))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and any(self.traces):
            self.drag = self.fraction(event)
            self.selection = None
            self.selected.emit()
            self.update()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            self.selection = tuple(sorted((self.drag, self.fraction(event))))
            self.update()

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.mouseMoveEvent(event)
            self.drag = None
            if self.selection[1]-self.selection[0] < .005:
                self.selection = None
            self.selected.emit()
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor('#f4f8f8'))
        width, height = self.width()-86, self.height()-116
        duration = max((t.duration for t in self.traces if t), default=1)
        scale = max([6]+[int(np.ceil(np.nanmax(abs(t.pitch))/3))*3 for t in self.traces if t])
        ink = QColor('#345067')
        p.setPen(ink)
        p.drawText(12, 19, 'Pitch relative to each speaker’s median (semitones)')
        for i in range(5):
            y = 32+i*height/4
            p.setPen(QColor('#91abb6' if i == 2 else '#d1e1e6'))
            p.drawLine(52, int(y), 52+width, int(y))
            p.setPen(ink)
            p.drawText(12, int(y)+5, '0' if i == 2 else f'{scale*(2-i)/2:+g}')
            tick = f'{i*25}%' if self.align else f'{duration*i/4:.1f}s'
            p.drawText(39+i*width//4, self.height()-9, tick)
        if not any(self.traces):
            p.drawText(self.rect(), Qt.AlignCenter, 'Load a WAV or record a sentence to see its pitch.')
        if self.selection:
            a, b = self.selection
            p.fillRect(52+round(a*width), 32, round((b-a)*width), height+46, QColor(0,119,101,40))
        if self.cursor_position is not None:
            fraction, index = self.cursor_position
            x = 52+round(width*fraction)
            p.setPen(QPen(QColor(COLORS[index]), 2, Qt.DashLine))
            p.drawLine(x, 32, x, height+46)
        for index, trace in enumerate(self.traces):
            if trace is None:
                continue
            factor = width/(trace.duration if self.align else duration)
            color = QColor(COLORS[index])
            p.setPen(QPen(color, 2.4))
            previous = None
            for i, pitch in enumerate(trace.pitch):
                if not np.isfinite(pitch):
                    previous = None
                    continue
                point = QPointF(52+(i+.5)*factor/100, 32+height*(1-pitch/scale)/2)
                if previous is not None:
                    p.drawLine(previous, point)
                previous = point
            y = height+55+index*16
            p.drawText(7, y+4, ('Ref', 'Me')[index])
            p.fillRect(52, y-3, round(trace.duration*factor), 6, QColor('#dce6ec'))
            for a,b in trace.pauses:
                p.fillRect(52+round(a*factor), y-3, max(1, round((b-a)*factor)), 6, color)


def reference_command(lab, path):
    """Resolve the configured voice. Sentence text travels only via standard input."""
    key = lab.voice_choice.currentData()
    if lab.speech is not None:
        command = lab.speech.command(key, '')
        if command:
            program, args = command
            if program == sys.executable and args[:2] == ['-m', 'piper'] and args[-2:] == ['-f', '-']:
                return program, [*args[:-1], str(path)]
            if program == '/usr/bin/say' and args[0] == '-v':
                voice = args[1]
            else:
                raise ValueError('This voice only supports playback. Select a Piper voice in Settings or open a WAV.')
        else:
            raise ValueError('No French voice found. Check Settings or open a WAV.')
    elif sys.platform == 'darwin':
        options = lab.system_voice.voices()
        if not options:
            raise ValueError('No French voice found. Check Settings or open a WAV.')
        selected = key if key in options else next(iter(options))
        voice = lab.system_voice.options[selected][1].name()
    else:
        raise ValueError('This system speech engine cannot export a reference. Open a WAV or record a speaker.')
    return '/usr/bin/say', ['-v', voice, '-o', str(path), '--data-format=LEI16@22050']


class RhythmDialog(QDialog):
    def __init__(self, lab):
        super().__init__(lab)
        self.lab = lab
        bind_help(self, 'rhythm')
        self.setWindowTitle('Pitch and rhythm · Voyelles')
        self.resize(820, 590)
        layout = QVBoxLayout(self)
        self.text = QLineEdit()
        self.text.setPlaceholderText('Enter a French sentence or paste a transcript')
        sentence = QHBoxLayout()
        layout.addLayout(sentence)
        sentence.addWidget(self.text, 1)
        self.generate = QPushButton('Generate reference')
        self.generate.setToolTip('Use the French voice selected in Settings and play the result')
        self.generate.setAutoDefault(False)
        self.generate.clicked.connect(self.create_reference)
        self.generate.setEnabled(False)
        sentence.addWidget(self.generate)
        self.process = self.temp = self.generated_text = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.cancel_generation)
        grid = QGridLayout()
        layout.addLayout(grid)
        self.audio = [None, None]
        self.buttons, self.stats = [], []
        self.mic = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        for i, name in enumerate(NAMES):
            title = QLabel(name)
            title.setStyleSheet(f'font-weight: bold; color: {COLORS[i]}')
            grid.addWidget(title, i, 0)
            for j, (label, action) in enumerate([('Open WAV…', self.load), ('Record', self.record),
                                                 ('▶ Play', self.play)]):
                button = QPushButton(label)
                button.setAutoDefault(False)
                button.clicked.connect(lambda _, n=i, fn=action: fn(n))
                grid.addWidget(button, i, j+1)
                self.buttons.append(button)
            self.buttons[-1].setEnabled(False)
            info = QLabel('No recording')
            info.setWordWrap(True)
            grid.addWidget(info, i, 4)
            self.stats.append(info)
        grid.setColumnStretch(4, 1)
        self.chart = PitchChart()
        layout.addWidget(self.chart, 1)
        self.align = QCheckBox('Align sentence lengths')
        self.align.setChecked(True)
        self.align.toggled.connect(self.redraw)
        options = QHBoxLayout()
        layout.addLayout(options)
        options.addWidget(self.align)
        options.addStretch()
        self.selection_label = QLabel('Drag on the chart to select a passage')
        options.addWidget(self.selection_label)
        self.chart.selected.connect(self.selection_changed)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        controls.addWidget(QLabel('Speed'))
        self.speed = QComboBox()
        for value in (100, 90, 75, 50):
            self.speed.addItem(f'{value}%', value/100)
        controls.addWidget(self.speed)
        self.loop = QCheckBox('Loop')
        controls.addWidget(self.loop)
        self.compare = QPushButton('▶ Reference → Me')
        self.compare.clicked.connect(lambda: self.play(0, both=True))
        self.compare.setEnabled(False)
        self.clear = QPushButton('Whole sentence')
        self.clear.setEnabled(False)
        self.clear.clicked.connect(self.clear_selection)
        self.halt = QPushButton('Stop playback')
        self.halt.setEnabled(False)
        self.halt.clicked.connect(self.stop_playback)
        for button in (self.compare, self.clear, self.halt):
            button.setAutoDefault(False)
            controls.addWidget(button)
        self.player = self.buffer = None
        self.queue = []
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.playback_tick)
        self.speed.currentIndexChanged.connect(self.stop_playback)
        layout.addWidget(QLabel('Gaps indicate untracked pitch. Colored bars mark quiet pauses of at least 180 ms.'))
        self.note = QLabel('Generate, record or open a reference, then say the same sentence.')
        self.note.setObjectName('feedback')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.close_button = close = QPushButton('Close')
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        layout.addWidget(close, alignment=Qt.AlignRight)
        self.text.textChanged.connect(self.update_stats)
        self.text.textChanged.connect(self.sentence_changed)

    def update_generate(self):
        self.generate.setEnabled(bool(self.text.text().strip()) and self.mic is None and self.process is None)

    def sentence_changed(self):
        self.update_generate()
        if self.generated_text is not None:
            if self.generated_text != self.text.text().strip():
                self.note.setText('The sentence changed. Generate a new reference to match it.')
            else:
                self.note.setText('The reference matches this sentence.')

    def create_reference(self):
        text = self.text.text().strip()
        if not text or self.process is not None or self.mic is not None:
            return
        if len(text) > 400 or len(text.splitlines()) > 1:
            self.note.setText('Choose a short sentence of at most 400 characters and 20 seconds.')
            return
        self.stop_playback()
        try:
            self.temp = TemporaryDirectory(prefix='voyelles-')
            self.wav = Path(self.temp.name)/'reference.wav'
            program, args = reference_command(self.lab, self.wav)
        except (OSError, ValueError) as exc:
            self.cleanup()
            self.note.setText(str(exc))
            return
        process = self.process = QProcess(self)
        self.text.setEnabled(False)
        self.compare.setEnabled(False)
        self.generate.setEnabled(False)
        for button in self.buttons:
            button.setEnabled(False)
        self.note.setText('Generating the reference locally…')
        process.finished.connect(lambda code, status: self.generated(process, code == 0 and status == QProcess.NormalExit))
        process.errorOccurred.connect(lambda error: self.generated(process, False)
                                      if error == QProcess.FailedToStart else None)
        self.timeout.start(45000)
        process.start(program, args)
        if self.process is process:
            process.write((text+'\n').encode('utf-8'))
            process.closeWriteChannel()

    def cleanup(self):
        self.timeout.stop()
        process, self.process = self.process, None
        if process is not None:
            if process.state() != QProcess.NotRunning:
                process.kill()
                process.waitForFinished(1000)
            process.deleteLater()
        if self.temp is not None:
            self.temp.cleanup()
            self.temp = None
        self.text.setEnabled(True)
        self.restore_buttons()

    def cancel_generation(self):
        self.cleanup()
        self.note.setText('Reference generation timed out. Try a shorter sentence or another voice.')

    def generated(self, process, success):
        if self.process is not process:
            return
        try:
            if not success:
                self.note.setText('Could not generate a reference. Check the selected voice or open a WAV.')
            elif self.read_wav(0, str(self.wav)):
                self.generated_text = self.text.text().strip()
                self.play(0)
        finally:
            self.cleanup()

    def restore_buttons(self):
        for j, button in enumerate(self.buttons):
            button.setEnabled(j%3 != 2 or self.audio[j//3] is not None)
        self.update_generate()
        self.compare.setEnabled(all(self.audio))

    def redraw(self, enabled):
        self.clear_selection()
        self.chart.align = enabled
        self.chart.update()

    def update_stats(self):
        words = sum(any(c.isalnum() for c in token) for token in self.text.text().split())
        for i, trace in enumerate(self.chart.traces):
            if trace:
                pace = f' · {60*words/trace.duration:.0f} words/min' if words else ''
                pauses = '1 pause' if len(trace.pauses) == 1 else f'{len(trace.pauses)} pauses'
                self.stats[i].setText(f'{trace.duration:.2f} s · {trace.median:.0f} Hz median{pace}\n'
                                      f'{pauses} · final voiced stretch {trace.ending:.2f} s')

    def accept_audio(self, i, fmt, data):
        try:
            samples = np.frombuffer(devices.mono(data, fmt.channelCount()), '<i2')/32768.
            trace = analyze(samples, fmt.sampleRate())
        except ValueError as error:
            self.note.setText(str(error))
            return
        if i == 0:
            self.generated_text = None
        self.audio[i] = (fmt, data)
        self.compare.setEnabled(all(self.audio))
        self.clear_selection()
        self.chart.traces[i] = trace
        self.buttons[3*i+2].setEnabled(True)
        self.chart.update()
        self.update_stats()
        ref, mine = self.chart.traces
        if ref and mine:
            self.note.setText(f'Your sentence length differs by {mine.duration-ref.duration:+.2f} s. '
                              f'Your final voiced stretch differs by {mine.ending-ref.ending:+.2f} s.')
        else:
            self.note.setText('Add the other recording to compare timing and pitch.')
        return True

    def load(self, i):
        path, _ = QFileDialog.getOpenFileName(self, 'Open a spoken sentence', '', 'WAV (*.wav)')
        if not path:
            return
        self.stop_playback()
        self.read_wav(i, path)

    def read_wav(self, i, path):
        try:
            with wave.open(path, 'rb') as f:
                if (f.getsampwidth()!=2 or f.getnchannels() not in (1,2) or
                        not 8000 <= f.getframerate() <= 96000 or f.getnframes() > LIMIT*f.getframerate()):
                    raise ValueError()
                fmt = devices.pcm_format(f.getframerate(), f.getnchannels())
                data = f.readframes(f.getnframes())
        except (OSError, EOFError, ValueError, wave.Error):
            self.note.setText('Choose a mono or stereo 16-bit PCM WAV up to 20 seconds at 8–96 kHz.')
            return
        return self.accept_audio(i, fmt, data)

    def clear_selection(self):
        self.chart.selection = None
        self.selection_changed()

    def selection_changed(self):
        self.stop_playback()
        selected = self.chart.selection
        self.clear.setEnabled(bool(selected))
        if selected:
            scale = 100 if self.chart.align else max(t.duration for t in self.chart.traces if t)
            unit = '%' if self.chart.align else ' s'
            self.selection_label.setText(f'Passage   {selected[0]*scale:.2f} – {selected[1]*scale:.2f}{unit}')
        else:
            self.selection_label.setText('Drag on the chart to select a passage')

    def stop_playback(self):
        self.clock.stop()
        if self.player is not None:
            self.player.stop()
            self.player = self.buffer = None
        self.queue.clear()
        self.chart.cursor_position = None
        self.chart.update()
        self.halt.setEnabled(False)
        self.lab.stop_playback()

    def play(self, i, both=False):
        self.stop_playback()
        self.factor = self.speed.currentData()
        try:
            for index in ((0, 1) if both else (i,)):
                fmt, raw = self.audio[index]
                trace = self.chart.traces[index]
                span = trace.duration if self.chart.align else max(t.duration for t in self.chart.traces if t)
                data, start = passage(fmt, raw, trace, self.chart.selection, span, self.factor)
                self.queue.append((index, fmt, data, start, span))
        except ValueError as error:
            self.stop_playback()
            self.note.setText(str(error))
            return
        self.current = 0
        self.start_track()

    def start_track(self):
        _, fmt, data, _, _ = self.queue[self.current]
        try:
            self.player, self.buffer = devices.play(self.lab.audio_names[1], fmt, data)
        except ValueError as error:
            self.stop_playback()
            self.note.setText(str(error))
            return
        self.halt.setEnabled(True)
        self.clock.start(35)

    def playback_tick(self):
        if self.player is None:
            return
        state = self.player.state()
        if state == QAudio.IdleState and self.buffer.atEnd():
            self.player.stop()
            self.player = self.buffer = None
            self.chart.cursor_position = None
            self.current += 1
            if self.current == len(self.queue):
                if not self.loop.isChecked():
                    self.stop_playback()
                    return
                self.current = 0
            self.start_track()
        elif state == QAudio.StoppedState or self.player.error() in (QAudio.FatalError, QAudio.IOError):
            self.stop_playback()
            self.note.setText('Playback stopped. Check the output device in Audio.')
        else:
            index, _, _, start, span = self.queue[self.current]
            # devices.play adds 200 ms of silence before every clip.
            elapsed = self.player.processedUSecs()/1e6 - .2
            position = start + elapsed*self.factor
            end = min(self.chart.traces[index].duration,
                      span*self.chart.selection[1] if self.chart.selection else span)
            self.chart.cursor_position = ((position/span, index)
                                          if elapsed >= 0 and 0 <= position <= end else None)
        self.chart.update()

    def record(self, i):
        if self.mic is not None:
            self.finish()
            return
        self.stop_playback()
        try:
            self.mic, self.stream, self.fmt = devices.start_input(self.lab.audio_names[0])
        except ValueError as error:
            self.note.setText(str(error))
            return
        self.index = i
        self.compare.setEnabled(False)
        self.generate.setEnabled(False)
        self.raw = bytearray()
        self.ticks = 0
        for j, button in enumerate(self.buttons):
            button.setEnabled(j == 3*i+1)
        self.buttons[3*i+1].setText('Stop')
        self.note.setText('Recording… Press Stop when finished.')
        self.timer.start(100)

    def tick(self):
        self.raw.extend(self.stream.readAll().data())
        self.ticks += 1
        self.note.setText(f'Recording {NAMES[self.index]} · {self.ticks/10:.1f} / {LIMIT} s')
        if self.ticks >= LIMIT*10:
            self.finish()

    def finish(self):
        self.raw.extend(self.stream.readAll().data())
        self.stop()
        self.restore_buttons()
        self.buttons[3*self.index+1].setText('Record')
        size = LIMIT*self.fmt.sampleRate()*2*self.fmt.channelCount()
        self.accept_audio(self.index, self.fmt, bytes(self.raw[:size]))
        self.raw.clear()

    def stop(self):
        self.timer.stop()
        if self.mic is not None:
            self.mic.stop()
            self.mic = None

    def done(self, result):
        self.stop()
        self.cleanup()
        self.stop_playback()
        super().done(result)
