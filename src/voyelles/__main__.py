"""Run with python -m voyelles from the parent of the package."""
import argparse
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

from PyQt5.QtWidgets import QApplication

if __package__:
    from .lab import Lab
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voyelles.lab import Lab


def profile_path(value):
    path = Path(value).expanduser().resolve()
    if path.exists():
        if not path.is_file():
            raise argparse.ArgumentTypeError('Choose a trainer database file.')
        if path.stat().st_size:
            try:
                with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
                    db.execute('SELECT vowel,f1,f2,rate,audio FROM samples LIMIT 0')
            except sqlite3.Error as error:
                raise argparse.ArgumentTypeError('Choose an existing Voyelles profile or a new file.') from error
    return path


def main(window_type=Lab):
    parser = argparse.ArgumentParser(description='Voyelles · French vowel practice')
    parser.add_argument('--profile', type=profile_path, help='Trainer SQLite file for calibration and progress')
    args, qt_args = parser.parse_known_args()
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName('Voyelles')
    window = window_type(args.profile) if args.profile else window_type()
    window.show()
    return app.exec_()


if __name__ == '__main__':
    sys.exit(main())
