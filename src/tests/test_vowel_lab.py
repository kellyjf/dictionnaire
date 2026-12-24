import unittest

import numpy as np

from voyelles.lab import compare, measure


class VowelTests(unittest.TestCase):
    def test_reject_bad_input(self):
        self.assertIsNone(measure(np.zeros(16000), 16000))
        self.assertIsNone(measure(np.random.default_rng(3).normal(0, .1, 16000), 16000))
        self.assertIsNone(measure(np.ones(1200), 16000))

    def test_resonance_estimates(self):
        # Impulse train filtered through four damped resonators.
        for rate in (16000, 44100, 48000):
            for f2 in (900, 1700, 2400):
                x = np.zeros(rate//2)
                x[::round(rate/120)] = 1
                t = np.arange(rate//25)/rate
                for f in (300, f2, 3200, 4100):
                    x = np.convolve(x, np.exp(-180*t)*np.sin(2*np.pi*f*t))[:len(x)]
                point = measure(x/max(abs(x))*.6, rate)
                self.assertIsNotNone(point)
                self.assertLess(abs(point[1] - f2), 120)

    def test_feedback_is_relative(self):
        anchors = {k:np.array([300,v]) for k,v in zip('iyu', (2400,1700,900))}
        self.assertIn('Closer to your /u/', compare(anchors, anchors['u'], 'y'))
        self.assertIn('Uncertain', compare(anchors, np.array([300,1300]), 'y'))
        anchors['y'] = anchors['u']
        self.assertIn('overlap', compare(anchors, anchors['u'], 'u'))


class PlaybackTests(unittest.TestCase):
    def test_voice_and_recording_priority(self):
        from unittest.mock import patch
        from voyelles.lab import QApplication, PHRASES, WORDS
        from vowel_lab import Lab
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        with patch('vowel_lab.saved_voice', return_value='French'), \
                patch('vowel_lab.command', return_value=('say', ['hello'])) as command, \
                patch.object(lab, 'start_voice') as start, patch.object(lab, 'play_pcm') as pcm:
            cues = [('i','i'), ('y','u'), ('u','ou'), ('e','et'), ('ɛ','haie')]
            calls = 0
            for sound, spelling in cues:
                index = lab.choice.findData(sound)
                lab.choice.setCurrentIndex(index)
                for j, text in enumerate([spelling, *WORDS[sound].split(' · '), PHRASES[sound]]):
                    lab.prompt.setCurrentIndex(j)
                    lab.play_target()
                    command.assert_called_with('French', text)
                    calls += 1
            self.assertEqual(start.call_count, calls)
            lab.clips[lab.prompt.currentData()] = ('fmt', b'wav')
            lab.play_target()
            pcm.assert_called_once_with('fmt', b'wav')
            self.assertEqual(start.call_count, calls)
            lab.use_voice()
            self.assertEqual(start.call_count, calls+1)
            lab.close()
            app.processEvents()

    def test_chart_targets_are_independent(self):
        from voyelles.lab import QApplication, Lab
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.show()
        app.processEvents()
        self.assertEqual(lab.chart.center('Male', 'i'), (308, 2064))
        lab.target_toggles['Male'].setChecked(False)
        self.assertEqual(lab.chart.visible_groups, ('Female',))
        lab.formants[0].setValue(330)
        lab.formants[1].setValue(2500)
        self.assertEqual(lab.chart.center('Female', 'i'), (330, 2500))
        self.assertEqual(lab.chart.center('Male', 'i'), (308, 2064))
        lab.choice.setCurrentIndex(1)
        self.assertEqual([s.value() for s in lab.formants], [305, 2046])
        lab.choice.setCurrentIndex(0)
        self.assertEqual([s.value() for s in lab.formants], [330, 2500])
        lab.restore_target()
        self.assertEqual(lab.chart.center('Female', 'i'), (306, 2456))
        self.assertFalse(lab.chart.anchors)
        lab.chart.anchors['i'] = np.array([310, 2200])
        from itertools import product
        for male, female, personal in product([False, True], repeat=3):
            for name, enabled in zip(('Male', 'Female', 'Personal'), (male, female, personal)):
                lab.target_toggles[name].setChecked(enabled)
            self.assertEqual('Male' in lab.chart.visible_groups, male)
            self.assertEqual('Female' in lab.chart.visible_groups, female)
            self.assertEqual(lab.chart.show_personal, personal)
            self.assertIn('i', lab.chart.anchors)
            lab.grab()
        lab.close()


class DrillTests(unittest.TestCase):
    def test_pages_and_first_try_history(self):
        from unittest.mock import Mock, patch
        from voyelles.lab import QApplication, Lab
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.show()
        try:
            self.assertTrue(lab.settings.isHidden())
            self.assertTrue(lab.references.isHidden())
            lab.tabs.setCurrentIndex(1)
            self.assertTrue(lab.references.isVisible())
            lab.tabs.setCurrentIndex(0)
            with patch.object(lab, 'play_key'), patch.object(lab, 'tick'):
                lab.mode.setCurrentIndex(1)
                d = lab.drill
                lab.audio = Mock()
                lab.raw = bytearray()
                target = lab.choice.currentData()
                other = next(s for s in d.contrast if s != target)
                for sound in (other, target):
                    lab.chart.point = lab.comparison()[sound]
                    lab.timer.start(100)
                    lab.finish()
                lab.tabs.setCurrentIndex(2)
                self.assertEqual(lab.results.rowCount(), 1)
                self.assertEqual(lab.results.item(0, 4).text(), '0%')
                self.assertIn(other, lab.results.item(0, 5).text())
                lab.tabs.setCurrentIndex(0)
                self.assertIs(lab.drill, d)
                self.assertTrue(lab.advance.isEnabled())
        finally:
            lab.close()
            app.processEvents()

    def test_balanced_words_and_scoring(self):
        from voyelles.lab import Drill
        d = Drill('yu')
        self.assertEqual(sorted(words[v] for v, words in d.rounds),
                         sorted(['su','lu','rue','sous','loup','roue']))
        target = d.rounds[0][0]
        d.answer(None)
        self.assertEqual(d.retries, 0)
        d.answer('i')
        self.assertFalse(d.matched)
        d.answer(target)
        self.assertTrue(d.matched)
        self.assertEqual(d.first_try, 0)

    def test_drill_session(self):
        from unittest.mock import patch
        from voyelles.lab import QApplication, Lab
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        try:
            with patch.object(lab, 'play_key') as play, patch.object(lab, 'tick'):
                self.assertEqual(lab.source.currentText(), 'Male')
                lab.mode.setCurrentIndex(1)
                self.assertIsNotNone(lab.drill)
                lab.source.setCurrentText('Female')
                self.assertEqual(tuple(lab.comparison()['i']), (306, 2456))
                self.assertFalse(lab.whole_prompt())
                self.assertFalse(lab.prompt.isEnabled())
                lab.raw = bytearray()
                from unittest.mock import Mock
                lab.audio = Mock()
                for j in range(6):
                    d = lab.drill
                    target, words = d.rounds[j]
                    play.assert_called_with(words[target])
                    for i, v in enumerate(d.contrast):
                        lab.play_side(i)
                        play.assert_called_with(words[v])
                    lab.chart.point = lab.comparison()[target]
                    lab.timer.start(150)
                    lab.finish()
                    self.assertTrue(lab.advance.isEnabled())
                    self.assertFalse(lab.save_button.isEnabled())
                    self.assertEqual(d.first_try, j+1)
                    if j < 5:
                        lab.next_round()
                self.assertIn('Set complete', lab.status.text())
                lab.mode.setCurrentIndex(0)
                self.assertTrue(lab.choice.isEnabled())
                self.assertTrue(lab.rec.isEnabled())
                self.assertTrue(lab.prompt.isEnabled())
        finally:
            lab.close()
            app.processEvents()


class ProfileTests(unittest.TestCase):
    def test_calibration_resume_and_drill(self):
        from unittest.mock import patch
        from voyelles.lab import QApplication, Lab, microphone_format
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.calibrate.click()
        lab.fmt = microphone_format(16000)
        lab.raw = bytes(12)
        for v, f2 in zip('iyu', [2300, 1650, 850]):
            self.assertEqual(lab.choice.currentData(), v)
            self.assertFalse(lab.mode.isEnabled())
            for _ in range(3):
                lab.chart.point = np.array([300, f2])
                lab.save()
            if v == 'i':
                lab.calibrate.click()
                self.assertTrue(lab.mode.isEnabled())
                lab.calibrate.click()
        self.assertEqual(lab.source.currentText(), 'Personal')
        self.assertTrue(lab.mode.isEnabled())
        self.assertIn('Ready', lab.counts.text())
        with patch.object(lab, 'play_key'):
            lab.mode.setCurrentIndex(1)
            self.assertIsNotNone(lab.drill)
            self.assertEqual(tuple(lab.comparison()['u']), (300, 850))
        lab.close()
        app.processEvents()

    def test_redo_cancellation_and_replacement(self):
        from voyelles.lab import QApplication, Lab, microphone_format
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.fmt = microphone_format(16000)
        lab.raw = bytes(12)
        lab.chart.point = np.array([300, 2450])
        lab.save()
        lab.redo.click()
        lab.chart.point = np.array([340, 2100])
        lab.save()
        lab.calibrate.click()
        self.assertFalse(lab.pending_samples)
        np.testing.assert_allclose(lab.chart.anchors['i'], [300, 2450])
        lab.attempts.setCurrentIndex(1)
        lab.redo.click()
        for f2 in (2000, 2010, 2020, 2030, 2140):
            np.testing.assert_allclose(lab.chart.anchors['i'], [300, 2450])
            lab.chart.point = np.array([310, f2])
            lab.save()
        self.assertEqual(lab.db.execute('SELECT count(*) FROM samples').fetchone()[0], 5)
        np.testing.assert_allclose(lab.chart.anchors['i'], [310, 2040])
        self.assertFalse(lab.steps)
        lab.close()
        app.processEvents()

    def test_restart_average_and_deletion(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from voyelles.lab import QApplication, Lab, QMessageBox, microphone_format
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test.db'
            lab = Lab(path)
            lab.formants[1].setValue(2200)
            lab.target_toggles['Personal'].setChecked(False)
            lab.target_toggles['Female'].setChecked(False)
            lab.fmt = microphone_format(16000)
            for n in range(6):
                lab.raw = bytes([n, 0])
                lab.chart.point = np.array([300+n, 2100+n])
                lab.save()
            lab.choice.setCurrentIndex(1)
            lab.chart.point = np.array([320, 1600])
            lab.save()
            lab.close()
            lab = Lab(path)
            self.assertEqual(lab.formants[1].value(), 2200)
            self.assertFalse(lab.chart.show_personal)
            self.assertEqual(lab.chart.visible_groups, ('Male',))
            self.assertEqual(lab.personal['i'][1], bytes([5, 0]))
            self.assertEqual(lab.personal['i'][0].sampleRate(), 16000)
            self.assertEqual(lab.db.execute('SELECT count(*) FROM samples').fetchone()[0], 6)
            np.testing.assert_allclose(lab.chart.anchors['i'], [303, 2103])
            with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
                lab.clear_samples()
            lab.restore_target()
            lab.close()
            lab = Lab(path)
            self.assertEqual(set(lab.personal), {'y'})
            self.assertEqual(lab.formants[1].value(), 2064)
            lab.close()
            app.processEvents()

    def test_trail_breaks_and_clears(self):
        from unittest.mock import Mock, patch
        from voyelles.lab import QApplication, Lab, microphone_format
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.show()
        lab.raw = bytearray()
        lab.fmt = microphone_format(16000)
        lab.stream = Mock()
        lab.stream.readAll.return_value.data.return_value = bytes(3200)
        lab.timer.start(100)
        points = [np.array([300,2100]), np.array([315,2000]), None, np.array([350,1900])]
        with patch('voyelles.lab.measure', side_effect=points):
            for _ in points:
                lab.tick()
        lab.timer.stop()
        self.assertEqual(len(lab.chart.trail), 4)
        self.assertIsNone(lab.chart.trail[2])
        lab.grab()
        lab.trail_toggle.setChecked(False)
        self.assertFalse(lab.chart.show_trail)
        lab.reset()
        self.assertEqual(lab.chart.trail, [])
        lab.close()
        app.processEvents()


class ExpandedVowelTests(unittest.TestCase):
    def test_all_reference_signals(self):
        from voyelles.lab import TARGETS
        for group in TARGETS.values():
            for vowel, (a, b, _, _) in group.items():
                with self.subTest(vowel=vowel, f1=a):
                    x = np.zeros(8000)
                    x[::133] = 1
                    t = np.arange(600)/16000
                    for hz in (a, b, 3200, 4100):
                        x = np.convolve(x, np.exp(-180*t)*np.sin(2*np.pi*hz*t))[:8000]
                    result = measure(x/max(abs(x))*.6, 16000)
                    self.assertIsNotNone(result)
                    self.assertTrue(np.all(abs(result-[a, b]) < [100, 120]))

    def test_all_drills_and_calibration_scope(self):
        from unittest.mock import patch
        from voyelles.lab import QApplication, Lab, PAIRS, SPELLING, TIPS, WORDS, classify
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        self.assertEqual(len(WORDS), 10)
        self.assertEqual(set(SPELLING), set(TIPS))
        with patch.object(lab, 'play_key') as played:
            for group in ('Male', 'Female'):
                lab.source.setCurrentText(group)
                for pair in PAIRS:
                    lab.mode.setCurrentIndex(lab.mode.findData(pair))
                    d = lab.drill
                    self.assertEqual(len(d.rounds), 6)
                    for j, (sound, words) in enumerate(d.rounds):
                        d.index = j
                        lab.show_round()
                        played.assert_called_with(words[sound])
                        anchors = lab.comparison()
                        self.assertEqual(classify(anchors, anchors[sound]), sound)
                        self.assertTrue(set(pair).issubset(anchors))
            lab.mode.setCurrentIndex(lab.mode.findData('ɛœ'))
            lab.calibrate.click()
            self.assertEqual(lab.steps, ['ɛ', 'œ'])
            self.assertEqual(lab.chart.family, 'ɛœ')
            lab.calibrate.click()
        lab.close()
        app.processEvents()


class ArticulationTests(unittest.TestCase):
    def test_diagrams_preview_and_restore(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from voyelles.articulation import POSES
        from voyelles.lab import QApplication, Lab, WORDS
        app = QApplication.instance() or QApplication([])
        self.assertEqual(set(POSES), set(WORDS))
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test.db'
            lab = Lab(path)
            lab.show()
            self.assertTrue(lab.art.isHidden())
            lab.art_toggle.click()
            for sound in WORDS:
                lab.choice.setCurrentIndex(lab.choice.findData(sound))
                self.assertEqual(lab.art.sound, sound)
                self.assertFalse(lab.art.grab().isNull())
            with patch.object(lab, 'play_key'):
                lab.mode.setCurrentIndex(1)
                target = lab.choice.currentData()
                other = next(v for v in lab.drill.contrast if v != target)
                lab.play_side(lab.drill.contrast.index(other))
                self.assertTrue(lab.art.preview)
                self.assertEqual(lab.art.sound, other)
                self.assertEqual(lab.choice.currentData(), target)
                self.assertEqual(lab.drill.index, 0)
                self.assertEqual(lab.drill.retries, 0)
                lab.play_target()
                self.assertEqual(lab.art.sound, target)
                self.assertFalse(lab.art.preview)
            lab.close()
            lab = Lab(path)
            self.assertTrue(lab.art_toggle.isChecked())
            lab.close()
            app.processEvents()
