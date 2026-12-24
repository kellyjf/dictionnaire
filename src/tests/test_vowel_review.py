"""Regression checks for the standalone first lesson and return visit."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt5.QtCore import QByteArray, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QPushButton

from voyelles.lab import Lab
from voyelles import devices


class LearnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'learner.db'
        self.lab = self.open_lab()

    def open_lab(self):
        lab = Lab(self.path)
        self.addCleanup(lab.close)
        lab.system_voice.speak = Mock(return_value=False)
        lab.system_voice.voices = Mock(return_value={})
        lab.show()
        self.app.processEvents()
        return lab

    def count(self, table):
        return self.lab.db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]

    def test_audio_test_failure_in_dialog(self):
        messages = []

        def check():
            dialog = self.app.activeModalWidget()
            dialog.test_output.click()
            messages.append(dialog.message.text())
            dialog.reject()

        with patch.object(devices.QAudioDeviceInfo, 'availableDevices', return_value=[]):
            QTimer.singleShot(0, check)
            self.lab.devices_button.click()
        self.assertIn('unavailable', messages[0])
        self.assertEqual(self.count('audio_devices'), 0)

    def test_workout_requires_playback_and_retries(self):
        lab = self.lab
        lab.weak.click()
        self.assertFalse(lab.answers[0].isEnabled())
        lab.score_workout(lab.workout[0].target)
        lab.answers[0].click()
        self.assertEqual(self.count('workout_scores'), 0)
        self.assertEqual(self.count('vowel_attempts'), 0)
        lab.system_voice.speak.return_value = True
        lab.listen.click()
        self.assertTrue(lab.answers[0].isEnabled())
        lab.system_voice.on_error()
        self.assertFalse(lab.answers[0].isEnabled())
        lab.listen.click()
        lab.choose_answer(0)
        lab.listen.click()
        lab.choose_answer(1)
        self.assertEqual(self.count('vowel_attempts'), 1)

    def test_dictionary_process_cancel_and_error(self):
        lab = self.lab
        lab.speech = Mock()
        lab.speech.command.return_value = ('test-voice', [])
        with patch('voyelles.lab.QProcess') as process:
            lab.weak.click()
            self.assertFalse(lab.answers[0].isEnabled())
            done = process.return_value.finished.connect.call_args.args[0]
            done(1, process.CrashExit)
            self.assertIn('No target audio', lab.status.text())
            lab.listen.click()
            self.assertFalse(lab.answers[0].isEnabled())
            done = process.return_value.finished.connect.call_args.args[0]
            lab.skip.click()
            done(0, process.NormalExit)
            self.assertEqual(lab.round_number, 1)
            self.assertFalse(lab.answers[0].isEnabled())
        self.assertEqual(self.count('workout_scores'), 0)

    def test_nasal_no_voice_and_retry(self):
        lab = self.lab
        lab.mode.setCurrentIndex(lab.mode.findData('nasal'))
        panel = lab.nasal_panel
        panel.select(0)
        self.assertEqual(self.count('drill_counts'), 0)
        self.assertFalse(panel.buttons[0].isEnabled())
        lab.skip.click()
        lab.system_voice.speak.return_value = True
        lab.listen.click()
        panel.buttons[panel.target].click()
        self.assertEqual((panel.hits, panel.total), (1, 1))
        self.assertEqual(self.count('drill_counts'), 1)

    def test_first_lesson_keyboard_round_trip(self):
        lab = self.lab
        lab.system_voice.speak.return_value = True
        lab.lesson.click()
        lab.system_voice.speak.assert_called_with(None, 'tu')
        lab.skip.click()
        lab.system_voice.speak.assert_called_with(None, 'tout')
        drill = lab.drill
        lab.tabs.setFocus()
        for key in (Qt.Key_Right, Qt.Key_Right, Qt.Key_Left, Qt.Key_Left):
            QTest.keyClick(lab.tabs, key)
        self.assertIs(lab.drill, drill)
        self.assertEqual(drill.index, 1)
        self.assertEqual(lab.prompt.currentData(), 'tout')
        self.assertEqual(self.count('drill_counts'), 0)
        lab.tabs.setCurrentIndex(1)
        self.assertIs(lab.pages.currentWidget(), lab.calibration_intro)
        lab.toggle_calibration()
        self.assertFalse(lab.drill)
        self.assertIn('Vowel 1 of 3', lab.goal.text())
        lab.pending_samples.append(('i', 300, 2100, 16000, bytes(20)))
        lab.calibration_step()
        self.assertIn('discard 1', lab.skip.text())
        lab.skip.click()
        self.assertIn('Vowel 2 of 3', lab.goal.text())
        self.assertEqual(self.count('samples'), 0)

    def test_calibration_guidance_through_retry_and_save(self):
        lab = self.lab
        lab.resize(800, 680)
        lab.tabs.setCurrentIndex(1)
        lab.calibrate.click()
        self.app.processEvents()
        self.assertTrue(lab.howto.isVisible())
        self.assertIn('before', lab.howto.text())
        self.assertIn('2 seconds', lab.howto.text())
        self.assertIn('Start /i/', lab.status.text())
        mic, stream = Mock(), Mock()
        stream.readAll.return_value = QByteArray(bytes(16))

        def take(valid=True):
            with patch.object(devices, 'start_input', return_value=(mic, stream, devices.pcm_format(16000))), \
                    patch('voyelles.lab.measure', return_value=(300, 2100) if valid else None), \
                    patch.object(lab, 'play_pcm', return_value=True):
                lab.rec.click()
                self.assertIn('Keep holding /i/', lab.status.text())
                if not valid:
                    lab.hints.append('The resonances moved too much.')
                lab.finish()
                self.assertIn('You can stop', lab.status.text())
                self.assertEqual(lab.save_button.isEnabled(), valid)
                if valid:
                    self.assertIn('Replay me', lab.status.text())
                lab.play.click()

        take()
        self.assertIn('Accept take', lab.status.text())
        lab.save_button.click()
        take(False)
        self.assertIn('Try this take again', lab.status.text())
        self.assertIn('resonances', lab.status.text())
        self.assertIn('1 of 3 accepted', lab.howto.text())
        take()
        lab.save_button.click()
        self.assertEqual(self.count('samples'), 0)
        self.assertIn('Take 3 of 3', lab.status.text())
        take()
        self.assertIn('Save average', lab.status.text())
        lab.save_button.click()
        self.assertEqual(self.count('samples'), 3)
        self.assertIn('Saved 3 takes for /i/', lab.status.text())
        self.assertIn('Start /y/', lab.status.text())
        lab.calibrate.click()
        self.assertIn('/i/ ×3', lab.counts.text())

    def test_compact_layout(self):
        lab = self.lab
        lab.resize(1024, 680)
        lab.lesson.click()
        self.app.processEvents()
        before = lab.size()
        lab.settings_button.click()
        self.app.processEvents()
        self.assertTrue(lab.settings.isWindow())
        self.assertTrue(lab.settings.isVisible())
        lab.settings.reject()
        lab.tabs.setCurrentIndex(2)
        self.app.processEvents()
        self.assertEqual(lab.size(), before)
        self.assertLessEqual(before.width(), 1024)
        self.assertLessEqual(before.height(), 680)

    def test_layout_follows_task_and_progress_is_visible(self):
        lab = self.lab
        self.assertIn('si', lab.goal.text())
        self.assertEqual(lab.phoneme.text(), '/i/')
        lab.lesson.click()
        self.assertEqual(lab.goal.text(), 'tu')
        self.assertEqual(lab.phoneme.text(), '/y/')
        self.assertFalse(lab.sound_label.isVisible())
        self.assertFalse(lab.prompt_label.isVisible())
        lab.skip.click()
        self.assertEqual(lab.goal.text(), 'tout')
        lab.tabs.setCurrentIndex(2)
        self.app.processEvents()
        self.assertTrue(lab.summary.isVisible())
        self.assertTrue(lab.empty.isVisible())
        lab.tabs.setCurrentIndex(0)
        lab.weak.click()
        self.assertFalse(lab.heading.isVisible())
        self.assertFalse(lab.map_title.isVisible())
        self.assertTrue(lab.blind_question.isVisible())

    def test_narrow_window_wraps_controls(self):
        lab = self.lab
        lab.lesson.click()
        lab.art_toggle.setChecked(True)
        lab.resize(800, 680)
        self.app.processEvents()
        self.assertLessEqual(lab.width(), 800)
        self.assertGreater(lab.skip.y(), lab.listen.y())
        for button in (lab.listen,lab.rec,lab.play,lab.skip,lab.advance):
            self.assertTrue(button.isVisible())
            self.assertTrue(lab.dock.rect().contains(button.geometry()))
            self.assertGreaterEqual(button.width(), button.fontMetrics().horizontalAdvance(button.text()))
        lab.mode.setCurrentIndex(lab.mode.findData('nasal'))
        self.app.processEvents()
        self.assertLessEqual(lab.width(), 800)
        self.assertFalse(lab.heading.isVisible())

    def test_guide_persistence_and_hidden_warning(self):
        lab = self.lab
        lab.source.setCurrentText('Female')
        lab.target_toggles['Male'].click()
        lab.close()
        current = self.open_lab()
        self.assertEqual(current.source.currentText(), 'Female')
        self.assertEqual(current.chart.visible_groups, ('Female',))
        self.assertNotIn('Male', current.legend.text())
        current.target_toggles['Female'].click()
        self.assertIn('Female (hidden)', current.legend.text())
        current.reveal_source.click()
        self.assertEqual(current.chart.visible_groups, ('Female',))
        self.assertTrue(current.reveal_source.isHidden())

    def test_unavailable_personal_preference_recovers(self):
        lab = self.lab
        lab.db.executemany('INSERT INTO samples(vowel,f1,f2,rate,audio) VALUES(?,?,?,?,?)',
                           [(v, 310, f, 16000, bytes(20)) for v, f in zip('iyu', (2150,1750,800))])
        lab.reload_samples()
        lab.source.setCurrentText('Female')
        lab.source.setCurrentText('Personal')
        lab.choice.setCurrentIndex(lab.choice.findData('e'))
        self.assertEqual(lab.source.currentText(), 'Male')
        self.assertIn('Personal unavailable', lab.legend.text())
        lab.choice.setCurrentIndex(0)
        self.assertEqual(lab.source.currentText(), 'Personal')

    def test_missing_pack_routine(self):
        lab = self.lab
        lab.open_routine()
        routine = lab.routine_dialog
        for key, box in routine.checks.items():
            box.setChecked(key == 'pairs')
        with patch('voyelles.pack.pack_paths', return_value=[]):
            routine.go.click()
        self.assertIn('pack unavailable', lab.budget_label.text())
        self.assertEqual(lab.daily.text(), 'Finish activity')
        lab.skip_activity.click()
        self.assertEqual(routine.skipped, 1)
        self.assertEqual(self.count('routine_log'), 0)
        routine.reject()

    def test_skip_inside_activity(self):
        lab = self.lab
        lab.open_routine()
        routine = lab.routine_dialog

        def skip():
            child = self.app.activeModalWidget()
            next(b for b in child.findChildren(QPushButton) if b.text() == 'Skip activity').click()

        QTimer.singleShot(0, skip)
        routine.go.click()
        self.assertEqual(routine.skipped, 1)
        self.assertEqual(self.count('routine_log'), 0)
        routine.summary()
        routine.reject()
