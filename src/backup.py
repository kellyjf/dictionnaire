"""Back up the consolidated SQLite library to a mounted external drive."""
import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import plistlib
import shutil
import sqlite3
import subprocess
import sys
from tempfile import NamedTemporaryFile

from PyQt5.QtCore import QSettings
from library_db import DB, consolidated
from transfer import snapshot


@dataclass(frozen=True)
class Drive:
    path: Path
    uid: str

    def label(self):
        free = shutil.disk_usage(self.path).free / 1024**3
        return f'{self.path}  ·  {free:.1f} Gio disponibles'


def linux_drives(nodes, external=False):
    for node in nodes:
        removable = external or node['rm'] or node['tran'] == 'usb'
        if removable and not node['ro']:
            for mount in node['mountpoints'] or []:
                if mount and mount.startswith('/') and mount != '/':
                    yield Drive(Path(mount), node['uuid'] or mount)
        yield from linux_drives(node.get('children', []), removable)


def mac_drives():
    for path in Path('/Volumes').iterdir():
        if path.is_symlink() or not os.path.ismount(path):
            continue
        try:
            info = plistlib.loads(subprocess.check_output(
                ['diskutil', 'info', '-plist', str(path)], stderr=subprocess.DEVNULL, timeout=4))
        except (subprocess.SubprocessError, plistlib.InvalidFileException):
            continue
        if (info.get('Internal') is False and not info.get('ReadOnlyVolume')
                and info.get('BusProtocol') != 'Disk Image'):
            yield Drive(path, info.get('VolumeUUID') or str(path))


def drives():
    try:
        if sys.platform.startswith('linux'):
            data = subprocess.check_output(
                ['lsblk', '-J', '-o', 'NAME,TRAN,RM,UUID,MOUNTPOINTS,RO'], timeout=6)
            found = linux_drives(json.loads(data)['blockdevices'])
        elif sys.platform == 'darwin':
            found = mac_drives()
        elif sys.platform == 'win32':
            import ctypes
            found = (Drive(Path(p), p) for i in range(26) if
                     ctypes.windll.kernel32.GetDriveTypeW(p := chr(65+i) + ':/') == 2)
        else:
            return []
        return sorted({d for d in found if d.path.is_dir() and os.access(d.path, os.W_OK)},
                      key=lambda d: str(d.path))
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def settings():
    return QSettings('Dictionnaire', 'Dictionnaire')


def choices():
    found = drives()
    prefs = settings()
    uid = prefs.value('backup/drive', '', type=str)
    folder = prefs.value('backup/folder', '', type=str)
    if folder and Path(folder).is_dir() and os.access(folder, os.W_OK):
        found.insert(0, Drive(Path(folder), ''))
    return found, next((i for i,d in enumerate(found) if d.uid == uid), -1)


def remember(drive):
    prefs = settings()
    prefs.setValue('backup/drive', drive.uid)
    prefs.setValue('backup/folder', '' if drive.uid else str(drive.path))
    prefs.sync()


def backup(drive, progress=print, source=DB):
    if not consolidated(source):
        raise ValueError('Bibliothèque non consolidée. Synchronisez la base avant la sauvegarde.')
    if drive.uid and drive not in drives():
        raise OSError('Le volume sélectionné est déconnecté ou a changé.')
    dest = drive.path
    if shutil.disk_usage(dest).free < source.stat().st_size:
        raise OSError('Espace disponible insuffisant.')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    final = dest / f'Dictionnaire-{stamp}.db'
    with NamedTemporaryFile(prefix='.dictionnaire-', suffix='.partial', dir=dest, delete=False) as tmp:
        stage = Path(tmp.name)
    try:
        progress('Copie de la bibliothèque et contrôle d’intégrité…')
        snapshot(source, stage)
        progress('Vérification des références…')
        with closing(sqlite3.connect(stage.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError('Erreur de référence dans la copie.')
        if final.exists():
            raise FileExistsError(final)
        stage.rename(final)
    finally:
        stage.unlink(missing_ok=True)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--list', action='store_true', help='List available destinations')
    options.add_argument('--last', action='store_true', help='Use the last successful destination only')
    options.add_argument('--destination', type=Path, help='Existing mounted drive or folder')
    args = parser.parse_args()
    items, last = choices()
    if args.destination:
        path = args.destination.expanduser().resolve(strict=True)
        drive = next((d for d in items if d.path == path and d.uid), Drive(path, ''))
    elif args.last:
        if last < 0:
            parser.error('Dernière destination indisponible.')
        drive = items[last]
    else:
        for i, item in enumerate(items):
            print(i+1, '*' if i == last else ' ', item.label())
        if not items:
            print('Aucun volume détecté. Utilisez --destination DOSSIER.')
        if args.list:
            return
        if not items or not sys.stdin.isatty():
            parser.error('Indiquez --destination ou --last.')
        value = input('Destination (numéro, * par défaut) : ').strip()
        index = int(value)-1 if value else last
        if not 0 <= index < len(items):
            parser.error('Destination invalide.')
        drive = items[index]
    result = backup(drive)
    remember(drive)
    print('Sauvegarde vérifiée', result)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error) as exc:
        raise SystemExit(str(exc))
