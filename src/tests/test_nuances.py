import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QUrl
from gui import QApplication, Dictionary
from nuances import populate, pending, save_contrasts
from nuance_view import Catalogue
from storage import initialize_schema

ROWS = [(1, 'arrêt', 'arrêté'), (1, 'arrêt', 'jugement'), (1, 'arrêté', 'arrêté'),
        (4, 'jugement', 'jugement'), (1, 'absent (être)', 'manquer')]


class NuanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'nuances.db'
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        populate(self.db, ROWS)
        with self.db:
            self.db.execute("INSERT INTO appels(id,modele) VALUES(1,'Astra')")
            self.db.execute("INSERT INTO explications VALUES(1,'Explication du groupe.',1)")

    def test_many_groups_and_resume(self):
        populate(self.db, ROWS)
        self.assertEqual(pending(self.db), {2:['jugement', 'arrêt'], 3:['manquer', 'absent (être)']})
        cat = Catalogue(self.path)
        cat.reload()
        self.assertEqual(len(cat.by_word['arrêt']), 2)
        self.assertEqual(cat.groups[2].pages, {1,4})
        self.assertIn('Explication du groupe.', cat.panel('ARRÊT'))
        self.assertIn('manquer', cat.panel('absent'))
        self.assertFalse(cat.panel('arrêter'))
        populate(self.db, ROWS + [(5, 'décret', 'arrêté')])
        self.assertIn(1, pending(self.db))

    def test_contrasts_are_complete_and_group_specific(self):
        terms = ['arrêté', 'arrêt']
        lines = [dict(mot='arrêté', nuance='Acte administratif', exemple='Le maire signe un arrêté.'),
                 dict(mot='arrêt', nuance='Décision de justice', exemple='La cour rend un arrêt.')]
        with self.db:
            self.assertEqual(save_contrasts(self.db, 1, terms, lines[:1], 1), 0)
            self.assertEqual(save_contrasts(self.db, 1, terms, lines[::-1], 1), 0)
            self.assertEqual(save_contrasts(self.db, 1, terms, lines, 1), 1)
        self.assertNotIn(1, pending(self.db, contrasts=True))
        self.assertIn(2, pending(self.db, contrasts=True))
        cat = Catalogue(self.path)
        cat.reload()
        html = cat.groups[1].html()
        self.assertIn('La cour rend un arrêt.', html)
        self.assertNotIn('La cour rend un arrêt.', cat.groups[2].html())
        self.assertLess(html.index('<table'), html.index('Explication du groupe.'))
        self.assertIn('href="word:arr%C3%AAt"', html)
        populate(self.db, ROWS + [(5, 'décret', 'arrêté')])
        self.assertIn(1, pending(self.db, contrasts=True))

    def test_optional_picture_above_table(self):
        from PyQt5.QtGui import QImage
        from nuance_view import ComparisonView, Group
        view = ComparisonView()
        self.addCleanup(view.close)
        group = Group(1, 'arrêt', 'Bilan', 'Astra', contrasts={'arrêt': ('Décision', 'Un arrêt.')})
        with patch('nuance_view.PICTURES', self.path.parent):
            view.show_group(group)
            self.assertNotIn('<img', view.toHtml())
            image = QImage(900, 200, QImage.Format_RGB32)
            image.fill(0xff00aabb)
            self.assertTrue(image.save(str(group.picture)))
            view.show_group(group)
            html = view.toHtml()
            self.assertLess(html.index('<img'), html.index('<table'))
            view.show_group(Group(2, 'autre', 'Autre explication', 'Astra'))
            self.assertNotIn('<img', view.toHtml())

    def test_browser_and_tab(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        w = Dictionary(db)
        self.addCleanup(w.close)
        window = w.nuances
        window.catalogue = Catalogue(self.path)
        w.refresh()
        w.search.setText('arrêt')
        w.enter()
        self.assertTrue(w.sense_pane.nav.isTabVisible(8))
        self.assertIn('jugement', w.detail.toPlainText())
        self.assertIn('Explication du groupe.', w.detail.toPlainText())
        w.detail.anchorClicked.emit(QUrl('nuance:1'))
        self.assertEqual(window.group.id, 1)
        window.search.setText('arrete')
        self.assertEqual(window.index.topLevelItemCount(), 1)
        with patch.object(w, 'edit_card') as edit:
            window.card.click()
            self.assertEqual(edit.call_args.args[1][0][:2], ('nuance','1'))
        window.text.anchorClicked.emit(QUrl('word:jugement'))
        self.assertEqual(w.title.text(), 'jugement')
        from PyQt5.QtCore import Qt
        window.search.clear()
        window.all_words.setChecked(True)
        index = window.index
        self.assertFalse(index.isColumnHidden(0))
        self.assertEqual(index.topLevelItemCount(), 6)
        window.search.setText('arret')
        self.assertEqual(index.topLevelItemCount(), 3)
        rows = [index.topLevelItem(i) for i in range(3)]
        for row in rows:
            index.setCurrentItem(row)
            self.assertEqual(window.group.title, row.text(1))
        self.assertEqual({r.text(1) for r in rows if r.text(0) == 'arrêt'}, {'arrêté', 'jugement'})
        window.all_words.setChecked(False)
        self.assertTrue(index.isColumnHidden(0))
        self.assertEqual(index.topLevelItemCount(), 2)
        window.search.clear()
        window.catalogue.groups[1].words.extend(f'terme {n}' for n in range(9))
        window.filter()
        index.sortItems(2, Qt.DescendingOrder)
        self.assertEqual(index.topLevelItem(0).text(2), '11')
        window.search.setText('arrêt')
        index.sortItems(1, Qt.DescendingOrder)
        self.assertEqual(index.topLevelItem(0).text(1), 'jugement')
        window.search.setText('introuvable')
        self.assertFalse(window.card.isEnabled())
        w.jump(QUrl('nuance/2'))
        self.assertEqual(window.group.id, 2)

    def test_personal_group_and_edited_source(self):
        from nuances import save_group
        from nuance_editor import GroupEditor
        editor = GroupEditor(None, self.path)
        self.addCleanup(editor.close)
        editor.table.item(0, 0).setText('porter')
        editor.table.item(1, 0).setText('apporter')
        editor.table.item(1, 1).setText('Vers le destinataire')
        editor.move(1)
        editor.summary.setPlainText('Direction du mouvement')
        editor.accept()
        self.assertTrue(editor.result())
        cat = Catalogue(self.path)
        cat.reload()
        group = cat.groups[editor.gid]
        self.assertFalse(group.pages)
        self.assertEqual(group.title, 'apporter')
        self.assertEqual(group.contrasts['apporter'][0], 'Vers le destinataire')
        rows = [('décision','Choix','Une décision.'), ('verdict','Jugement','Le verdict tombe.')]
        save_group(self.db, 2, rows, 'Résumé')
        populate(self.db, ROWS)
        cat.reload()
        self.assertEqual(cat.groups[2].pages, {1,4})
        self.assertEqual(cat.groups[2].terms(), ['décision','verdict'])
        self.assertEqual(cat.by_word['verdict'][0].id, 2)
        self.assertEqual(len(cat.groups), 4)
        self.assertNotIn(2, pending(self.db, True))
        self.assertNotIn(editor.gid, pending(self.db))
        for invalid in (rows, [('un','',''), ('UN','','')], [('seul','','')]):
            with self.assertRaises(ValueError):
                save_group(self.db, None, invalid, '')

    def test_restore_group_and_follow_explicit_link(self):
        from PyQt5.QtCore import QSettings
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        path = str(self.path.with_suffix('.ini'))

        def reopen(gid=None):
            prefs = QSettings(path, QSettings.IniFormat)
            app = Dictionary(db, settings=prefs)
            self.addCleanup(app.close)
            app.nuances.catalogue = Catalogue(self.path)
            app.show_nuances(gid)
            return app

        first = reopen()
        first.nuances.search.setText('jugement')
        self.assertEqual(first.nuances.group.id, 2)
        first.nuances.search.setText('introuvable')
        first.close()
        second = reopen()
        self.assertEqual(second.nuances.group.id, 2)
        second.close()
        linked = reopen(1)
        self.assertEqual(linked.nuances.group.id, 1)
        linked.close()
        self.assertEqual(reopen().nuances.group.id, 1)
