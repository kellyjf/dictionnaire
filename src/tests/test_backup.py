from contextlib import closing
from pathlib import Path
import sqlite3
import json
import os
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import QSettings
from backup import backup, choices, Drive, linux_drives, remember, preferences


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.grammar = self.root/'grammar'
        self.grammar.mkdir()
        self.standalone = self.root/'standalone'
        self.standalone.mkdir()
        self.native = QSettings(str(self.root/'native.ini'), QSettings.IniFormat)
        def fake_settings(org, app):
            if org == 'Dictionnaire':
                return self.native
            if org == 'french-grammar-db':
                return QSettings(str(self.root/'grammar.ini'), QSettings.IniFormat)
            return QSettings(org, app)
        for mock in (patch.dict(os.environ, GRAMMAIRE_CONFIG_DIR=str(self.grammar)),
                     patch('backup.standalone_folder', return_value=self.standalone),
                     patch('backup.QSettings', side_effect=fake_settings, IniFormat=QSettings.IniFormat,
                           NoError=QSettings.NoError)):
            mock.start()
            self.addCleanup(mock.stop)
        self.dest = self.root / 'USB'
        self.dest.mkdir()
        self.drive = Drive(self.dest, '')
        (self.root/'data').mkdir()
        self.db = self.root/'data/dictionnaire.db'
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('CREATE TABLE library_files(name)')

    def run_copy(self):
        return backup(self.drive, lambda message: None, self.db)

    def test_requires_consolidated_library(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('DROP TABLE library_files')
        with self.assertRaises(ValueError):
            self.run_copy()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_distinct_single_files(self):
        first = self.run_copy()
        second = self.run_copy()
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file())
        self.assertEqual(len(list(self.dest.glob('*.zip'))), 2)

    def test_failed_snapshot_is_not_published(self):
        with patch('backup.snapshot', side_effect=OSError('full')), self.assertRaises(OSError):
            self.run_copy()
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_external_partition_and_last_used(self):
        part = dict(tran=None, rm=False, ro=False, uuid='abc', mountpoints=[str(self.dest)])
        disk = dict(tran='usb', rm=False, ro=False, uuid=None, mountpoints=[None],
                    children=[part, dict(part, uuid='readonly', ro=True)])
        found = list(linux_drives([disk, dict(part, uuid='internal')]))
        self.assertEqual(found, [Drive(self.dest, 'abc')])
        prefs = QSettings(str(self.root/'test.ini'), QSettings.IniFormat)
        with patch('backup.settings', return_value=prefs):
            remember(found[0])
            with patch('backup.drives',return_value=[Drive(self.dest, 'other')]):
                self.assertEqual(choices()[1], -1)
                with self.assertRaises(OSError):
                    backup(found[0], source=self.db)
            with patch('backup.drives',return_value=[Drive(self.root/'moved', 'abc')]):
                self.assertEqual(choices()[1], 0)

    def test_restore_files_progress_and_settings(self):
        self.native.setValue('recentWords', ['été', 'école'])
        self.native.setValue('apiKey', 'omit-me')
        (self.grammar/'config.toml').write_text('[app]\nfit="width"\napi_key="omit-me"')
        (self.grammar/'history.json').write_text('["école"]')
        for name in ('sources/book.pdf', 'exports/visuals/0001.png', 'exports/Visuel.pdf',
                     'data/voices/fr_FR.onnx.json', 'data/before-test.db', 'exports/old.zip',
                     'exports/key.json', 'sources/.hidden.pdf'):
            path = self.root/name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b'test')
        (self.root/'sources/link.pdf').symlink_to(self.root/'exports/key.json')
        with closing(sqlite3.connect(self.standalone/'vowel_lab.db')) as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE attempts(score)')
            db.execute('INSERT INTO attempts VALUES(9)')
            db.commit()
            result = self.run_copy()
        dest = self.root/'restore'
        with ZipFile(result) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(dest)
            self.assertNotIn(b'omit-me', archive.read('local/grammaire/config.toml'))
            self.assertIn(b'width', archive.read('local/grammaire/config.toml'))
            self.assertNotIn(b'omit-me', archive.read('local/settings/dictionary.ini'))
            for name in ('data/before-test.db', 'exports/old.zip', 'exports/key.json',
                         'sources/link.pdf', 'sources/.hidden.pdf'):
                self.assertNotIn(name, archive.namelist())
        for name in ('sources/book.pdf', 'exports/Visuel.pdf', 'exports/visuals/0001.png',
                     'data/voices/fr_FR.onnx.json', 'local/grammaire/history.json'):
            self.assertTrue((dest/name).exists(), name)
        with closing(sqlite3.connect(dest/'local/Voyelles/vowel_lab.db')) as db:
            self.assertEqual(db.execute('SELECT score FROM attempts').fetchone(), (9,))
        self.native.remove('recentWords')
        preferences(dest/'local/settings', restore=True)
        self.assertEqual(self.native.value('recentWords'), ['été', 'école'])

    def test_fat32_parts_and_failed_verification(self):
        folder = self.root/'sources'
        folder.mkdir()
        for i in range(2):
            (folder/f'{i}.pdf').write_bytes(b'x'*9000)
        with patch('backup.QStorageInfo') as info, patch('backup.PART_LIMIT', 16000):
            info.return_value.fileSystemType.return_value = b'vfat'
            result = self.run_copy()
            with patch('backup.ZipFile.testzip', return_value='broken'), self.assertRaises(ValueError):
                self.run_copy()
        self.assertEqual(list(self.dest.iterdir()), [result])
        with ZipFile(result/'0001-databases.zip') as archive:
            plan = json.loads(archive.read('manifest.json'))['parts']
        self.assertEqual(list(plan), ['0001-databases.zip', '0002-files.zip', '0003-files.zip'])
        for name, members in plan.items():
            with ZipFile(result/name) as archive:
                self.assertTrue(set(members) <= set(archive.namelist()))
