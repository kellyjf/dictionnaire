import os
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QSettings
from PyQt5.QtWidgets import QApplication, QCheckBox

from booklet_dialog import BookletDialog
from cards import Editor
from gui import Dictionary, startup_options, configure_platform
from interface_language import configure, english_checkbox
from nuance_levels import VARIABLE
from storage import initialize_schema


class InterfaceLanguage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(configure, None)
        self.path = str(Path(folder.name) / 'prefs.ini')
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        initialize_schema(self.db)

    def launch(self, *args):
        settings = QSettings(self.path, QSettings.IniFormat)
        window = Dictionary(self.db, settings=settings, language=startup_options(args).language)
        self.addCleanup(window.close)
        self.addCleanup(settings.sync)
        return window

    def test_nuance_row_buttons(self):
        from PyQt5.QtWidgets import QPushButton
        from nuance_editor import GroupEditor
        french = {'Ajouter un terme', 'Retirer la ligne', 'Monter', 'Descendre'}
        english = {'Add term', 'Remove row', 'Move up', 'Move down'}
        for language, expected in [('en', english), ('fr', french)]:
            configure(None, language)
            editor = GroupEditor(None, Path(self.path))
            self.addCleanup(editor.close)
            labels = {button.text() for button in editor.findChildren(QPushButton)}
            self.assertEqual(labels & (french | english), expected)

    def test_revision_label(self):
        from unittest.mock import patch
        with patch('practice.git_revision', return_value='abc1234  ·  2026-12-24 01:05:10 -0700'):
            window = self.launch()
        self.assertEqual(window.settings.revision.text(), 'abc1234  ·  2026-12-24 01:05:10 -0700')
        from practice import git_revision
        with patch('practice.subprocess.check_output', side_effect=FileNotFoundError):
            self.assertEqual(git_revision(), 'Révision indisponible')

    def test_platform(self):
        env = {}
        configure_platform('linux', env)
        self.assertEqual(env, {})
        env['WAYLAND_DISPLAY'] = 'wayland-0'
        configure_platform('linux', env)
        self.assertEqual(env['QT_QPA_PLATFORM'], 'wayland;xcb')
        env['QT_QPA_PLATFORM'] = 'offscreen'
        configure_platform('linux', env)
        self.assertEqual(env['QT_QPA_PLATFORM'], 'offscreen')

    def test_save_restart_and_override(self):
        french = self.launch()
        self.assertEqual(french.tabs.tabText(0), 'Dictionnaire')
        self.assertFalse(french.nuances.english.isChecked())
        self.assertFalse(BookletDialog(french.nuances).english.isChecked())
        french.settings.language.setCurrentIndex(1)
        from PyQt5.QtTest import QSignalSpy
        changes = QSignalSpy(french.settings.language_changed)
        french.settings.apply()
        french.settings.apply()
        self.assertEqual(len(changes), 1)
        en = self.launch()
        self.assertEqual(en.tabs.tabText(0), 'Dictionary')
        self.assertEqual(en.tabs.tabText(en.tabs.indexOf(en.settings)), 'Settings')
        self.assertEqual(en.nuances.index.headerItem().text(4), 'CEFR')
        self.assertTrue(en.nuances.english.isChecked())
        en.nuances.english.click()
        self.assertTrue(BookletDialog(en.nuances).english.isChecked())
        grammar = QCheckBox()
        english_checkbox(grammar, en.recent_settings, 'grammar')
        self.assertTrue(grammar.isChecked())
        grammar.click()
        fr = self.launch('--language', 'fr')
        self.assertFalse(fr.nuances.english.isChecked())
        fr.nuances.english.click()
        restored = self.launch()
        self.assertEqual(restored.tabs.tabText(0), 'Dictionary')
        self.assertFalse(restored.nuances.english.isChecked())
        self.assertTrue(self.launch('--language', 'fr').nuances.english.isChecked())

    def test_english_labels_keep_data_keys(self):
        en = self.launch('--language', 'en')
        en.nuances.level_filter.setCurrentText('Variable levels')
        self.assertEqual(en.nuances.level_filter.currentData(), VARIABLE)
        editor = Editor(en, dict(kind='Grammaire', front='Une question', back='Ma réponse'))
        self.addCleanup(editor.close)
        self.assertEqual(editor.kind.currentText(), 'Grammar')
        editor.commit()
        saved = en.study.db.execute('SELECT kind,front,back FROM cards').fetchone()
        self.assertEqual(tuple(saved), ('Grammaire', 'Une question', 'Ma réponse'))
        en.library.kind.setCurrentText('Grammar')
        self.assertEqual(en.library.cards.count(), 1)
