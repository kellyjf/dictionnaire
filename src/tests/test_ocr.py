import gzip
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from gui import QApplication, Dictionary, fold
from ocr import heading, lines, publish, section, split_group
from robert import Combinations, matches
from storage import initialize_schema


class ImportTests(unittest.TestCase):
    def test_columns_and_separators(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'scan.gz'
            with gzip.open(file, 'wt') as out:
                for i, (x, y, h, token) in enumerate([
                    (865, 180, 28, 'droite'), (190, 85, 33, 'titre'),
                    (218, 300, 25, 'fort'), (310, 308, 6, ':'),
                    (330, 300, 25, 'intense'), (450, 304, 14, ':'),
                    (470, 300, 25, 'illustration')
                ]):
                    out.write(f'5\t1\t1\t1\t{min(i,2)}\t1\t{x}\t{y}\t6\t{h}\t90\t{token}\n')
            result = list(lines(file))
            self.assertEqual([r[2] for r in result], ['fort · intense : illustration', 'droite'])
            parts = list(split_group(1, 11, 'test', [(result[0][2], 90)]))
            self.assertEqual(parts[1][1][3:5], ('intense', 'illustration'))
        self.assertEqual(heading('labsence rom fém.', section('©w absence + VERBE')), 'absence')
        self.assertEqual(section('© VERBE + accord'), 'VERBE + accord')

    def test_replace_search_and_display(self):
        app = QApplication.instance() or QApplication([])
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.execute("INSERT INTO entries(word,model,cost_usd) VALUES('test','test',0)")
        db.commit()
        rows = [('page', (i, 'texte', 'test')) for i in range(10, 1021)]
        rows += [('article', (1, 'accord', 'accord nom masc.', 16)),
                 ('item', (1, 16, 'VERBE + accord', 'négocier', 'exemple', 89))]
        with patch('ocr.records', return_value=rows):
            publish(None, db)
            publish(None, db)
        self.assertEqual(matches(db, 'negocier'), {1})
        self.assertEqual(matches(db, '" OR *'), set())
        self.assertEqual(db.execute('SELECT count(*) FROM entries').fetchone(), (1,))
        self.assertEqual(db.execute('SELECT count(*) FROM collocations_robert').fetchone(), (1,))
        window = Dictionary(db)
        self.addCleanup(window.close)
        dialog = Combinations(window, 'négocier', fold)
        self.assertEqual(dialog.items.rowCount(), 1)
        self.assertIn('exemple', dialog.text.toPlainText())
        dialog.search.setText('accord')
        dialog.filter()
        self.assertIn('PDF 16', dialog.text.toPlainText())
        app.processEvents()

    def test_table_frequency_and_alphabetical_fallback(self):
        app = QApplication.instance() or QApplication([])
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.execute("INSERT INTO pages_robert VALUES (16,'texte','test')")
        db.execute("INSERT INTO articles_robert VALUES (1,'accord','accord nom masc.',16)")
        db.executemany("INSERT INTO frequencies VALUES (?,?,0,0,?)",
                       [(1,'trouver',100), (2,'accepter',9)])
        db.executemany("INSERT INTO collocations_robert VALUES (NULL,1,16,'VERBE + accord',?,NULL,90)",
                       [(w,) for w in ('signer','établir','accepter','trouver')])
        window = Dictionary(db)
        self.addCleanup(window.close)
        view = window.robert

        def words():
            return [view.table.item(i, 0).text() for i in range(view.table.rowCount())]

        self.assertEqual(words(), ['trouver','accepter','établir','signer'])
        view.sort_by(1)
        self.assertEqual(words(), ['accepter','trouver','établir','signer'])
        view.sort_by(0)
        self.assertEqual(words(), ['accepter','établir','signer','trouver'])
        self.assertEqual(view.table.item(1, 1).text(), '—')
        self.assertIn('trouver', view.text.toPlainText())
        with patch.object(view, 'source_page') as open_page:
            view.table.cellClicked.emit(0, 4)
            open_page.assert_called_once_with(16)
        app.processEvents()
