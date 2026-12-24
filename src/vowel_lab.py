"""Dictionnaire launcher for the standalone Voyelles trainer."""
from contextlib import closing
import sqlite3
import sys

from library_db import ROOT, component
from speech import VOICE_KEY, command, voices
from voyelles.lab import Lab as StandaloneLab
from voyelles.__main__ import main


def saved_voice():
    try:
        path = component('apprentissage.db')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=.2)) as db:
            row = db.execute('SELECT value FROM settings WHERE key=?', (VOICE_KEY,)).fetchone()
            return row[0] if row else None
    except (OSError, sqlite3.Error):
        return None


class DictionarySpeech:
    label = 'Dictionary voice'
    voices = staticmethod(voices)

    @staticmethod
    def command(key, text):
        return command(key or saved_voice(), text)


class Lab(StandaloneLab):
    def __init__(self, profile=ROOT/'data/vowel_lab.db'):
        super().__init__(profile, speech=None if sys.platform == 'win32' else DictionarySpeech())


if __name__ == '__main__':
    sys.exit(main(Lab))
