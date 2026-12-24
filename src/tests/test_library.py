from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from consolidate import copy_tables
from library_db import consolidated, restore_files, store_file
from storage import initialize_schema
from transfer import dictionary_snapshot


class LibraryTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/'library.db'
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE library_files(name TEXT PRIMARY KEY,stamp,sha256,content)')

    def test_restore_missing_only(self):
        pdf = self.root/'sources/test.pdf'
        pdf.parent.mkdir()
        pdf.write_bytes(b'book')
        with self.db:
            store_file(self.db, pdf, self.root)
        dest = self.root/'copy'
        restore_files(self.path, dest)
        copy = dest/'sources/test.pdf'
        self.assertEqual(copy.read_bytes(), pdf.read_bytes())
        self.assertEqual(copy.stat().st_mtime_ns, pdf.stat().st_mtime_ns)
        copy.write_bytes(b'new')
        restore_files(self.path, dest)
        self.assertEqual(copy.read_bytes(), b'new')

    def test_distinct_page_tables_and_search_ids(self):
        self.db.executescript("""
            ATTACH ':memory:' AS difficulty;
            ATTACH ':memory:' AS grammar;
            CREATE TABLE difficulty.pages(book);
            INSERT INTO difficulty.pages VALUES ('guide');
            CREATE TABLE grammar.pages(title);
            INSERT INTO grammar.pages VALUES ('grammar');
            CREATE VIRTUAL TABLE grammar.search_fts USING fts5(body);
            INSERT INTO grammar.search_fts(rowid,body) VALUES(42,'accord');
        """)
        copy_tables(self.db, 'difficulty')
        copy_tables(self.db, 'grammar')
        self.assertEqual(self.db.execute('SELECT * FROM main.pages_difficultes').fetchone(), ('guide',))
        self.assertEqual(self.db.execute('SELECT * FROM main.pages').fetchone(), ('grammar',))
        self.assertEqual(self.db.execute(
            "SELECT rowid FROM main.search_fts WHERE search_fts MATCH 'accord'").fetchone(), (42,))

    def test_lexical_export_excludes_personal_data(self):
        initialize_schema(self.db)
        with self.db:
            self.db.execute('CREATE TABLE questions(body)')
            self.db.execute("INSERT INTO questions VALUES('private')")
            self.db.execute("INSERT INTO entries(word,model,cost_usd) VALUES('mot','test',0)")
        dest = self.root/'lex.db'
        dictionary_snapshot(self.path, dest)
        self.assertFalse(consolidated(dest))
        with closing(sqlite3.connect(dest)) as db:
            self.assertEqual(db.execute('SELECT word FROM entries').fetchone(), ('mot',))
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='questions'").fetchone())
