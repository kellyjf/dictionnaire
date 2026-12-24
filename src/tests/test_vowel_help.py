"""Offline Help, shortcut routing and portable build metadata."""
from importlib.util import find_spec
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel

from voyelles.help import HelpWindow, MANUALS, manual_path
from voyelles.lab import Lab, TargetGame
from voyelles.manual import CHAPTERS, PAGE, TOPICS
from voyelles.version import version_label


class ManualTests(unittest.TestCase):
    @unittest.skipUnless(find_spec('reportlab') and find_spec('pymupdf'),
                         'PDF generation uses the full project requirements')
    def test_offline_build_and_printed_destinations(self):
        import pymupdf
        project = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / 'docs').mkdir()
            shutil.copyfile(project / 'docs/vowel_lab.md', folder / 'docs/vowel_lab.md')
            subprocess.run([sys.executable, '-B', str(project / 'src/build_voyelles_guide.py'), '--manuals-only'],
                           cwd=folder, check=True, timeout=45, env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
            exports = folder / 'exports'
            self.assertEqual({p.name for p in exports.iterdir()}, set(MANUALS))
            with pymupdf.open(exports / 'voyelles_user_manual.pdf') as pdf:
                self.assertEqual([b[1] for b in pdf.get_toc() if b[0] == 1][2:], list(CHAPTERS))
                destinations = {link['page']+1 for link in pdf[1].get_links()}
                self.assertEqual(destinations, set(range(3, len(pdf)+1)))
                for key, number in PAGE.items():
                    page = pdf[number-1]
                    self.assertIn(TOPICS[key].title, page.get_text())
                    self.assertIn(1, [link['page'] for link in page.get_links()])
                for page in (pdf[1], pdf[-1]):
                    numbers = [(x, y, int(word)) for x, y, _, _, word, *_ in page.get_text('words')
                               if word.isdigit() and y < 735]
                    self.assertGreaterEqual(len(numbers), len(PAGE))
                    for x, y, number in numbers:
                        self.assertTrue(any((x+3,y+6) in link['from'] and link['page']+1 == number
                                            for link in page.get_links()), number)


class HelpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.lab.system_voice.speak = Mock(return_value=True)
        self.addCleanup(self.lab.close)
        self.lab.show()
        self.app.processEvents()

    def test_button_and_f1_follow_the_screen_without_restarting_the_round(self):
        lab = self.lab
        self.assertTrue(lab.help_button.isVisible())
        lab.help_button.click()
        reader = lab.findChild(HelpWindow)
        self.assertIn(TOPICS['start'].title, reader.article.toPlainText())
        reader.close()
        lab.lesson.click()
        lab.skip.click()
        for tab, key in [(0,'lesson'), (2,'progress'), (1,'calibrate')]:
            lab.tabs.setCurrentIndex(tab)
            lab.activateWindow()
            self.app.processEvents()
            QTest.keyClick(lab, Qt.Key_F1)
            self.assertTrue(reader.isVisible())
            self.assertIn(TOPICS[key].title, reader.article.toPlainText())
            reader.close()
        lab.tabs.setCurrentIndex(0)
        self.assertEqual(lab.goal.text(),'tout')
        self.assertEqual(len(lab.findChildren(HelpWindow)),1)

    def test_dialog_shortcut_and_version(self):
        lab = self.lab
        dialog = TargetGame(lab)
        dialog.open()
        dialog.activateWindow()
        self.app.processEvents()
        QTest.keyClick(dialog, Qt.Key_F1)
        reader = dialog.findChild(HelpWindow)
        self.assertIn(TOPICS['live'].title, reader.article.toPlainText())
        self.assertEqual(reader.revision.text(), lab.revision)
        self.assertIn(lab.revision, [label.text() for label in lab.settings.findChildren(QLabel)])
        dialog.reject()
        self.assertFalse(reader.isVisible())

    def test_search_no_results_and_related_topics(self):
        self.lab.help_button.click()
        reader = self.lab.findChild(HelpWindow)
        reader.search.setText('nonexistentterm')
        self.assertTrue(reader.count.text().startswith('0 of '))
        self.assertIn('No topics',reader.article.toPlainText())
        reader.search.setText('gentle buzz')
        self.assertEqual(reader.count.text(),f'1 of {len(PAGE)} topics')
        self.assertIn(TOPICS['consonants'].title, reader.article.toPlainText())
        for key in PAGE:
            reader.go(key)
            self.assertIn(TOPICS[key].title, reader.article.toPlainText())
            self.assertFalse(reader.search.text())
        self.assertEqual(set(PAGE),set(TOPICS))

    def test_each_pdf_is_local_in_both_layouts(self):
        self.lab.help_button.click()
        reader = self.lab.findChild(HelpWindow)
        with TemporaryDirectory() as temp, patch('voyelles.help.QDesktopServices.openUrl',return_value=True) as launch:
            root = Path(temp)
            for folder,package in [('docs','voyelles'), ('exports','src/voyelles')]:
                (root/folder).mkdir()
                for name in MANUALS:
                    target = root/folder/name
                    target.touch()
                    self.assertEqual(manual_path(name,root/package),target)
                    with patch('voyelles.help.manual_path',return_value=target):
                        reader.files[name].click()
                    self.assertEqual(launch.call_args.args[0].toLocalFile(), str(target))
            self.assertEqual(launch.call_count, 2*len(MANUALS))

    def test_portable_version_and_uncommitted_changes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            package = root/'src'/'voyelles'
            package.mkdir(parents=True)
            (root/'.git').mkdir()
            stamp = 'abc1234  ·  2026-12-24 09:30:00 -0700'
            with patch('voyelles.version.subprocess.check_output',side_effect=[stamp,' M lab.py']):
                self.assertEqual(version_label(package),'Git '+stamp+'  ·  local changes')
            with patch('voyelles.version.subprocess.check_output',side_effect=FileNotFoundError):
                self.assertEqual(version_label(package),'Git revision unavailable')
                (package/'version.txt').write_text('Git '+stamp+'\n')
                self.assertEqual(version_label(package),'Git '+stamp)
