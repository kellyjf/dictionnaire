"""Whole-sentence rehearsal. One in-memory take, never saved or scored."""
from pathlib import Path
import sys

import numpy as np

from PyQt5.QtCore import QElapsedTimer, QProcess, QTimer, Qt
from PyQt5.QtWidgets import QApplication, QDialog, QLabel, QLineEdit, QShortcut, QSizePolicy, QVBoxLayout

from desktop_style import caption, icon
from mission_views import button, row, tr
from voyelles import devices

LIMIT = 12
HELPER = Path(sys.prefix) / 'bin' / 'missions-dictate' if sys.platform == 'darwin' else None


def dictation_pcm(fmt, data):
    """Convert a Qt take to 16 kHz mono PCM, retaining the original for playback."""
    mono = devices.mono(data, fmt.channelCount())
    rate = fmt.sampleRate()
    if rate == 16000:
        return mono
    samples = np.frombuffer(mono, '<i2')
    width = round(rate / 16000)
    if width > 1:
        samples = np.convolve(samples, np.ones(width) / width, 'same')
    positions = np.arange(round(len(samples) * 16000 / rate)) * rate / 16000
    return np.interp(positions, np.arange(len(samples)), samples).astype('<i2').tobytes()


class SentenceRecorder(QDialog):
    """Keep the microphone, the student's playback and the model mutually exclusive."""

    def __init__(self, prompt, example, speak, silence, parent, *, single_clause=False):
        super().__init__(parent)
        self.example, self.speak, self.silence = example, speak, silence
        self.revealed = False
        self.submitted = ''
        self.worker = None
        self.timeout = QTimer(self, singleShot=True, interval=15000)
        self.timeout.timeout.connect(self.expired)
        self.mic = self.stream = self.output = self.buffer = self.take = None
        self.raw = bytearray()
        self.elapsed = QElapsedTimer()
        self.poll = QTimer(self, interval=60)
        self.poll.timeout.connect(self.capture)
        self.deadline = QTimer(self, singleShot=True, interval=LIMIT*1000)
        self.deadline.timeout.connect(self.finish_take)
        self.pause = QTimer(self, singleShot=True, interval=150)
        self.pause.timeout.connect(self.play_example)
        QApplication.instance().applicationStateChanged.connect(self.app_state)
        self.setWindowTitle(tr('La phrase à voix haute', 'Say the whole sentence'))
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 16)
        box.setSpacing(12)
        self.phrase = QLabel(prompt, wordWrap=True, textFormat=Qt.PlainText)
        self.phrase.setStyleSheet('background:#dcebf8; color:#153a4b; font-size:22px;'
                                  'font-weight:600; border-radius:8px; padding:16px')
        box.addWidget(self.phrase)
        self.meter = devices.LevelMeter()
        self.meter.setAccessibleName(tr('Niveau du micro', 'Microphone level'))
        box.addWidget(self.meter)
        self.status = QLabel(wordWrap=True, textFormat=Qt.PlainText)
        self.status.setMinimumHeight(self.fontMetrics().height()*2+4)
        self.status.setText(tr('Micro coupé. Choisissez Enregistrer puis dites la phrase entière.',
                               'Microphone off. Choose Record, then say the whole sentence.')
                            + f'   ·   {LIMIT} s max')
        box.addWidget(self.status)
        self.record = button(self, tr('Enregistrer','Record'), self.toggle, 'microphone', primary=True)
        self.mine = button(self, tr('Ma voix','My voice'), self.play_take, 'sound')
        self.model = button(self, tr('Exemple','Example'), self.play_example, 'sound')
        self.compare = button(self, tr('Comparer','Compare'), lambda: self.play_take(True), 'pairs')
        self.transcribe = button(self, tr('Transcrire','Transcribe'), self.dictate)
        self.text = QLineEdit()
        self.text.setMaxLength(500)
        self.text.setPlaceholderText(tr('Transcription locale à relire', 'Review the local transcript'))
        self.text.setAccessibleName(self.text.placeholderText())
        self.use_text = button(self, tr('Utiliser','Use text'), self.submit)
        self.use_text.setAutoDefault(False)
        self.text.textChanged.connect(self.controls)
        available = bool(HELPER and HELPER.is_file())
        close = button(self, tr('Fermer','Close'), self.reject)
        for control, key in ((self.record,'R'), (self.mine,'M'), (self.model,'E'), (self.compare,'C'),
                             (self.transcribe,'T')):
            control.setAutoDefault(False)
            if control is self.transcribe and not available:
                continue
            shortcut = QShortcut(key, self)
            shortcut.setAutoRepeat(False)
            shortcut.activated.connect(control.click)
            control.setToolTip(control.text()+'  ·  '+key)
        close.setAutoDefault(False)
        close.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.compare.setToolTip(tr('Ma voix puis l’exemple', 'My voice then the example')+'  ·  C')
        row(box, self.record, self.mine, self.model, self.compare)
        if available:
            row(box, self.transcribe, self.text, self.use_text)
            self.use_text.setVisible(prompt != example)
        else:
            self.transcribe.hide()
            self.text.hide()
            self.use_text.hide()
        guide = caption(tr('Comparer joue votre voix puis l’exemple. La prise est effacée à la fermeture.',
                           'Compare plays your voice, then the example. Closing erases the take.'))
        guide.setWordWrap(True)
        row(box, guide, close)
        if single_clause:
            self.setWindowTitle(tr('Dicter une proposition', 'Dictate a clause'))
            self.status.setText(tr('Micro coupé. Enregistrez une proposition puis choisissez Transcrire.',
                                   'Microphone off. Record one clause, then choose Transcribe.'))
            self.use_text.show()
            guide.setText(tr('Relisez la transcription. Utiliser la copie dans votre brouillon privé.',
                             'Review the transcript. Use text copies it into your private draft.'))
        self.controls()
        self.resize(625, 350 if available else 310)

    def controls(self):
        recording = self.mic is not None
        label = (tr('Arrêter', 'Stop') if recording else
                 tr('Réessayer', 'Try again') if self.take else tr('Enregistrer', 'Record'))
        self.record.setText(label)
        self.record.setAccessibleName(label)
        self.record.setToolTip(label+'  ·  R')
        self.record.setIcon(icon('stop' if recording else 'microphone', '#ffffff'))
        self.mine.setEnabled(not recording and bool(self.take))
        self.model.setEnabled(not recording and bool(self.speak))
        self.compare.setEnabled(self.mine.isEnabled() and self.model.isEnabled())
        self.transcribe.setEnabled(self.mine.isEnabled() and self.worker is None)
        self.text.setEnabled(self.transcribe.isEnabled())
        self.use_text.setEnabled(self.text.isEnabled() and bool(self.text.text().strip()))

    def app_state(self, state):
        if state != Qt.ApplicationActive and self.mic is not None:
            self.finish_take()

    def toggle(self):
        if not self.isVisible():
            return
        if self.mic is not None:
            self.finish_take()
            return
        self.stop_worker()
        self.stop_playback()
        self.meter.clear_level()
        try:
            self.mic, self.stream, self.fmt = devices.start_input('')
        except (OSError, ValueError):
            self.status.setText(tr('Micro indisponible. Vérifiez le branchement et l’autorisation du micro.',
                                   'Microphone unavailable. Check your input device and microphone permission.'))
            return
        self.raw.clear()
        self.elapsed.start()
        self.deadline.start()
        self.poll.start()
        self.controls()
        self.capture()

    def capture(self):
        if self.mic is None:
            return
        if self.mic.error() != devices.QAudio.NoError:
            self.stop_input()
            self.status.setText(tr('Micro interrompu. Vérifiez la connexion et réessayez.',
                                   'Microphone interrupted. Check the connection and try again.'))
            return
        data = bytes(self.stream.readAll())
        self.raw.extend(data)
        samples = np.frombuffer(data, '<i2', count=len(data)//2)
        peak = np.max(np.abs(samples.astype(float)))/32768 if len(samples) else 0
        self.meter.show_level(peak)
        self.status.setText(tr('Enregistrement en cours. Parlez puis choisissez Arrêter.',
                               'Recording. Speak now, then choose Stop.') +
                            f'   ·   {self.elapsed.elapsed()/1000:.1f} / {LIMIT} s')

    def stop_input(self):
        self.poll.stop()
        self.deadline.stop()
        if self.mic is not None:
            self.mic.stop()
            self.mic = self.stream = None
        self.raw.clear()
        self.controls()

    def finish_take(self):
        self.capture()
        if self.mic is None:
            return
        if self.fmt.durationForBytes(len(self.raw)) < 250000 or self.meter.peak < -50:
            message = tr('Prise trop courte ou trop faible. Vérifiez le micro et réessayez.',
                         'Too short or too quiet. Check your microphone and try again.')
            if self.take:
                message += tr(' Prise précédente conservée.', ' Previous take kept.')
        else:
            self.take = self.fmt, bytes(self.raw)
            self.text.clear()
            message = tr('Micro coupé. Écoutez votre prise ou comparez les deux voix.',
                         'Microphone off. Replay your take or compare both voices.')
        self.stop_input()
        self.status.setText(message)

    def stop_playback(self):
        self.pause.stop()
        if self.output is not None:
            output, self.output = self.output, None
            output.stop()
            self.buffer.close()
            self.buffer = None
        if self.silence:
            self.silence()

    def play_take(self, compare=False):
        if not self.take or self.mic is not None:
            return
        self.stop_playback()
        try:
            self.output, self.buffer = devices.play('', *self.take)
        except (OSError, ValueError):
            self.status.setText(tr('Lecture impossible. Vérifiez la sortie audio.',
                                   'Playback failed. Check your audio output.'))
            return
        self.then_example = compare
        self.output.stateChanged.connect(self.playback_state, Qt.QueuedConnection)
        self.status.setText(tr('Votre voix puis l’exemple…', 'Your voice, then the example…') if compare
                            else tr('Votre voix…', 'Your voice…'))

    def playback_state(self, state):
        if (self.output is None or self.sender() is not self.output or
                state not in (devices.QAudio.IdleState, devices.QAudio.StoppedState)):
            return
        self.stop_playback()
        if state == devices.QAudio.StoppedState:
            self.status.setText(tr('Lecture interrompue.', 'Playback interrupted.'))
        elif self.then_example:
            self.pause.start()
        else:
            self.status.setText(tr('Prise terminée. Réécoutez ou réessayez.', 'Replay finished. Listen again or retry.'))

    def play_example(self):
        if not self.isVisible() or not self.speak or self.mic is not None:
            return
        self.stop_playback()
        if self.phrase.text() != self.example:
            self.revealed = True
            self.phrase.setText(self.example)
        self.status.setText(tr('Exemple en français. Comparez le rythme et le verbe.',
                               'French example. Listen for the rhythm and the verb.'))
        self.speak(self.example)

    def dictate(self):
        """Send only the student's audio, never the model answer, through a local pipe."""
        if not HELPER or not self.take or self.worker or self.mic is not None:
            return
        self.stop_playback()
        self.worker = QProcess(self)
        self.worker.finished.connect(self.transcribed)
        self.worker.errorOccurred.connect(self.worker_error)
        self.controls()
        self.status.setText(tr('Transcription en français sur ce Mac…', 'Transcribing French on this Mac…'))
        self.timeout.start()
        self.worker.start(str(HELPER), [])
        if self.worker:
            self.worker.write(dictation_pcm(*self.take))
            self.worker.closeWriteChannel()

    def stop_worker(self):
        self.timeout.stop()
        if self.worker:
            worker, self.worker = self.worker, None
            if worker.state() != QProcess.NotRunning:
                worker.kill()
                worker.waitForFinished(500)
            worker.deleteLater()
            self.controls()

    def expired(self):
        self.stop_worker()
        self.status.setText(tr('Transcription trop longue. Réessayez.', 'Transcription timed out. Try again.'))

    def worker_error(self, error):
        if self.worker and self.sender() is self.worker:
            self.stop_worker()
            self.status.setText(tr('Transcription indisponible. Vous pouvez réécouter la prise.',
                                   'Transcription unavailable. You can still replay the take.'))

    def transcribed(self, code, status):
        if self.sender() is not self.worker or not self.worker:
            return
        words = bytes(self.worker.readAllStandardOutput()).decode('utf-8', 'replace').strip()
        self.stop_worker()
        if code == 2:
            message = tr('Modèle français absent. Vérifiez la dictée française dans Réglages Système.',
                         'No French model installed. Check French Dictation in System Settings.')
        elif code or status != QProcess.NormalExit or not words:
            message = tr('Aucune transcription. Réessayez avec la phrase entière.',
                         'No transcript. Try saying the whole sentence.')
        else:
            self.text.setText(words)
            self.text.setCursorPosition(0)
            message = tr('Relisez et corrigez le texte. La dictée peut confondre « ai » et « aie ».',
                         'Review and edit the text. Dictation can confuse ai and aie.')
        self.status.setText(message)

    def submit(self):
        self.submitted = self.text.text().strip()
        self.accept()

    def hideEvent(self, event):
        self.stop_worker()
        self.take = None
        self.text.clear()
        self.stop_input()
        self.stop_playback()
        super().hideEvent(event)
