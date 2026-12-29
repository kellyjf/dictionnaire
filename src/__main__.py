"""Launch the desktop dictionary from the installed command or python -m dictionnaire."""
from pathlib import Path
import sys


def main():
    # Match the sibling imports of python src/gui.py only inside this application.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from gui import main as run
    return run()


def export_pack():
    """Export from an explicitly selected library without starting the desktop app."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from lesson_pack import main as run
    return run()


if __name__ == '__main__':
    sys.exit(main())
