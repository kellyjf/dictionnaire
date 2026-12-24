import unittest
from unittest.mock import patch

import speech


class SpeechTests(unittest.TestCase):
    def test_mac_prefers_installed_french_premium_then_enhanced(self):
        listing = """Amélie fr_CA # Bonjour
Flo (French (France)) fr_FR # Bonjour
Aurélie (Enhanced) fr_FR # Bonjour
Samantha en_US # Hello
"""
        with patch.object(speech.sys, 'platform', 'darwin'), patch.object(
                speech.subprocess, 'check_output') as installed:
            self.addCleanup(speech.voices.cache_clear)
            for expected, extra in [('Audrey (Premium)', 'Audrey (Premium) fr_FR # Bonjour'),
                                    ('Aurélie (Enhanced)', '')]:
                speech.voices.cache_clear()
                installed.return_value = listing + extra
                self.assertEqual(speech.command(None, 'Bonjour')[1][1], expected)
                self.assertEqual(speech.command('Amélie', 'Bonjour')[1][1], 'Amélie')
                self.assertNotIn('Samantha', speech.voices())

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
