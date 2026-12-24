"""Qt audio selection and an isolated, unscored microphone check."""
import numpy as np
from .help import bind_help
from PyQt5.QtCore import QBuffer, QIODevice, QTimer, Qt, QRect
from PyQt5.QtGui import QPainter, QColor
from PyQt5.QtMultimedia import QAudio, QAudioDeviceInfo, QAudioFormat, QAudioInput, QAudioOutput
from PyQt5.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                             QProgressBar, QPushButton, QVBoxLayout)


def pcm_format(rate, channels=1):
    fmt = QAudioFormat()
    fmt.setCodec('audio/pcm')
    fmt.setChannelCount(channels)
    fmt.setSampleType(QAudioFormat.SignedInt)
    fmt.setSampleSize(16)
    fmt.setByteOrder(QAudioFormat.LittleEndian)
    fmt.setSampleRate(rate)
    return fmt


def selected_device(mode, name):
    if name:
        for device in QAudioDeviceInfo.availableDevices(mode):
            if device.deviceName() == name:
                return device
        raise ValueError('Selected device disconnected. Open Audio to choose another device.')
    device = (QAudioDeviceInfo.defaultInputDevice() if mode == QAudio.AudioInput
              else QAudioDeviceInfo.defaultOutputDevice())
    if device.isNull():
        raise ValueError('No default audio device. Check connections and permissions, then open Audio.')
    return device


def start_input(name):
    device = selected_device(QAudio.AudioInput, name)
    for channels in (1, 2):
        for rate in (48000, 44100, 16000, 32000, 24000, 22050):
            fmt = pcm_format(rate, channels)
            if device.isFormatSupported(fmt):
                mic = QAudioInput(device, fmt)
                stream = mic.start()
                if stream is None or mic.error():
                    mic.stop()
                    raise ValueError('Microphone could not start. Check privacy permissions and the selected input.')
                return mic, stream, fmt
    raise ValueError('No compatible 16-bit microphone format. Try another input in Audio.')


