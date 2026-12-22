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
        result = {'Flo (French (France))': 'Flo · France'}
        try:
            listing = subprocess.check_output(['/usr/bin/say', '-v', '?'], text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return result
        for line in listing.splitlines():
            match = re.match(r'(.+?)\s+fr_(FR|CA|BE|CH)\s+', line)
            if match:
                voice, country = match.groups()
                result[voice] = voice.replace(' (French (France))', '').replace(' (French (Canada))', '') + ' · ' + country
        return result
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
