from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import sync_denver as sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'dictionnaire.db'
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript('CREATE TABLE library_files(name); CREATE TABLE entries(word);')
        for name, replacement in [('DB', self.db), ('remote', None)]:
            mock = patch.object(sync, name, replacement) if replacement else patch.object(sync, name)
            value = mock.start()
            self.addCleanup(mock.stop)
            if name == 'remote':
                self.remote = value
        scp = patch('sync_denver.subprocess.run')
        self.upload = scp.start()
        self.addCleanup(scp.stop)

    def comparison(self, checksum, newer=False):
        modified = self.db.stat().st_mtime_ns + (1 if newer else -1)
        self.remote.return_value = f'{checksum}\n{modified}\n99999999\nstamp\n'

    def test_same_file_pulls_without_copy(self):
        self.comparison(sync.sha256(self.db), newer=True)
        with patch('sync_denver.snapshot') as snapshot:
            sync.sync()
            snapshot.assert_not_called()
        self.upload.assert_not_called()
        self.assertEqual(self.remote.call_args.args[0], 'pull')

    def test_previous_snapshot_and_new_local_write(self):
        copy = self.db.with_name('previous.db')
        sync.snapshot(self.db, copy)
        self.comparison(sync.sha256(copy))
        sync.sync()
        self.upload.assert_not_called()
        self.assertEqual(self.remote.call_args.args[0], 'pull')
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("INSERT INTO entries VALUES ('mot');")
        sync.sync()
        self.upload.assert_called_once()
        self.assertEqual(self.remote.call_args.args[0], 'install')

    def test_newer_denver_requires_force(self):
        self.comparison('different', newer=True)
        with self.assertRaisesRegex(ValueError, 'newer'):
            sync.sync()
        sync.sync(check_only=True, force=True)
        self.upload.assert_not_called()
        self.assertEqual(self.remote.call_args.args[0], 'check')
        sync.sync(force=True)
        self.upload.assert_called_once()
        self.assertEqual(self.remote.call_args.args[0], 'install')
