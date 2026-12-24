from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import QSettings
from backup import backup, choices, Drive, linux_drives, remember


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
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
        self.assertEqual(len(list(self.dest.glob('*.db'))), 2)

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
