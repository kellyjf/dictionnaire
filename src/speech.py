"""Offline French speech backends. No user text leaves the computer."""
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
import re
import shutil
import subprocess
import sys

VOICE_KEY = 'voice_' + sys.platform
MODELS = Path(__file__).resolve().parents[1] / 'data/voices'


@lru_cache
def voices():
    if sys.platform == 'darwin':
        result = {}
        try:
            listing = subprocess.check_output(['/usr/bin/say', '-v', '?'], text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return {'Flo (French (France))': 'Flo · France'}
        for line in listing.splitlines():
            match = re.match(r'(.+?)\s+fr_(FR|CA|BE|CH)\s+', line)
            if match:
                voice, country = match.groups()
                result[voice] = voice.replace(' (French (France))', '').replace(' (French (Canada))', '') + ' · ' + country
        # The first installed voice is the default for playback and the preferences panel.
        def priority(name):
            base = name.split(' (')[0]
            quality = 0 if '(Premium)' in name else 1 if '(Enhanced)' in name else 2
            return (not result[name].endswith(' · FR'), quality,
                    base not in ('Audrey', 'Aurélie', 'Flo'), name)
        return {name: result[name] for name in sorted(result, key=priority)}
    result = {}
    if find_spec('piper') and shutil.which('aplay'):
        for model in sorted(MODELS.glob('fr_*.onnx')):
            if model.with_suffix('.onnx.json').exists():
                result[model.name] = f'Piper · {model.stem}'
    if shutil.which('spd-say'):
        for key in ('female1','female2','female3','male1'):
            result[key] = 'Synthèse système · ' + key
    return result


def command(key, text):
    available = voices()
    if not available:
        return None
    if key not in available:
        key = next(iter(available))
    if sys.platform == 'darwin':
        return '/usr/bin/say', ['-v', key, ' ' + text]
    if key.endswith('.onnx'):
        return sys.executable, ['-m', 'piper', '-m', str(MODELS / key), '-f', '-']
    return 'spd-say', ['-w', '-l', 'fr', '-t', key, ' ' + text]
