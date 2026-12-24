import unittest
import numpy as np
from unittest.mock import Mock, patch

from PyQt5.QtCore import QByteArray
from voyelles.lab import QApplication, Lab, TargetGame, microphone_format, motion


class GameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        self.game = TargetGame(self.lab)
        self.addCleanup(self.game.reject)
        self.game.show()
        self.game.family.setCurrentIndex(self.game.family.findData('iyu'))
        self.mic, self.stream = Mock(), Mock()
        self.stream.readAll.return_value = QByteArray(bytes(3200))

    def start(self):
        with patch('voyelles.lab.devices.start_input',
                   return_value=(self.mic, self.stream, microphone_format(16000))):
            self.game.start.click()
        self.assertTrue(self.game.timer.isActive())

    def test_hold_and_skip(self):
        game = self.game
        self.start()
        self.assertFalse(game.chart.grab().isNull())
        with patch('voyelles.lab.measure', return_value=game.anchors['i']) as estimate:
            for _ in range(9):
                game.tick()
            self.assertEqual(game.hold.value(), 700)
            estimate.return_value = game.anchors['y']
            game.tick()
            self.assertEqual(game.hold.value(), 0)
            estimate.return_value = game.anchors['i']
            for _ in range(10):
                game.tick()
            self.assertEqual(game.chart.selected, 'y')
            game.skip.click()
            self.assertEqual(game.chart.selected, 'u')
            estimate.return_value = game.anchors['u']
            for _ in range(12):
                game.tick()
        self.assertEqual(game.hits, 2)
        self.assertFalse(game.timer.isActive())
        self.assertFalse(game.raw)
        self.mic.stop.assert_called_once()
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM vowel_attempts').fetchone()[0], 0)

    def test_loss_of_input_and_close(self):
        self.start()
        with patch('voyelles.lab.measure', return_value=self.game.anchors['i']):
            for _ in range(8):
                self.game.tick()
            self.stream.readAll.return_value = QByteArray()
            self.game.tick()
            self.assertEqual(self.game.hold.value(), 0)
        self.game.reject()
        self.mic.stop.assert_called_once()

    def test_steady_challenge(self):
        game = self.game
        game.steady.click()
        self.assertEqual(game.hold.maximum(), 2000)
        self.start()
        center, radius = game.chart.zone
        offset = np.array([0., 350 * radius * .9])
        with patch('voyelles.lab.measure', return_value=center-offset) as estimate:
            for _ in range(13):
                game.tick()
            self.assertEqual(game.hold.value(), 1100)
            estimate.return_value = center+offset
            for _ in range(2):
                game.tick()
            self.assertEqual(game.hold.value(), 0)
            self.assertIn('drifted', game.note.text())
            estimate.return_value = center
            for _ in range(20):
                game.tick()
            self.assertEqual(game.hits, 1)
            self.assertEqual(game.chart.selected, 'y')

    def test_vowel_motion(self):
        anchors = {'e': np.array([370, 2000]), 'i': np.array([280, 2300])}
        glide = np.linspace(anchors['e'], anchors['i'], 50)
        path, feedback = motion(glide, anchors, 'e')
        self.assertIn('toward /i/', feedback)
        self.assertEqual(len(path), 5)
        self.game.chart.path = path
        self.assertFalse(self.game.chart.grab().isNull())
        steady = [anchors['e']] * 50
        steady[0] = anchors['i']
        self.assertIn('Steady', motion(steady, anchors, 'e')[1])
        self.assertIn('Variable', motion(list(glide)+list(glide[::-1]), anchors, 'e')[1])
        self.assertEqual(motion(steady[:10], anchors, 'e'), ([], ''))
        self.assertEqual(motion(steady+[None]+steady, anchors, 'e'), ([], ''))

    def test_input_error(self):
        with patch('voyelles.lab.devices.start_input', side_effect=ValueError('Check input')):
            self.game.start.click()
        self.assertFalse(self.game.timer.isActive())
        self.assertEqual(self.game.note.text(), 'Check input')
