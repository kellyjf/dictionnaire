import unittest
import sys
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PyQt5.QtCore import QByteArray, QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtMultimedia import QAudio
from voyelles.shadowing import stretch, passage

from voyelles.lab import QApplication, Lab, microphone_format
from voyelles.rhythm import RhythmDialog, analyze, reference_command


def periodic(rate, period, seconds):
    # Numerical impulse fixtures with known intervals, never played.
    x = np.zeros(int(rate*seconds))
    x[::period] = .5
    return x


class PitchTests(unittest.TestCase):
    def test_pitch_and_pauses(self):
        for rate in (8000, 16000, 44100, 48000):
            signal = periodic(rate, round(rate/125), .6)
            t = analyze(np.r_[np.zeros(rate//5), signal, np.zeros(rate//4), signal, np.zeros(rate//4)], rate)
            self.assertAlmostEqual(t.median, 125, delta=2)
            self.assertAlmostEqual(t.duration, 1.45, delta=.04)
            self.assertEqual(len(t.pauses), 1)
            self.assertAlmostEqual(t.pauses[0][1]-t.pauses[0][0], .25, delta=.03)
            self.assertAlmostEqual(t.ending, .6, delta=.05)
            self.assertTrue(np.isnan(t.pitch[70]))

    def test_relative_pitch(self):
        low = analyze(periodic(16000, 128, 1), 16000)
        high = analyze(periodic(16000, 64, 1), 16000)
        self.assertAlmostEqual(high.median/low.median, 2, delta=.01)
        self.assertAlmostEqual(np.nanmedian(high.pitch), np.nanmedian(low.pitch), places=3)
        rise = analyze(np.r_[periodic(16000,128,.5), periodic(16000, 96,.5)],16000)
        self.assertGreater(np.nanmedian(rise.pitch[-30:])-np.nanmedian(rise.pitch[:30]), 4)

    def test_speeds_keep_pitch_and_channels(self):
        for rate in (8000, 16000, 44100, 48000):
            x = periodic(rate, round(rate/125), 1)
            raw = (np.column_stack([x, x])*32768).astype('<i2').tobytes()
            for speed in (.5, .75, .9, 1.):
                frames = np.frombuffer(stretch(raw, rate, 2, speed), '<i2').reshape(-1,2)
                self.assertEqual(len(frames), round(rate/speed))
                np.testing.assert_array_equal(frames[:,0], frames[:,1])
                self.assertAlmostEqual(analyze(frames[:,0]/32768.,rate).median, 125, delta=2)

    def test_trim_offset(self):
        x = np.r_[np.zeros(4000), periodic(16000,128,1), np.zeros(4000)]
        trace = analyze(x, 16000)
        fmt = microphone_format(16000)
        raw = (x*32768).astype('<i2').tobytes()
        data, start = passage(fmt, raw, trace, (0, .2), 1., 1.)
        self.assertEqual(start, 0)
        self.assertEqual(len(data), 6400)
        self.assertTrue(any(data))
        with self.assertRaises(ValueError):
            passage(fmt, raw, trace, (.8,1), 2., 1.)

    def test_rejections(self):
        for x in (np.zeros(16000), np.zeros(100), np.random.default_rng(0).normal(0,.01,16000)):
            with self.assertRaises(ValueError):
                analyze(x, 16000)


class RhythmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        self.dialog = RhythmDialog(self.lab)
        self.addCleanup(self.dialog.reject)
        self.dialog.show()

    def test_practice_actions(self):
        self.lab.show()
        self.assertIn('Pitch && rhythm', [action.text() for action in self.lab.more.menu().actions()])
        for tab in (1, 2, 0):
            self.lab.tabs.setCurrentIndex(tab)
            for button in (self.lab.more, self.lab.weak, self.lab.daily):
                self.assertEqual(button.isVisible(), tab == 0)

    def test_compare_and_render(self):
        d = self.dialog
        fmt = microphone_format(16000)
        for i, duration in enumerate((1., 1.5)):
            data = (periodic(16000, 128, duration)*32768).astype('<i2').tobytes()
            d.accept_audio(i, fmt, data)
        d.text.setText('Bonjour Paul !')
        self.assertIn('120 words/min',d.stats[0].text())
        self.assertIn('+0.50 s',d.note.text())
        self.assertFalse(d.chart.grab().isNull())
        d.align.click()
        self.assertFalse(d.chart.align)
        self.assertFalse(d.chart.grab().isNull())
        d.accept_audio(0, fmt, bytes(32000))
        self.assertIn('120 words/min',d.stats[0].text())

    def test_drag_loop_and_stop(self):
        d = self.dialog
        for i in range(2):
            raw = (periodic(16000, 128, 1+i)*32768).astype('<i2').tobytes()
            d.accept_audio(i, microphone_format(16000), raw)
        width = d.chart.width()-86
        QTest.mousePress(d.chart, Qt.LeftButton, pos=QPoint(52+width//4, 65))
        QTest.mouseRelease(d.chart, Qt.LeftButton, pos=QPoint(52+3*width//4, 65))
        np.testing.assert_allclose(d.chart.selection, [.25,.75], atol=.003)
        d.speed.setCurrentIndex(3)
        d.loop.setChecked(True)
        output, buffer = Mock(), Mock()
        output.state.return_value = QAudio.ActiveState
        output.error.return_value = QAudio.NoError
        output.processedUSecs.return_value = 700000
        buffer.atEnd.return_value = True
        with patch('voyelles.rhythm.devices.play',return_value=(output,buffer)) as play:
            d.compare.click()
            self.assertAlmostEqual(len(play.call_args.args[2])/32000, 1., delta=.01)
            d.playback_tick()
            self.assertAlmostEqual(d.chart.cursor_position[0], .5, delta=.01)
            output.state.return_value = QAudio.IdleState
            d.playback_tick()
            self.assertEqual(d.current, 1)
            self.assertAlmostEqual(len(play.call_args.args[2])/32000, 2., delta=.01)
            d.playback_tick()
            self.assertEqual(d.current, 0)
            self.assertEqual(play.call_count, 3)
            d.halt.click()
            self.assertFalse(d.clock.isActive())
            self.assertIsNone(d.player)
            d.clear.click()
            self.assertIsNone(d.chart.selection)
            d.loop.setChecked(False)
            d.buttons[2].click()
            d.playback_tick()
            self.assertFalse(d.clock.isActive())

    def test_voice_backends(self):
        path = Path('reference.wav')
        self.lab.speech = Mock()
        self.lab.speech.command.return_value = (sys.executable, ['-m','piper','-m','model.onnx','-f','-'])
        self.assertEqual(reference_command(self.lab,path)[1][-2:], ['-f',str(path)])
        self.lab.speech.command.return_value = ('spd-say', [])
        with self.assertRaises(ValueError):
            reference_command(self.lab,path)
        self.lab.speech = None
        self.lab.system_voice = Mock()
        voice = Mock()
        voice.name.return_value = 'Test French'
        self.lab.system_voice.voices.return_value = {'key':'Test French'}
        self.lab.system_voice.options = {'key':(None,voice)}
        with patch('voyelles.rhythm.sys.platform','darwin'):
            self.assertEqual(reference_command(self.lab,path)[1][1], 'Test French')

    def test_generate_and_replay(self):
        d = self.dialog
        self.assertFalse(d.generate.isEnabled())
        d.text.setText('Vous avez réservé ?')
        self.lab.speech = Mock()
        self.lab.speech.command.return_value = ('/usr/bin/say', ['-v','Audrey',' '])
        with patch('voyelles.rhythm.QProcess') as proc, patch.object(d,'read_wav',return_value=True), \
                patch.object(d,'play') as play:
            proc.return_value.state.return_value = proc.NotRunning
            d.generate.click()
            path = d.wav
            self.assertTrue(path.parent.exists())
            self.assertFalse(d.buttons[1].isEnabled())
            self.assertEqual(proc.return_value.start.call_args.args[1][:2], ['-v','Audrey'])
            proc.return_value.write.assert_called_once_with('Vous avez réservé ?\n'.encode())
            d.generated(d.process, True)
            play.assert_called_once_with(0)
            self.assertFalse(path.parent.exists())
            self.assertTrue(d.buttons[1].isEnabled())
            d.text.setText('Autre phrase')
            self.assertIn('changed', d.note.text())
            d.generate.click()
            d.cancel_generation()
            self.assertIsNone(d.process)
            self.assertFalse(d.wav.parent.exists())
            self.assertFalse(d.timeout.isActive())

    def test_failed_reference_retains_existing_audio(self):
        d = self.dialog
        d.text.setText('Bonjour')
        saved = d.audio[0] = (microphone_format(16000), bytes(100))
        with patch('voyelles.rhythm.QProcess') as proc, patch('voyelles.rhythm.reference_command',
                return_value=('missing', [])):
            proc.return_value.state.return_value = proc.NotRunning
            d.generate.click()
            d.generated(d.process, False)
            self.assertIs(d.audio[0], saved)
            self.assertTrue(d.buttons[2].isEnabled())
            self.assertFalse(d.wav.parent.exists())
            self.assertIn('Could not generate', d.note.text())

    def test_recording_cleanup(self):
        mic, stream = Mock(), Mock()
        stream.readAll.return_value = QByteArray(bytes(4000))
        d = self.dialog
        with patch('voyelles.rhythm.devices.start_input', return_value=(mic,stream,microphone_format(16000))):
            d.record(1)
            self.assertFalse(d.buttons[1].isEnabled())
            d.tick()
            d.finish()
            mic.stop.assert_called_once()
            self.assertFalse(d.timer.isActive())
            d.record(0)
            d.reject()
            self.assertEqual(mic.stop.call_count, 2)
