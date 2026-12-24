from contextlib import closing
from pathlib import Path
import shutil
import subprocess
import sqlite3
from tempfile import TemporaryDirectory
import unittest
import unicodedata
from unittest.mock import patch

import sync_denver as sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'dictionnaire.db'
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript('CREATE TABLE library_files(name); CREATE TABLE entries(word);')
        for name, replacement in [('DB', self.db), ('ROOT', self.db.parent), ('remote', None)]:
            mock = patch.object(sync, name, replacement) if replacement else patch.object(sync, name)
            value = mock.start()
            self.addCleanup(mock.stop)
            if name == 'remote':
                self.remote = value
        available = patch('sync_denver.shutil.which', return_value='/usr/bin/rsync')
        available.start()
        self.addCleanup(available.stop)
        runner = patch('sync_denver.subprocess.run')
        self.upload = runner.start()
        self.addCleanup(runner.stop)

    def comparison(self, checksum, newer=False):
        modified = self.db.stat().st_mtime_ns + (1 if newer else -1)
        self.remote.return_value = f'{checksum}\n{modified}\n99999999\nstamp\n'

    def test_skip_db_still_syncs_files_and_checks_git(self):
        with patch.object(sync, 'sync_database') as database, patch.object(sync, 'sync_files') as files:
            for preview, action in [(True, 'check-files'), (False, 'pull-files')]:
                sync.sync(check_only=preview, skip_db=True)
                database.assert_not_called()
                self.assertEqual(self.remote.call_args.args[0], action)
                files.assert_called_once_with(preview)
                files.reset_mock()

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

    def test_media_even_when_database_matches(self):
        root = self.db.parent
        included = ['sources/Hansé (1).pdf', 'exports/Hansé (1) - OCR.pdf',
                    'exports/nuances/55.png', 'exports/media/videos/mot.mp4',
                    'exports/flashcards/test.wav', 'exports/visuals/0001.png',
                    'exports/cycling/winter.png', 'exports/Visuel - La vie quotidienne.pdf',
                    'exports/Visuel - La vie quotidienne - Compact.pdf',
                    'exports/voyelles_user_manual.pdf', 'exports/voyelles_installation.pdf',
                    'exports/voyelles_reference.pdf', 'data/pronunciation_pack.db',
                    'data/voices/fr_FR.onnx', 'data/voices/fr_FR.onnx.json',
                    'data/tessdata/fra.traineddata']
        for name in included + ['exports/Livret.pdf', 'sources/grammar.db', 'exports/backup.tar.gz',
                                'exports/nuances/.hidden.png', 'exports/nuances/tmp123',
                                'data/vowel_lab.db', 'data/dictionnaire.db', 'data/voices/key.json',
                                'data/old.db', 'exports/visuals/history.json', 'exports/Nuances-1.pdf']:
            path = root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.touch()
        (root / 'exports/nuances/link.png').symlink_to(self.db)
        self.comparison(sync.sha256(self.db))
        for preview in (True, False):
            self.upload.reset_mock()
            sync.sync(check_only=preview)
            self.upload.assert_called_once()
            command = self.upload.call_args.args[0]
            self.assertEqual(command[0], 'rsync')
            self.assertIn('--update', command)
            self.assertNotIn('--delete', command)
            self.assertEqual('--dry-run' in command, preview)
            self.assertEqual(command[-1], 'denver:src/dictionnaire/')
            manifest = self.upload.call_args.kwargs['input'].decode()
            self.assertEqual(unicodedata.normalize('NFC', manifest).split('\0'), sorted(included) + [''])

    def test_files_after_install_only_on_success(self):
        self.comparison('different')
        with patch.object(sync, 'sync_files') as files:
            sync.sync()
            files.assert_called_once_with(False)
            self.comparison('different', newer=True)
            with self.assertRaises(ValueError):
                sync.sync()
            files.assert_called_once_with(False)

    def test_failed_delta_cleans_stage_without_install(self):
        self.comparison('different')
        self.upload.side_effect = subprocess.CalledProcessError(23, 'rsync')
        with self.assertRaises(subprocess.CalledProcessError):
            sync.sync()
        command = self.upload.call_args.args[0]
        self.assertIn('--copy-dest=..', command)
        self.assertNotIn('--inplace', command)
        token = self.remote.call_args.args[1]
        self.assertTrue(command[-1].endswith(f'/dictionnaire.db.incoming-{token}/'))
        self.assertEqual([call.args[0] for call in self.remote.call_args_list], ['check', 'clean'])


@unittest.skipUnless(shutil.which('rsync'), 'requires local rsync')
class DeltaTests(unittest.TestCase):
    def test_same_size_same_time_sqlite_edit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root/'local/dictionnaire.db'
            current = root/'data/dictionnaire.db'
            stage = root/'data/dictionnaire.db.incoming-test'
            source.parent.mkdir()
            current.parent.mkdir()
            with closing(sqlite3.connect(source)) as db:
                db.executescript("CREATE TABLE t(value); INSERT INTO t VALUES ('abc'), (randomblob(1048576));")
                shutil.copy2(source, current)
                db.executescript("UPDATE t SET value='xyz' WHERE rowid=1;")
            shutil.copystat(current, source)
            before = sync.sha256(current)
            self.assertNotEqual(before, sync.sha256(source))
            sync.upload_snapshot(source, str(stage) + '/')
            self.assertEqual(sync.sha256(current), before)
            self.assertEqual(sync.sha256(stage/source.name), sync.sha256(source))
