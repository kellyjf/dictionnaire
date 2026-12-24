import unittest
from unittest.mock import Mock, patch
import numpy as np
from PyQt5.QtCore import QByteArray
from voyelles.lab import QApplication, measure
from vowel_lab import Lab
from voyelles import devices


class DiagnosticsTests(unittest.TestCase):
    def test_hints_are_specific(self):
        noise = np.random.default_rng(1).normal(0, .1, 16000)
        for signal, expected in [(np.zeros(0), 'No audio'), (np.zeros(16000), 'quiet'),
                                 (np.ones(16000), 'limit'), (noise, 'voiced sound'),
                                 (np.r_[noise[:600], np.zeros(15400)], 'brief')]:
            hints = []
            self.assertIsNone(measure(signal, 16000, hints))
            self.assertIn(expected, hints[0])

    def test_stereo_conversion(self):
        data = np.array([[100, 200], [-500, 500]], dtype='<i2').tobytes()
        self.assertEqual(np.frombuffer(devices.mono(data, 2), '<i2').tolist(), [150, 0])
        device = Mock()
        device.isFormatSupported.side_effect = lambda f: f.channelCount()==2 and f.sampleRate()==48000
        fmt, audio = devices.output_format(device, devices.pcm_format(16000), devices.mono(data, 2))
        self.assertEqual(fmt.sampleRate(), 48000)
        self.assertEqual(len(audio), 24)

    def test_selected_device(self):
        device = Mock()
        device.deviceName.return_value = 'USB'
        with patch.object(devices.QAudioDeviceInfo, 'availableDevices', return_value=[device]):
            self.assertIs(devices.selected_device(devices.QAudio.AudioInput, 'USB'), device)
            with self.assertRaisesRegex(ValueError, 'disconnected'):
                devices.selected_device(devices.QAudio.AudioOutput, 'missing')


class LabAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)

    def test_meter_holds_peak_and_resets(self):
        dialog = devices.DeviceDialog(self.lab, ('', ''))
        meter = dialog.meter
        meter.show_level(.5)
        meter.show_level(.01)
        self.assertEqual((meter.value(), meter.peak), (-40, -6))
        self.assertFalse(meter.grab().isNull())
        meter.show_level(1)
        self.assertEqual(meter.peak, 0)
        dialog.invalidate()
        self.assertEqual((meter.value(), meter.peak), (-60, -60))

    def test_audio_check(self):
        dialog = devices.DeviceDialog(self.lab, ('',''))
        mic, stream = Mock(), Mock()
        stream.readAll.return_value = QByteArray(bytes([0,20])*500)
        fmt = devices.pcm_format(16000)
        with patch.object(devices, 'start_input', return_value=(mic,stream,fmt)), \
                patch.object(devices, 'play', return_value=(Mock(),Mock())) as play:
            dialog.record()
            dialog.finish_test()
            self.assertTrue(dialog.buttons[1].isEnabled())
            dialog.replay()
            play.assert_called_once_with('',fmt,bytes([0,20])*500)
            dialog.reject()
        self.assertEqual(self.lab.db.execute('SELECT count(*) FROM samples').fetchone()[0], 0)

    def test_playback_padding(self):
        with patch.object(devices, 'selected_device'), patch.object(devices, 'QAudioOutput') as output:
            output.return_value.error.return_value = 0
            for channels in (1, 2):
                fmt = devices.pcm_format(16000, channels)
                _, buf = devices.play('', fmt, b'abcd')
                self.assertEqual(bytes(buf.data()), bytes(6400*channels) + b'abcd' + bytes(9600*channels))

    def test_output_voice_and_replay(self):
        self.lab.audio_names = ('Mic','USB')
        with patch('vowel_lab.command',return_value=('/usr/bin/say',['-v','French',' et'])), \
                patch.object(self.lab,'start_voice') as start:
            self.lab.play_key('e')
            self.assertIn('[[slnc 200]]', start.call_args.args[1][-1])
            self.assertTrue(start.call_args.args[1][-1].endswith('[[slnc 300]]'))
            self.assertEqual(start.call_args.args[1][:2], ['-a','USB'])
        with patch.object(devices, 'play',return_value=(Mock(),Mock())) as play:
            self.lab.play_pcm(devices.pcm_format(16000),bytes(100))
            self.assertEqual(play.call_args.args[0], 'USB')

    def test_skip_drill_and_workout(self):
        with patch.object(self.lab,'play_key'):
            self.lab.mode.setCurrentIndex(1)
            for _ in range(6):
                self.lab.skip.click()
            self.assertIn('6 unscored skips',self.lab.status.text())
            self.assertTrue(self.lab.advance.isEnabled())
            self.lab.daily.click()
            self.lab.skip.click()
            self.assertEqual(self.lab.round_number,1)
            self.lab.daily.click()
            self.assertIn('Skipped 1',self.lab.status.text())
            for table in ('workout_scores','drill_counts'):
                self.assertEqual(self.lab.db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)

    def test_skip_calibration(self):
        self.lab.calibrate.click()
        self.lab.pending_samples.append(('i',300.,2070.,16000,bytes(100)))
        self.lab.skip.click()
        self.assertEqual(self.lab.steps,['y','u'])
        self.assertEqual(self.lab.pending_samples,[])
