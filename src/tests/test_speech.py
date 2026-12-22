import unittest
from unittest.mock import patch

import speech


class SpeechTests(unittest.TestCase):
    def test_mac_uses_selected_voice(self):
        with patch.object(speech.sys, 'platform', 'darwin'), patch.object(
                speech, 'voices', return_value={'Flo': 'Flo', 'Amélie': 'Amélie'}):
            self.assertEqual(speech.command('Amélie', 'Bonjour'),
                             ('/usr/bin/say', ['-v', 'Amélie', ' Bonjour']))

    def test_linux_missing_voice_falls_back_to_installed_model(self):
        with patch.object(speech.sys, 'platform', 'linux'), patch.object(
                speech, 'voices', return_value={'fr_FR-siwis-medium.onnx': 'SIWIS'}):
            binary, args = speech.command('obsolete', 'Bonjour')
            self.assertEqual(binary, speech.sys.executable)
            self.assertEqual(args[:2], ['-m', 'piper'])
            self.assertIn(str(speech.MODELS/'fr_FR-siwis-medium.onnx'), args)

    def test_no_speech_available(self):
        with patch.object(speech, 'voices', return_value={}):
            self.assertIsNone(speech.command(None, 'Bonjour'))
