import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import subprocess
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from PyQt5.QtCore import QLocale
from voyelles.__main__ import profile_path
from voyelles.lab import open_profile
from voyelles.system_voice import SystemVoice


class StandaloneTests(unittest.TestCase):
    def test_launch_isolated_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp) / 'voyelles'
            shutil.copytree(Path(__file__).resolve().parents[1] / 'voyelles', package,
                            ignore=shutil.ignore_patterns('__pycache__'))
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYTHONDONTWRITEBYTECODE='1')
            env.pop('PYTHONPATH', None)
            subprocess.run([sys.executable, 'voyelles', '--help'], cwd=temp, env=env,
                           check=True, capture_output=True, timeout=20)
            subprocess.run([sys.executable, '-c', """
import sys
from pathlib import Path
from voyelles.lab import Lab, QApplication
app = QApplication([])
profile = Path('local profile.db')
w = Lab(profile)
w.show()
app.processEvents()
assert not w.profile_error and w.speech is None
w.db.execute("INSERT INTO guides VALUES ('Male','y',305,1800)")
w.db.commit()
w.close()
w = Lab(profile)
assert w.chart.centers['Male','y'] == (305,1800)
w.tabs.setCurrentIndex(2)
w.close()
assert 'library_db' not in sys.modules and 'speech' not in sys.modules
"""], cwd=temp, env=env, timeout=20, check=True)

    def test_profile_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test profile.db'
            self.assertEqual(profile_path(str(path)), path.resolve())
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE unrelated(x)')
            with self.assertRaises(argparse.ArgumentTypeError):
                profile_path(str(path))
            trainer = path.with_name('trainer.db')
            with closing(open_profile(trainer)):
                self.assertEqual(profile_path(str(trainer)), trainer.resolve())

    def test_french_voice_selection(self):
        backend = SystemVoice()
        engine = Mock()
        french = QLocale('fr_FR')
        engine.availableLocales.return_value = [QLocale('en_US'), french]
        engine.locale.return_value = french
        voice = Mock()
        voice.name.return_value = 'Test'
        engine.availableVoices.return_value = [voice]
        with patch('PyQt5.QtTextToSpeech.QTextToSpeech', return_value=engine):
            self.assertEqual(list(backend.voices()), ['Test · fr_FR'])
            self.assertTrue(backend.speak(None, 'rue'))
            engine.setVoice.assert_called_once_with(voice)
            engine.say.assert_called_once_with('rue')
            backend.stop()
            engine.stop.assert_called_once()
