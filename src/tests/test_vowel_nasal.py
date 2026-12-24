import unittest
from unittest.mock import Mock, patch
from voyelles.lab import QApplication, microphone_format
from vowel_lab import Lab
from voyelles.nasal import CONTRASTS, CUES


class NasalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        self.lab.show()
        self.panel = self.lab.nasal_panel
        self.lab.play_key = Mock()
        self.lab.mode.setCurrentIndex(self.lab.mode.findData('nasal'))

    def test_replay_assigned_word(self):
        target = self.panel.target
        word = self.panel.words[target]
        self.assertTrue(self.lab.listen.isVisible())
        self.lab.listen.click()
        self.lab.play_key.assert_called_with(word)
        self.assertFalse(self.panel.answered)
        self.panel.buttons[target].click()
        self.panel.buttons[(target+1) % len(self.panel.words)].click()
        self.lab.listen.click()
        self.lab.play_key.assert_called_with(word)
        self.assertEqual((self.panel.hits, self.panel.total), (1, 1))

    def test_all_contrasts(self):
        for i, sounds in enumerate(CONTRASTS):
            self.panel.contrast.setCurrentIndex(i)
            self.assertTrue(set(sounds).issubset(CUES))
            for words, target in self.panel.rounds:
                self.assertEqual(len(words), len(sounds))
                self.lab.play_key.assert_called_with(words[target])
                self.assertFalse(self.lab.advance.isEnabled())
                self.assertTrue(self.lab.chart.isHidden())
                self.panel.buttons[target].click()
                self.assertTrue(self.lab.advance.isEnabled())
                self.assertIn(sounds[target], self.panel.question.text())
                self.panel.buttons[0].click()
                self.lab.advance.click()
            self.assertEqual(self.panel.hits, len(self.panel.rounds))
        self.assertEqual(self.lab.db.execute('SELECT sum(attempts) FROM drill_counts').fetchone()[0],49)

    def test_skip_progress_and_restore(self):
        self.lab.skip.click()
        self.assertEqual(self.panel.index,1)
        self.panel.buttons[(self.panel.target+1)%3].click()
        self.lab.tabs.setCurrentIndex(2)
        self.assertIn('Nasal listening   0/1', self.lab.summary.text())
        self.lab.tabs.setCurrentIndex(0)
        self.assertTrue(self.panel.isVisible())
        self.assertTrue(self.lab.choice.isHidden())
        self.lab.mode.setCurrentIndex(1)
        self.assertTrue(self.panel.isHidden())
        self.assertTrue(self.lab.rec.isVisible())
        self.assertTrue(self.lab.chart.isVisible())

    def test_recording_bypasses_oral_grading(self):
        self.panel.activity.setCurrentIndex(1)
        self.assertTrue(self.lab.rec.isVisible())
        with patch('voyelles.lab.devices.start_input') as start, patch('voyelles.lab.measure') as measure:
            mic, stream = Mock(), Mock()
            stream.readAll.return_value.data.return_value = bytes(200)
            start.return_value = mic, stream, microphone_format(16000)
            self.lab.record()
            self.assertFalse(self.panel.isEnabled())
            self.lab.finish()
            measure.assert_not_called()
            self.assertTrue(self.lab.play.isEnabled())
            self.assertTrue(self.panel.isEnabled())
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM drill_counts').fetchone()[0],0)

    def test_hidden_prompt_during_quiz(self):
        del self.lab.play_key
        with patch('vowel_lab.command', return_value=('say',[])), patch.object(self.lab,'start_voice'):
            self.lab.play_target()
            self.assertNotIn('«',self.lab.status.text())
