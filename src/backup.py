"""Back up the library, reference files, preferences and Voyelles progress to a mounted external drive."""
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
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from PyQt5.QtCore import QSettings, QStandardPaths, QStorageInfo
from sync_denver import MEDIA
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


QT_APPS = {
    'dictionary': ('Dictionnaire', 'Dictionnaire', ('recentWords', 'interfaceLanguage',
                                                   'visual/', 'nuances/', 'englishDisplay/', 'backup/')),
    'grammar': ('french-grammar-db', 'desktop', ('geometry3', 'win/')),
}


def preferences(directory, restore=False):
    """Use a portable Qt file instead of copying macOS plists or Linux settings."""
    for name, (organization, app, allowed) in QT_APPS.items():
        path = directory / (name + '.ini')
        native = QSettings(organization, app)
        native.setFallbacksEnabled(False)
        portable = QSettings(str(path), QSettings.IniFormat)
        source, target = (portable, native) if restore else (native, portable)
        source.sync()
        if source.status() != QSettings.NoError:
            raise OSError(f'Cannot read {name} settings')
        for key in source.allKeys():
            if any(key.startswith(k) if k.endswith('/') else key == k for k in allowed):
                target.setValue(key, source.value(key))
        target.sync()
        if target.status() != QSettings.NoError:
            raise OSError(f'Cannot save {name} settings')


def standalone_folder():
    base = QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)
    return (Path(base) if base else Path.home()) / 'Voyelles'


def inventory(source, profile=None):
    root = source.parent.parent
    databases = {'data/dictionnaire.db': source}
    files = {}
    for folder, prefix in ((root/'data', 'data'), (standalone_folder(), 'local/Voyelles')):
        for name in ('vowel_lab.db', 'pronunciation_pack.db'):
            path = folder/name
            if path.is_file() and not path.is_symlink():
                databases[f'{prefix}/{name}'] = path
    if profile:
        profile = profile.expanduser().resolve(strict=True)
        if profile not in databases.values():
            databases['local/custom/vowel_lab.db'] = profile
    for name, path in list(databases.items()):
        if not name.endswith('/vowel_lab.db'):
            continue
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vocabulary_pack'").fetchone():
                continue
            saved = db.execute('SELECT path FROM vocabulary_pack WHERE id=1').fetchone()
        if saved and saved[0]:
            pack = Path(saved[0])
            if pack.is_absolute() and pack.is_file() and not pack.is_symlink() and pack not in databases.values():
                with closing(sqlite3.connect(pack.as_uri()+'?mode=ro', uri=True)) as db:
                    if db.execute('PRAGMA application_id').fetchone()[0] == 0x564F5950:
                        databases['local/packs/'+name.split('/')[-2]+'/pronunciation_pack.db'] = pack
    config = Path(os.environ.get('GRAMMAIRE_CONFIG_DIR') or Path.home()/'.config/grammaire')
    for name in ('config.toml', 'history.json'):
        path = config/name
        if path.is_file() and not path.is_symlink():
            files['local/grammaire/'+name] = path
    for folder in ('sources', 'exports', 'data/voices', 'data/tessdata'):
        base = root/folder
        if not base.exists() or base.is_symlink():
            continue
        for directory, dirs, names in os.walk(base, onerror=raise_walk_error):
            dirs[:] = [d for d in dirs if not d.startswith('.')]
            for name in names:
                path = Path(directory)/name
                if name.startswith('.') or path.is_symlink() or not path.is_file():
                    continue
                rel = path.relative_to(root)
                suffix = path.suffix.lower()
                if (suffix == '.pdf' or
                    (folder == 'exports' and rel.parts[1] in
                     {'nuances', 'visuals', 'cycling', 'media', 'flashcards', 'audio', 'video', 'videos'}
                     and suffix in MEDIA) or
                    (folder == 'data/voices' and name.endswith(('.onnx', '.onnx.json'))) or
                    (folder == 'data/tessdata' and suffix == '.traineddata')):
                    files[rel.as_posix()] = path
    return databases, files


def raise_walk_error(error):
    raise error


# Leave room for ZIP headers, the manifest and live database growth below 4 GiB.
PART_LIMIT = 3900 * 1024**2


def export_preferences(temp, files):
    preferences(temp)
    for path in temp.glob('*.ini'):
        files['local/settings/'+path.name] = path
    config = files.get('local/grammaire/config.toml')
    if not config:
        return
    # Older grammar configs may also contain unrelated service settings.
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    from grammar.prefs import DEFAULTS
    with config.open('rb') as stream:
        values = tomllib.load(stream)
    lines = []
    for section, keys in DEFAULTS.items():
        lines.append(f'[{section}]')
        for key in keys:
            value = values.get(section, {}).get(key)
            if isinstance(value, (str, int)):
                lines.append(f'{key} = {json.dumps(value, ensure_ascii=False)}')
    clean = temp/'config.toml'
    clean.write_text('\n'.join(lines)+'\n', encoding='utf-8')
    files['local/grammaire/config.toml'] = clean


