import unittest
from unittest.mock import Mock, patch

import numpy as np
from PyQt5.QtCore import QByteArray, QPoint, Qt
from PyQt5.QtTest import QTest

from voyelles.aspiration import boundaries
from voyelles.lab import Lab, QApplication, microphone_format
from voyelles.voicing import VoicingDialog


def timing_fixture(rate, gap):
    # Sparse numerical events with known timing for the boundary detector.
    x = np.zeros(rate)
    if gap:
        x[rate//5:rate//5+5] = [.2, -.3, .4, -.2, .1]
    x[round(rate*(.2+gap/1000))::round(rate/125)] = .5
    return x


class TimingTests(unittest.TestCase):
    def test_known_gaps(self):
        for rate in (16000, 22050, 44100, 48000):
            for gap in (10, 20, 40, 80):
                release, voice = boundaries(timing_fixture(rate, gap), rate)
                self.assertAlmostEqual(release, 200, delta=2)
                self.assertAlmostEqual(voice-release, gap, delta=2)

    def test_unclear(self):
        for x in (np.zeros(16000), np.ones(16000), np.zeros(800), timing_fixture(16000,0),
                  np.r_[np.zeros(3200),np.random.default_rng(4).normal(0,.04,8000)]):
            with self.assertRaises(ValueError):
                boundaries(x, 16000)


class AspirationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        with patch('voyelles.voicing.pack_paths', return_value=[]):
            self.dialog = VoicingDialog(self.lab)
        self.addCleanup(self.dialog.reject)
        self.dialog.tabs.setCurrentIndex(1)
        self.dialog.show()
        self.panel = self.dialog.aspiration
        self.mic, self.stream = Mock(), Mock()

    def start(self):
        with patch('voyelles.aspiration.devices.start_input',
                   return_value=(self.mic,self.stream,microphone_format(16000))):
            self.panel.record.click()

    def take(self, gap):
        self.start()
        raw = (timing_fixture(16000, gap)*32768).astype('<i2').tobytes()
        self.stream.readAll.side_effect = [QByteArray(raw)]+[QByteArray()]*39
        for _ in range(40):
            self.panel.capture()

    def test_adjust_reset_compare(self):
        d = self.panel
        self.take(40)
        self.assertIn('Estimated',d.gap.text())
        self.assertFalse(d.chart.grab().isNull())
        QTest.mouseClick(d.chart, Qt.LeftButton, pos=QPoint(d.chart.width()//2,50))
        self.assertIn('Adjusted',d.gap.text())
        d.reset.click()
        self.assertEqual(d.chart.markers, d.detected)
        self.take(20)
        self.assertIn('-20 ms',d.gap.text())
        d.next.click()
        self.assertEqual(d.words.currentData(),'tas')
        self.assertFalse(d.replay.isEnabled())
        self.take(10)
        self.assertNotIn('previous',d.gap.text())

    def test_stop_and_reject(self):
        self.start()
        self.dialog.tabs.setCurrentIndex(0)
        self.assertFalse(self.panel.timer.isActive())
        self.mic.stop.assert_called_once()
        self.dialog.tabs.setCurrentIndex(1)
        self.start()
        self.dialog.reject()
        self.assertEqual(self.mic.stop.call_count,2)
