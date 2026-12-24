import unittest
from unittest.mock import Mock, patch

import numpy as np
from PyQt5.QtCore import QByteArray

from voyelles.lab import Lab, QApplication, microphone_format
from voyelles.voicing import analyze_frame, VoicingDialog, COLUMNS, BINS


class VoicingTests(unittest.TestCase):
    def test_noise_and_periodicity(self):
        rng = np.random.default_rng(42)
        for rate in (16000, 22050, 24000, 32000, 44100, 48000):
            frame = rng.normal(0, .01, 3*(rate//50))
            bands, score, status = analyze_frame(frame, rate)
            self.assertEqual(len(bands), BINS)
            self.assertLess(score, .4)
            self.assertEqual(status, 'Little voicing')
            for frequency in (100, 165, 255):
                pulses = frame.copy()
                pulses[::round(rate/frequency)] += .6
                _, score, status = analyze_frame(pulses, rate)
                self.assertGreater(score, .62)
                self.assertEqual(status, 'Voicing detected')

    def test_invalid_readings(self):
        self.assertEqual(analyze_frame(np.zeros(960), 16000)[1:], (None, 'Quiet'))
        self.assertEqual(analyze_frame(np.ones(960), 16000)[1:], (None, 'Clipping'))


class ConsonantPracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        with patch('voyelles.voicing.pack_paths', return_value=[]):
            self.dialog = VoicingDialog(self.lab)
        self.addCleanup(self.dialog.reject)
        self.dialog.show()
        self.mic, self.stream = Mock(), Mock()
        self.fmt = microphone_format(16000, 2)

    def start(self):
        with patch('voyelles.voicing.devices.start_input',return_value=(self.mic,self.stream,self.fmt)):
            self.dialog.start.click()

    def test_examples_and_playback(self):
        d = self.dialog
        self.lab.play_key = Mock()
        for i, word in enumerate(('poison', 'joue', 'vin')):
            d.pair.setCurrentIndex(i)
            self.assertEqual(d.words.count(), 3)
            d.listen[1].click()
            self.lab.play_key.assert_called_with(word, literal=True)
            d.next_pair.click()
            self.assertEqual(d.words.currentIndex(), 1)

    def test_rolling_buffer_and_replay(self):
        d = self.dialog
        self.start()
        self.assertFalse(d.listen[0].isEnabled())
        self.stream.readAll.return_value = QByteArray(bytes(16000*4*5))
        d.read()
        self.assertEqual(len(d.chart.columns), COLUMNS)
        self.assertFalse(d.chart.grab().isNull())
        self.assertIn('Quiet', d.status.text())
        self.stream.readAll.return_value = QByteArray()
        d.start.click()
        self.assertFalse(d.timer.isActive())
        self.assertTrue(d.listen[0].isEnabled())
        self.lab.play_pcm = Mock()
        d.replay.click()
        self.lab.play_pcm.assert_called_once_with(self.fmt, bytes(16000*4*4))
        self.mic.stop.assert_called_once()
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM vowel_attempts').fetchone()[0], 0)

    def test_no_input_and_close(self):
        self.start()
        self.stream.readAll.return_value = QByteArray()
        for _ in range(20):
            self.dialog.read()
        self.assertIn('No input', self.dialog.status.text())
        self.assertFalse(self.dialog.replay.isEnabled())
        self.start()
        self.dialog.reject()
        self.assertEqual(self.mic.stop.call_count, 2)
        self.assertFalse(self.dialog.timer.isActive())