def parts(databases, files, split):
    if not split:
        return {'library.zip': databases | files}
    result = {}
    for kind, entries in [('databases', databases), ('files', files)]:
        group = {}
        size = 0
        for name, path in entries.items():
            length = path.stat().st_size
            if length > PART_LIMIT:
                raise OSError(f'{name} > 3900 MiB. Use a single ZIP on exFAT.')
            if not group or size + length > PART_LIMIT:
                group = {}
                result[f'{len(result)+1:04d}-{kind}.zip'] = group
                size = 0
            group[name] = path
            size += length
    return result


def write_member(archive, name, path, database, temp):
    if database:
        copy = temp/'snapshot.db'
        snapshot(path.resolve(), copy)
        with closing(sqlite3.connect(copy.as_uri()+'?mode=ro', uri=True)) as db:
            if db.execute('PRAGMA foreign_key_check').fetchone():
                raise ValueError(f'Erreur de référence dans {name}')
        archive.write(copy, name)
        copy.unlink()
        return
    before = path.stat()
    archive.write(path, name)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size, after.st_mtime_ns, after.st_ino):
        raise OSError(f'File changed during backup: {name}')


def backup(drive, progress=print, source=DB, profile=None, split=False):
    if not consolidated(source):
        raise ValueError('Bibliothèque non consolidée. Synchronisez la base avant la sauvegarde.')
    if drive.uid and drive not in drives():
        raise OSError('Le volume sélectionné est déconnecté ou a changé.')
    dest = drive.path
    progress('Inventaire des fichiers…')
    databases, files = inventory(source, profile)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    with TemporaryDirectory() as folder, TemporaryDirectory(dir=dest, prefix='.backup-') as stage:
        temp = Path(folder)
        export_preferences(temp, files)
        size = sum(p.stat().st_size for p in (*databases.values(), *files.values()))
        filesystem = bytes(QStorageInfo(str(dest)).fileSystemType()).lower()
        if size > PART_LIMIT and filesystem in (b'vfat', b'fat', b'fat32', b'msdos'):
            split = True
        if shutil.disk_usage(dest).free < size:
            raise OSError('Espace disponible insuffisant.')
        plan = parts(databases, files, split)
        progress(f'{len(plan)} ZIP · ≈ {size / 1024**3:.2f} GiB')
        final = dest / (f'Dictionnaire-{stamp}' + ('' if split else '.zip'))
        bundle = Path(stage)/'bundle'
        bundle.mkdir(mode=0o700)
        for number, (filename, entries) in enumerate(plan.items(), 1):
            target = bundle/filename
            with ZipFile(target, 'x', strict_timestamps=False) as archive:
                if number == 1:
                    archive.writestr('manifest.json', json.dumps({
                        'created': stamp, 'parts': {(k if split else final.name): list(v) for k, v in plan.items()},
                        'restore': 'Extract all parts together. See docs/library.md.'
                    }, ensure_ascii=False, indent=2))
                for i, (name, path) in enumerate(entries.items(), 1):
                    if name in databases or i == 1 or i % 20 == 0 or i == len(entries):
                        progress(f'ZIP {number}/{len(plan)} · {i}/{len(entries)} · {name}')
                    write_member(archive, name, path, name in databases, temp)
            # FAT and exFAT use mount permissions instead of per-file modes.
            if filesystem not in (b'vfat', b'fat', b'fat32', b'msdos', b'exfat'):
                target.chmod(0o600)
            progress('Vérification de l’archive ZIP…')
            with ZipFile(target) as archive:
                if archive.testzip() is not None:
                    raise ValueError('Archive ZIP invalide')
        if final.exists():
            raise FileExistsError(final)
        (bundle if split else bundle/'library.zip').rename(final)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--list', action='store_true', help='List available destinations')
    options.add_argument('--last', action='store_true', help='Use the last successful destination only')
    options.add_argument('--destination', type=Path, help='Existing mounted drive or folder')
    options.add_argument('--restore-preferences', type=Path, metavar='FOLDER',
                         help='Import Qt preferences from an extracted backup folder')
    parser.add_argument('--split', action='store_true', help='Separate databases and files into numbered ZIPs')
    parser.add_argument('--profile', type=Path, help='Also include this custom Voyelles profile')
    args = parser.parse_args()
    if args.restore_preferences:
        folder = args.restore_preferences.resolve()/'local/settings'
        if not any(folder.glob('*.ini')):
            parser.error('No Qt settings found under local/settings')
        preferences(folder, restore=True)
        return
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
    result = backup(drive, profile=args.profile, split=args.split)
    remember(drive)
    print('Sauvegarde vérifiée', result)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, BadZipFile, sqlite3.Error) as exc:
        raise SystemExit(str(exc))