def mono(data, channels):
    if channels == 1:
        return data
    x = np.frombuffer(data, '<i2', count=len(data)//4*2).reshape(-1, 2)
    return x.mean(axis=1).astype('<i2').tobytes()


def output_format(device, fmt, data):
    if device.isFormatSupported(fmt):
        return fmt, data
    for rate in dict.fromkeys([fmt.sampleRate(), 48000, 44100, 16000]):
        for channels in (2, 1):
            candidate = pcm_format(rate, channels)
            if not device.isFormatSupported(candidate):
                continue
            x = np.frombuffer(mono(data, fmt.channelCount()), '<i2')
            if not len(x):
                raise ValueError('No audio to play.')
            if rate != fmt.sampleRate():
                x = np.interp(np.arange(round(len(x)*rate/fmt.sampleRate()))*fmt.sampleRate()/rate,
                              np.arange(len(x)), x)
            return candidate, np.repeat(x, channels).astype('<i2').tobytes()
    raise ValueError('Output does not support 16-bit PCM. Choose another device in Audio.')


def play(name, fmt, data):
    device = selected_device(QAudio.AudioOutput, name)
    fmt, data = output_format(device, fmt, data)
    buffer = QBuffer()
    if not data:
        raise ValueError('No audio to play.')
    # Pad playback only. Keep recorded samples and analysis unchanged.
    buffer.setData(bytes(fmt.bytesForDuration(200_000)) + bytes(data)
                   + bytes(fmt.bytesForDuration(300_000)))
    buffer.open(QIODevice.ReadOnly)
    output = QAudioOutput(device, fmt)
    output.start(buffer)
    if output.error():
        output.stop()
        raise ValueError('Output could not start. Check your speakers or choose another device.')
    return output, buffer


class LevelMeter(QProgressBar):
    """Show live input against a fixed scale and hold the loudest peak."""
    def __init__(self):
        super().__init__()
        self.setAccessibleName('Microphone level')
        self.setRange(-60, 0)
        self.setFormat('%v dBFS')
        self.setFixedHeight(26 + self.fontMetrics().height())
        self.clear_level()

    def clear_level(self):
        self.peak = -60
        self.setValue(-60)
        self.update()

    def show_level(self, amplitude):
        level = round(20*np.log10(max(.001, amplitude)))
        self.peak = max(self.peak, level)
        self.setValue(level)

    def paintEvent(self, event):
        painter = QPainter(self)
        ink = self.palette().windowText().color()
        def x(db):
            return round(self.width() * (60 + db) / 60)

        for low, high, color in [(-60, -36, '#72849a'), (-36, -6, '#159769'),
                                 (-6, -2, '#e7a020'), (-2, 0, '#df4545')]:
            tint = QColor(color)
            tint.setAlpha(65)
            painter.fillRect(x(low), 0, x(high)-x(low), 18, tint)
            if self.value() > low:
                painter.fillRect(x(low), 0, x(min(high, self.value()))-x(low), 18, QColor(color))
        if self.peak > -60:
            painter.fillRect(x(self.peak)-2, 0, 2, 20, ink)
        painter.setPen(ink)
        for db, label in [(-60, '−60'), (-36, '−36'), (-18, '−18'), (-6, '−6'), (0, '0')]:
            width = self.fontMetrics().horizontalAdvance(label) + 4
            left = min(self.width()-width, max(0, x(db)-width//2))
            painter.drawText(QRect(left, 21, width, self.height()-21), Qt.AlignCenter, label)


class DeviceDialog(QDialog):
    def __init__(self, parent, names):
        super().__init__(parent)
        bind_help(self, 'audio')
        self.setWindowTitle('Audio devices')
        self.setMinimumWidth(490)
        layout = QVBoxLayout(self)
        devices = QFormLayout()
        layout.addLayout(devices)
        self.boxes = []
        for label, mode, name in zip(('Microphone', 'Output'), (QAudio.AudioInput, QAudio.AudioOutput), names):
            box = QComboBox()
            box.addItem('System default', '')
            for device in QAudioDeviceInfo.availableDevices(mode):
                box.addItem(device.deviceName(), device.deviceName())
            if name and box.findData(name) < 0:
                box.addItem(name + ' (disconnected)', name)
            box.setCurrentIndex(box.findData(name))
            self.boxes.append(box)
            devices.addRow(label, box)
        self.meter = LevelMeter()
        self.level_text = QLabel('Mic level  ·  Aim for green while speaking')
        layout.addWidget(self.level_text)
        layout.addWidget(self.meter)
        self.message = QLabel('Record a two-second test, then play it through the selected output. No test audio is saved.')
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.buttons = []
        for title, callback in [('Test mic', self.record), ('Play test', self.replay),
                                ('Cancel', self.reject), ('Use devices', self.accept)]:
            btn = QPushButton(title)
            btn.clicked.connect(callback)
            row.addWidget(btn)
            self.buttons.append(btn)
        self.buttons[1].setEnabled(False)
        self.test_output = QPushButton('Test voice')
        row.insertWidget(2, self.test_output)
        self.test_output.clicked.connect(self.test_voice)
        self.mic = self.output = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.read)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(self.finish_test)
        self.boxes[0].currentIndexChanged.connect(self.invalidate)

    def invalidate(self):
        self.buttons[1].setEnabled(False)
        self.meter.clear_level()
        self.level_text.setText('Mic level  ·  Aim for green while speaking')

    def names(self):
        return tuple(box.currentData() for box in self.boxes)

    def test_voice(self):
        if self.output:
            self.output.stop()
        self.message.setText('Listen for “Bonjour”. System voices may use the default audio output.')

    def record(self):
        self.parent().stop_playback()
        self.invalidate()
        if self.output:
            self.output.stop()
        try:
            self.mic, self.stream, self.fmt = start_input(self.names()[0])
        except ValueError as exc:
            self.message.setText(str(exc))
            return
        self.raw = bytearray()
        self.peak = 0
        for widget in (*self.boxes, self.buttons[0], self.buttons[3], self.test_output):
            widget.setEnabled(False)
        self.message.setText('Speak now. Hold a comfortable vowel.')
        self.timer.start(75)
        self.deadline.start(2000)

    def read(self):
        data = self.stream.readAll().data()
        self.raw.extend(data)
        if len(data) >= 2:
            samples = np.frombuffer(data, '<i2', count=len(data)//2)
            peak = np.max(np.abs(samples.astype(float)))/32768
            self.peak = max(self.peak, peak)
            self.meter.show_level(peak)
        else:
            self.meter.show_level(0)
        self.level_text.setText(f'Mic level  {self.meter.value()} dBFS     ·     Peak  {self.meter.peak} dBFS')

    def finish_test(self):
        self.timer.stop()
        self.read()
        self.mic.stop()
        self.mic = None
        for widget in (*self.boxes, self.buttons[0], self.buttons[3], self.test_output):
            widget.setEnabled(True)
        self.buttons[1].setEnabled(bool(self.raw))
        self.meter.show_level(self.peak)
        self.level_text.setText(f'Peak  {self.meter.peak} dBFS     ·     Aim for green while speaking')
        if self.peak < .015:
            self.message.setText('Very little input. Check mute, microphone permissions and input level.')
        elif self.peak >= .995:
            self.message.setText('Near maximum level. Move back or reduce input gain.')
        else:
            self.message.setText('Signal detected. Choose Play test and listen for clear speech.')

    def replay(self):
        self.parent().stop_playback()
        if self.output:
            self.output.stop()
        try:
            self.output, self.buffer = play(self.names()[1], self.fmt, bytes(self.raw))
            self.message.setText('Playing the microphone test on the selected output.')
        except ValueError as exc:
            self.message.setText(str(exc))

    def done(self, result):
        self.timer.stop()
        self.deadline.stop()
        for device in (self.mic, self.output):
            if device:
                device.stop()
        super().done(result)
