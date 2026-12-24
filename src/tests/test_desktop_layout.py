"""Navigation and small-window checks using only an in-memory library."""
import os
import sqlite3
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMenu

from gui import Dictionary
from interface_language import configure
from storage import initialize_schema


class DesktopLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.addCleanup(configure, None)
        initialize_schema(self.db)
        with patch('practice.voices', return_value={'demo': 'Français'}):
            self.window = Dictionary(self.db, language='fr')
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def test_toolbar_and_navigation_share_actions_and_work_at_minimum_width(self):
        w = self.window
        library = next(menu for menu in w.menuBar().findChildren(QMenu) if menu.title() == 'Bibliothèque')
        for action in library.actions():
            if not action.isSeparator():
                self.assertIn(action, w.tools.actions())
                self.assertFalse(action.icon().isNull())
                self.assertTrue(action.toolTip())
        for control in (w.back, w.refresh_button, w.recent_button, w.listen, w.stop, w.suggestion):
            self.assertTrue(control.accessibleName())
            self.assertTrue(control.toolTip())
        self.assertEqual(w.tools.toolButtonStyle(), Qt.ToolButtonTextBesideIcon)
        w.resize(800, 560)
        self.app.processEvents()
        self.assertEqual(w.tools.toolButtonStyle(), Qt.ToolButtonIconOnly)
        self.assertTrue(w.backup_tool.isVisible())
        navigate = next(menu for menu in w.menuBar().findChildren(QMenu) if menu.title() == 'Navigation')
        for i in range(w.tabs.count()):
            action = navigate.actions()[i]
            self.assertEqual(action.shortcut(), QKeySequence(f'Ctrl+{i+1}'))
            action.trigger()
            self.app.processEvents()
            self.assertEqual(w.tabs.currentIndex(), i)
            self.assertEqual(w.word_menu.isEnabled(), i == 0)
        footer = w.settings.save_button
        self.assertTrue(footer.isVisible())
        self.assertTrue(w.rect().contains(footer.mapTo(w, footer.rect().bottomRight())))
        self.assertLess(footer.mapTo(w, footer.rect().bottomRight()).y(), w.statusBar().y())

    def test_compact_section_menu_preserves_selection_and_lazy_loading(self):
        w = self.window
        pane = w.sense_pane
        w.resize(800, 560)
        self.app.processEvents()
        visits = []
        sections = ['Relations', '', lambda: visits.append('expression') or 'Example'] + ['Text'] * 6
        pane.show_sections(sections, reset=True)
        self.app.processEvents()
        menu = pane.section_menu
        self.assertTrue(menu.isVisible())
        self.assertEqual(menu.findData(1), -1)
        self.assertEqual(visits, [])
        menu.activated.emit(menu.findData(2))
        self.assertEqual(pane.nav.currentIndex(), 2)
        self.assertEqual(pane.browser.toPlainText(), 'Example')
        w.resize(1450, 800)
        self.app.processEvents()
        self.assertTrue(pane.nav.isVisible())
        self.assertFalse(menu.isVisible())
        self.assertEqual(pane.nav.currentIndex(), 2)
        self.assertEqual(visits, ['expression'])
        pane.show_sections([''] * 9)
        self.assertFalse(pane.has_navigation())

    def test_long_word_moves_controls_below_title(self):
        w = self.window
        w.resize(800, 560)
        w.title.setText('anticonstitutionnellement')
        w.ipa.setText('/ɑ̃.ti.kɔ̃s.ti.ty.sjɔ.nɛl.mɑ̃/')
        QTest.qWait(25)  # Qt posts a second layout request after changing rows.
        self.assertGreater(w.ipa.y(), w.title.y())
        self.assertGreaterEqual(w.title.width(), w.title.fontMetrics().horizontalAdvance(w.title.text()))
        w.title.setText('mot')
        w.ipa.setText('/mo/')
        QTest.qWait(25)
        self.assertLess(abs(w.ipa.y() - w.title.y()), 10)

    def test_counts_distinguish_matches_from_display_limit(self):
        w = self.window
        self.db.executemany('INSERT INTO frequencies VALUES(?,?,1,1,1)',
                            [(i, f'mot{i}') for i in range(55)] + [(55, 'autre')])
        w.refresh()
        w.search.setText('mot')
        w.filter()
        self.assertEqual(w.list.count(), 50)
        self.assertIn('55 / 56', w.result_count.text())
        self.assertIn('50 affichés', w.result_count.text())
        w.search.setText('absent')
        w.filter()
        self.assertIn('0 / 56', w.result_count.text())

    def test_question_details_survive_layout_changes(self):
        w = self.window
        view = w.questions
        w.study.db.executemany('INSERT INTO questions(sentence,question,response,model) VALUES(?,?,?,?)',
                               [('Phrase', 'Pourquoi ?', '{"answer":"Exemple"}', 'Local'),
                                ('Autre', 'Comment ?', '{"answer":"Une réponse"}', 'Local')])
        view.search.setText('réponse')
        self.assertIn('1 / 2', view.count.text())
        self.assertIn('Une réponse', view.text.toPlainText())
        self.assertTrue(view.table.isColumnHidden(3))
        view.full_table.click()
        self.assertFalse(view.table.isColumnHidden(3))
        self.assertEqual(view.split.orientation(), Qt.Vertical)
        self.assertEqual(view.row['question'], 'Comment ?')
        view.full_table.click()
        self.assertEqual(view.split.orientation(), Qt.Horizontal)
        self.assertEqual(view.row['question'], 'Comment ?')
