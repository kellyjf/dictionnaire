import unittest
from unittest.mock import Mock, patch

from PyQt5.QtCore import QByteArray, QTimer

from voyelles.french_r import context
from voyelles.lab import QApplication, Lab, VoicingDialog, microphone_format
import numpy as np


class FrenchRTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        with patch('voyelles.voicing.pack_paths', return_value=[]):
            self.dialog = VoicingDialog(self.lab)
        self.addCleanup(self.dialog.reject)
        self.panel = self.dialog.french_r
        self.dialog.tabs.setCurrentWidget(self.panel)
        self.dialog.show()

    def test_positions(self):
        p = self.panel
        self.assertEqual(sum(map(len,p.prompts.values())),15)
        self.assertFalse(p.diagram.grab().isNull())
        for i, ipa in enumerate(('ʁy','paʁi','mɛʁ','tʁɛ','bʁa')):
            p.group.setCurrentIndex(i)
            self.assertEqual(context(ipa),p.group.currentText())
        self.assertEqual(context('ɑ̃ʁi'),'Between vowels')
        self.assertIsNone(context('ʁiʁ'))
        self.assertIsNone(context('aʁbʁ'))
        self.assertIsNone(context('lwi'))
        self.lab.play_key = Mock()
        p.listen[0].click()
        self.lab.play_key.assert_called_once_with('bras',literal=True)

    def test_record_compare_and_clear(self):
        p = self.panel
        mic, stream = Mock(),Mock()
        fmt = microphone_format(16000)
        samples = np.zeros(16000*4, dtype='<i2')
        samples[::128] = 8000
        raw = samples.tobytes()
        stream.readAll.return_value = QByteArray(raw)
        with patch('voyelles.voicing.devices.start_input',return_value=(mic,stream,fmt)):
            p.start.click()
            self.assertFalse(p.words.isEnabled())
            self.dialog.read()
        self.assertTrue(p.compare.isEnabled())
        self.assertTrue(p.words.isEnabled())
        mic.stop.assert_called_once()
        self.assertFalse(self.dialog.timer.isActive())
        self.assertEqual(len(p.chart.columns),198)
        with patch.object(self.lab,'open_rhythm') as compare:
            p.compare.click()
            compare.assert_called_once_with(sentence='rue',take=(fmt,raw))
        p.next.click()
        self.assertFalse(p.compare.isEnabled())
        self.assertFalse(p.replay.isEnabled())
        self.assertFalse(p.chart.columns)
        self.assertFalse(p.raw)
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM vowel_attempts').fetchone()[0],0)

    def test_compare_prefills_take(self):
        seen = []
        def inspect():
            d = self.app.activeModalWidget()
            seen.append((d.text.text(),d.audio[1] is not None))
            d.reject()
        QTimer.singleShot(25, inspect)
        samples = np.zeros(16000, dtype='<i2')
        samples[::128] = 8000
        self.lab.open_rhythm(sentence='rue', take=(microphone_format(16000), samples.tobytes()))
        self.assertEqual(seen,[('rue',True)])
