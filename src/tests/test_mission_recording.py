"""Whole-sentence comparison, using memory buffers instead of real microphones."""
from contextlib import ExitStack
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QBuffer, QIODevice, QObject, Qt, pyqtSignal
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from interface_language import configure
from mission_recording import SentenceRecorder, dictation_pcm
from voyelles import devices


class Output(QObject):
    stateChanged = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.stop = Mock()


class RecordingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        configure(None, 'en')
        self.addCleanup(configure, None)
        self.speak, self.silence = Mock(), Mock()
        self.fmt = devices.pcm_format(16000)
        self.pcm = b'\0\x10' * 8000
        self.mic = Mock()
        self.mic.error.return_value = devices.QAudio.NoError
        self.output = Output()
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.start = stack.enter_context(patch.object(devices, 'start_input'))
        self.play = stack.enter_context(patch.object(devices, 'play', return_value=(self.output, QBuffer())))
        self.input(self.pcm)
        self.sentence = 'À condition de pouvoir partir, je réserverai.'
        self.helper = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'dictate'
        self.helper.write_text('#!/bin/sh\ncat >/dev/null\nprintf "Pouvoir partir."\n')
        self.helper.chmod(0o700)
        stack.enter_context(patch('mission_recording.HELPER', self.helper))
        self.d = SentenceRecorder('À condition de …, je réserverai.', self.sentence,
                                  self.speak, self.silence, None)
        self.addCleanup(self.d.close)
        self.d.show()
        QTest.qWait(20)

    def input(self, data):
        stream = QBuffer()
        stream.setData(data)
        stream.open(QIODevice.ReadOnly)
        self.start.return_value = self.mic, stream, self.fmt

    def record(self):
        self.d.record.click()
        self.assertTrue(self.d.deadline.isActive())
        self.assertFalse(self.d.model.isEnabled())
        self.assertFalse(self.d.mine.isEnabled())
        self.d.record.click()
        self.assertFalse(self.d.poll.isActive())
        self.assertFalse(self.d.deadline.isActive())

    def test_compare_waits_for_student_playback_before_revealing_example(self):
        d = self.d
        self.start.assert_not_called()
        self.assertFalse(d.compare.isEnabled())
        self.record()
        self.mic.stop.assert_called_once()
        self.assertEqual(d.take, (self.fmt, self.pcm))
        self.assertFalse(d.raw)
        self.assertTrue(d.compare.isEnabled())
        d.mine.click()
        self.play.assert_called_once_with('', self.fmt, self.pcm)
        self.output.stateChanged.emit(devices.QAudio.IdleState)
        QTest.qWait(25)
        self.assertFalse(d.pause.isActive())
        self.assertFalse(d.revealed)
        d.compare.click()
        self.speak.assert_not_called()
        self.output.stateChanged.emit(devices.QAudio.IdleState)
        QTest.qWait(230)
        self.speak.assert_called_once_with(self.sentence)
        self.assertEqual(d.phrase.text(), self.sentence)
        self.assertTrue(d.revealed)
        d.close()
        self.assertIsNone(d.take)
        self.assertIsNone(d.buffer)

    def test_failed_retry_preserves_take_and_no_output_skips_example(self):
        self.record()
        previous = self.d.take
        self.input(bytes(len(self.pcm)))
        self.record()
        self.assertIn('Previous take kept', self.d.status.text())
        self.assertIs(self.d.take, previous)
        self.start.side_effect = ValueError('Unavailable')
        self.d.record.click()
        self.assertFalse(self.d.deadline.isActive())
        self.assertIn('permission', self.d.status.text())
        self.assertTrue(self.d.mine.isEnabled())
        self.play.side_effect = ValueError('Unavailable')
        self.d.compare.click()
        self.assertIn('Playback failed', self.d.status.text())
        self.speak.assert_not_called()

    def test_timeout_then_close_during_retry(self):
        d = self.d
        d.deadline.setInterval(40)
        QTest.keyClick(d, Qt.Key_R)
        QTest.qWait(80)
        self.assertIsNone(d.mic)
        self.assertIsNotNone(d.take)
        self.input(self.pcm)
        d.record.click()
        self.assertTrue(d.raw)
        QTest.keyClick(d, Qt.Key_Escape)
        self.assertIsNone(d.take)
        self.assertFalse(d.raw)
        self.assertFalse(d.deadline.isActive())
        self.assertFalse(d.poll.isActive())
        self.assertEqual(self.mic.stop.call_count, 2)

    def test_input_loss_and_backgrounding_stop_capture(self):
        self.d.record.click()
        self.mic.error.return_value = devices.QAudio.IOError
        self.d.capture()
        self.assertIsNone(self.d.take)
        self.assertIsNone(self.d.mic)
        self.assertFalse(self.d.raw)
        self.mic.error.return_value = devices.QAudio.NoError
        self.input(self.pcm)
        self.d.record.click()
        self.d.app_state(Qt.ApplicationInactive)
        self.assertIsNone(self.d.mic)
        self.assertFalse(self.d.deadline.isActive())
        self.assertIsNotNone(self.d.take)

    def test_interrupted_compare_does_not_start_model_during_recording(self):
        self.record()
        self.d.compare.click()
        self.output.stateChanged.emit(devices.QAudio.IdleState)
        QTest.qWait(30)
        self.assertTrue(self.d.pause.isActive())
        self.input(self.pcm)
        self.d.record.click()
        self.assertFalse(self.d.pause.isActive())
        QTest.qWait(180)
        self.speak.assert_not_called()
        self.assertTrue(self.d.poll.isActive())

    def test_mono_conversion_retains_original_take(self):
        self.assertEqual(dictation_pcm(self.fmt, self.pcm), self.pcm)
        stereo = b'\0\x08\0\x18' * 24000
        result = dictation_pcm(devices.pcm_format(48000, 2), stereo)
        self.assertEqual(len(result), len(self.pcm))
        self.assertEqual(result[2:-2], self.pcm[2:-2])

    def wait_for_transcript(self):
        for _ in range(100):
            if not self.d.worker:
                return
            QTest.qWait(10)
        self.fail('Dictation fixture did not finish')

    def test_optional_transcription_is_editable_and_not_submitted_automatically(self):
        d = self.d
        self.record()
        self.assertIsNone(d.worker)
        self.assertFalse(d.use_text.isEnabled())
        d.transcribe.click()
        self.wait_for_transcript()
        self.assertEqual(d.text.text(), 'Pouvoir partir.')
        self.assertEqual(d.submitted, '')
        self.assertFalse(d.revealed)
        d.text.setFocus()
        d.text.selectAll()
        QTest.keyClicks(d.text, 'record me')
        self.assertEqual(d.text.text(), 'record me')
        self.assertIsNone(d.mic)
        self.assertIsNone(d.worker)
        self.speak.assert_not_called()
        d.text.setText('pouvoir partir')
        d.use_text.click()
        self.assertEqual(d.submitted, 'pouvoir partir')
        self.assertIsNone(d.take)
        self.assertFalse(d.text.text())

    def test_missing_french_model_leaves_playback_available(self):
        self.helper.write_text('#!/bin/sh\ncat >/dev/null\nexit 2\n')
        self.record()
        self.d.transcribe.click()
        self.wait_for_transcript()
        self.assertIn('French model', self.d.status.text())
        self.assertTrue(self.d.mine.isEnabled())
        self.assertFalse(self.d.use_text.isEnabled())

    def test_no_helper_keeps_the_recorder_independent(self):
        with patch('mission_recording.HELPER', None):
            d = SentenceRecorder(self.sentence, self.sentence, self.speak, self.silence, None)
            self.addCleanup(d.close)
            d.show()
            self.assertFalse(d.transcribe.isVisible())
            self.assertTrue(d.record.isEnabled())
            d.model.click()
            self.speak.assert_called_once_with(self.sentence)

    def test_close_terminates_pending_transcription(self):
        self.record()
        self.d.transcribe.click()
        self.d.close()
        self.assertIsNone(self.d.worker)
        self.assertFalse(self.d.timeout.isActive())
        self.assertFalse(self.d.text.text())
        self.assertIsNone(self.d.take)
