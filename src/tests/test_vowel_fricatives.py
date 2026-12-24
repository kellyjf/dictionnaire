import unittest
from unittest.mock import Mock, patch

import numpy as np
from PyQt5.QtCore import QByteArray

from voyelles.fricatives import center, spectrum
from voyelles.lab import QApplication, Lab, VoicingDialog, microphone_format


class SpectrumTests(unittest.TestCase):
    def test_energy_centers(self):
        rng = np.random.default_rng(4)
        for rate in (16000, 22050, 44100, 48000):
            x = rng.normal(0,.02,3*(rate//50))
            for hz in (3000, 6000):
                freq = np.fft.rfftfreq(len(x),1/rate)
                frame = np.fft.irfft(np.fft.rfft(x)*(abs(freq-hz)<650), n=len(x))
                power, error = spectrum(frame, rate)
                self.assertFalse(error)
                self.assertAlmostEqual(center(power),hz,delta=175)
                scaled, _ = spectrum(frame*2,rate)
                self.assertAlmostEqual(center(scaled),center(power))

    def test_unusable_frames(self):
        for frame in (np.zeros(960), np.ones(960), np.linspace(-.3,.3,960)):
            self.assertIsNone(spectrum(frame, 16000)[0])


class FricativePracticeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        with patch('voyelles.voicing.pack_paths',return_value=[]):
            self.dialog = VoicingDialog(self.lab)
        self.dialog.show()
        self.addCleanup(self.dialog.reject)
        self.panel = self.dialog.sibilants
        self.dialog.tabs.setCurrentWidget(self.panel)

    def test_pinning_and_replay(self):
        p = self.panel
        mic, stream = Mock(), Mock()
        fmt = microphone_format(16000)
        with patch('voyelles.voicing.devices.start_input', return_value=(mic,stream,fmt)):
            p.start.click()
        self.assertFalse(p.listen[0].isEnabled())
        data = np.random.default_rng(1).integers(-800,800,size=4000,dtype='<i2').tobytes()
        stream.readAll.return_value = QByteArray(data)
        for button in p.pins:
            self.dialog.read()
            self.assertTrue(button.isEnabled())
            button.click()
            self.assertFalse(button.isEnabled())
        self.assertIn('Shift',p.comparison.text())
        self.assertFalse(p.chart.grab().isNull())
        stream.readAll.return_value = QByteArray(bytes(8000))
        self.dialog.read()
        self.assertFalse(p.pins[0].isEnabled())
        self.assertIn('Quiet',p.status.text())
        self.dialog.tabs.setCurrentIndex(0)
        mic.stop.assert_called_once()
        self.assertTrue(p.replay.isEnabled())
        self.assertFalse(self.dialog.replay.isEnabled())
        self.lab.play_pcm = Mock()
        p.replay.click()
        self.lab.play_pcm.assert_called_once_with(fmt, data+data+bytes(8000))
        p.pair.setCurrentIndex(1)
        self.assertEqual(p.chart.saved,[None,None])
        self.assertEqual(p.words.count(),3)
        self.lab.play_key = Mock()
        p.listen[1].click()
        self.lab.play_key.assert_called_once_with('cage',literal=True)
