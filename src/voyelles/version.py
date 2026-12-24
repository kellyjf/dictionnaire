"""Identify the running checkout or the source used to build a portable copy."""
from pathlib import Path
import subprocess


def version_label(package=Path(__file__).resolve().parent):
    stamp = package / 'version.txt'
    try:
        if stamp.is_file():
            return stamp.read_text(encoding='utf-8').strip()
        root = package.parent.parent
        if package.parent.name == 'src' and (root / '.git').exists():
            def git(*args):
                return subprocess.check_output(
                    ['git', '--no-optional-locks', *args], cwd=root, stderr=subprocess.DEVNULL,
                    text=True, timeout=2).strip()

            revision = git('log', '-1', '--format=%h  ·  %ci', 'HEAD')
            changes = git('status', '--porcelain', '--', 'src/voyelles')
            return 'Git ' + revision + ('  ·  local changes' if changes else '')
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return 'Git revision unavailable'
