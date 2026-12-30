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

    def test_optional_picture_below_table(self):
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
            self.assertLess(html.index('<table'), html.index('<img'))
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
        from gui import startup_options
        w.open_startup(startup_options(['--nuance', 'jugement']))
        self.assertEqual(window.group.id, 2)
        w.open_startup(startup_options(['--nuance', '1']))
        self.assertEqual(window.group.id, 1)
        window.close()
        w.search.setText('arrêt')
        w.enter()
        self.assertTrue(w.sense_pane.nav.isTabVisible(8))
        self.assertIn('jugement', w.detail.toPlainText())
        self.assertIn('Explication du groupe.', w.detail.toPlainText())
        w.detail.anchorClicked.emit(QUrl('nuance:1'))
        self.assertEqual(window.group.id, 1)
        window.group.english = 'English summary.'
        window.english.setChecked(False)
        window.english.setChecked(True)
        for pane in (window.text, w.detail):
            self.assertIn('English summary.', pane.toPlainText())
        window.english.click()
        for pane in (window.text, w.detail):
            self.assertNotIn('English summary.', pane.toPlainText())
            self.assertIn('Explication du groupe.', pane.toPlainText())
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
        self.assertEqual({r.text(2) for r in rows if r.text(0) == 'arrêt'}, {'arrêté', 'jugement'})
        window.all_words.setChecked(False)
        self.assertTrue(index.isColumnHidden(0))
        self.assertEqual(index.topLevelItemCount(), 2)
        window.search.clear()
        window.catalogue.groups[1].words.extend(f'terme {n}' for n in range(9))
        window.filter()
        index.sortItems(2, Qt.DescendingOrder)
        self.assertEqual(index.topLevelItem(0).text(2), 'arrêt, ' + ', '.join(f'terme {n}' for n in range(9)))
        for col in (2, 4):
            self.assertEqual(index.topLevelItem(0).font(col).pixelSize(), 13)
        window.search.setText('arrêt')
        index.sortItems(1, Qt.DescendingOrder)
        self.assertEqual(index.topLevelItem(0).text(1), 'jugement')
        window.search.setText('introuvable')
        self.assertFalse(window.card.isEnabled())
        w.jump(QUrl('nuance/2'))
        self.assertEqual(window.group.id, 2)

    def test_comparison_fits_long_word_on_resize_without_picture(self):
        from nuance_view import Group, ComparisonView
        view = ComparisonView()
        self.addCleanup(view.close)
        view.setStyleSheet('font-size:15px')
        view.document().setDocumentMargin(20)
        view.resize(900, 440)
        view.show()
        term = 'applaudissements'
        group = Group(0, term, '', '', contrasts={term: ('Bravo', 'Exemple')}, cecr={term: ('B1',)})
        view.show_group(group)
        view.resize(560, 440)
        self.app.processEvents()
        doc = view.document()
        doc.size()
        table = doc.rootFrame().childFrames()[0]
        block = table.cellAt(1, 0).firstCursorPosition().block()
        self.assertGreaterEqual(block.layout().lineAt(0).textLength(), len(term))
        self.assertEqual(block.layout().lineCount(), 2)
        self.assertEqual(view.horizontalScrollBar().maximum(), 0)

    def test_chapter_edit_and_pdf_filters(self):
        from booklet_dialog import BookletDialog
        from nuance_editor import GroupEditor
        from study_collections import create
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(1)
        window.include.click()
        editor = GroupEditor(None, self.path, window.catalogue.groups[2])
        self.addCleanup(editor.close)
        editor.chapter.setCurrentIndex(9)
        editor.accept()
        self.assertTrue(editor.result())
        create(self.path, 'Droit', 2)
        window.catalogue.stamp = None
        window.refresh(2)
        self.assertEqual(window.group.chapter, 9)
        self.assertFalse(self.db.execute("SELECT * FROM nuances_personnelles WHERE groupe_id=2").fetchall())
        window.chapter_filter.setCurrentIndex(window.chapter_filter.findData(9))
        self.assertEqual(window.index.topLevelItemCount(), 1)
        window.all_words.setChecked(True)
        window.tag_filter.setCurrentText('Droit')
        window.level_filter.setCurrentText('Sans niveau')
        window.search.setText('arrêt')
        dialog = BookletDialog(window)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.print_ids, {2})
        self.assertEqual(dialog.ids, {1})
        self.assertEqual(dialog.collection.currentText(), 'Droit')
        self.assertEqual(dialog.level.currentData(), 'Sans niveau')
        self.assertEqual(dialog.chapter.currentData(), 9)
        self.assertTrue(dialog.all_words.isChecked())
        self.assertTrue(dialog.order.currentData())
        self.assertFalse(dialog.cut_stack.isEnabled())
        dialog.mode.setCurrentIndex(1)
        self.assertTrue(dialog.cut_stack.isEnabled())
        self.assertFalse(dialog.cut_stack.isChecked())
        dialog.cut_stack.click()
        self.assertIn('Imprimez', dialog.hint.text())
        dialog.mode.setCurrentIndex(0)
        self.assertFalse(dialog.cut_stack.isChecked())
        self.assertEqual(dialog.search.text(), 'arrêt')
        dialog.level.setCurrentText('A1')
        self.assertFalse(dialog.print_ids)
        self.assertEqual(window.index.topLevelItemCount(), 1)

    def test_personal_group_and_edited_source(self):
        from nuances import save_group
        from nuance_editor import GroupEditor
        editor = GroupEditor(None, self.path)
        self.addCleanup(editor.close)
        editor.table.item(0, 0).setText('porter')
        editor.table.item(1, 0).setText('apporter')
        editor.table.item(1, 1).setText('Vers le destinataire')
        editor.move(1)
        editor.chapter.setCurrentIndex(6)
        editor.summary.setPlainText('Direction du mouvement')
        editor.accept()
        self.assertTrue(editor.result())
        cat = Catalogue(self.path)
        cat.reload()
        group = cat.groups[editor.gid]
        self.assertEqual(group.chapter, 6)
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

    def test_edit_fills_only_blanks_and_keeps_provenance(self):
        import json
        from nuance_editor import GroupEditor, DraftWorker
        from nuances import MODEL
        with self.db:
            self.db.execute("INSERT INTO contrastes VALUES(1,'arrêté','Texte','Exemple.',1)")
            self.db.execute("INSERT INTO contrastes VALUES(1,'arrêt','Décision','',1)")
            self.db.execute("INSERT INTO explications_en VALUES(1,'English notes',1)")
        cat = Catalogue(self.path)
        cat.reload()
        dialog = GroupEditor(None, self.path, cat.groups[1])
        self.addCleanup(dialog.close)
        dialog.append('verdict')
        dialog.append()
        with patch.object(DraftWorker, 'start') as start, patch('nuances.api_key', return_value='offline'), \
                patch('openai.OpenAI') as client:
            create = client.return_value.__enter__.return_value.responses.create
            reply = create.return_value
            reply.status = 'completed'
            reply.model = MODEL
            reply.usage = None
            reply.output_text = json.dumps(dict(lignes=[
                dict(mot=word, nuance='Sens ' + word, exemple='Exemple ' + word)
                for word in ('arrêt', 'verdict')]))
            reply.model_dump_json.return_value = reply.output_text
            dialog.fill.click()
            dialog.job.run()
            dialog.complete()
            request = json.loads(create.call_args.kwargs['input'])
            self.assertEqual(request['à compléter'], ['arrêt', 'verdict'])
            self.assertEqual(request['contexte'][0], ['arrêté','Texte','Exemple.'])
            self.assertEqual(dialog.rows()[1], ['arrêt','Décision','Exemple arrêt'])
            self.assertEqual(dialog.rows()[2], ['verdict','Sens verdict','Exemple verdict'])
            self.assertEqual(dialog.summary.toPlainText(), 'Explication du groupe.')
            self.assertEqual(dialog.english.toPlainText(), 'English notes')
            self.assertEqual(dialog.rows()[3], ['', '', ''])
            self.assertEqual(self.db.execute('SELECT count(*) FROM contrastes').fetchone()[0], 2)
            dialog.fill.click()
            start.assert_called_once()
        dialog.accept()
        self.assertTrue(dialog.result())
        self.assertEqual(dict(self.db.execute('SELECT mot,appel_id FROM contrastes WHERE groupe_id=1')),
                         {'arrêté':1, 'arrêt':2, 'verdict':2})
        for table in ('explications','explications_en'):
            self.assertEqual(self.db.execute(f'SELECT appel_id FROM {table} WHERE groupe_id=1').fetchone(), (1,))

    def test_invalid_fill_preserves_draft_and_cancel(self):
        from nuance_editor import GroupEditor, DraftWorker
        cat = Catalogue(self.path)
        cat.reload()
        dialog = GroupEditor(None, self.path, cat.groups[1])
        self.addCleanup(dialog.close)
        dialog.append('ARRÊT')
        with patch.object(DraftWorker, 'start') as start, patch('nuance_editor.draft_group', side_effect=ValueError):
            dialog.fill.click()
            start.assert_not_called()
            dialog.remove()
            before = dialog.rows()
            dialog.fill.click()
            dialog.job.run()
            dialog.complete()
            self.assertEqual(dialog.rows(), before)
            self.assertTrue(dialog.fill.isEnabled())
            self.assertTrue(dialog.error.text())
        dialog.reject()
        self.assertEqual(self.db.execute('SELECT count(*) FROM appels').fetchone(), (1,))

    def test_remove_hide_and_restore(self):
        from nuances import save_group, remove_group
        from PyQt5.QtWidgets import QMessageBox
        from study_collections import Organization
        from booklet_dialog import selection
        gid = save_group(self.db, None, [('porter','',''),('apporter','','')], 'Résumé',
                         english='Notes', collections=['Cours'], chapter=6)
        self.db.executescript(f"""
            CREATE TABLE cards(id INTEGER PRIMARY KEY);
            CREATE TABLE links(card,entity,ref,label);
            INSERT INTO cards VALUES (42);
            INSERT INTO links VALUES (42,'nuance','{gid}','porter');
            CREATE TABLE lm_sense_nuance(group_id INTEGER REFERENCES groupes);
            INSERT INTO lm_sense_nuance VALUES ({gid});
        """)
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        w = app.nuances
        w.catalogue = Catalogue(self.path)
        w.refresh(gid)
        w.include.click()
        self.assertTrue(w.group.created_here)
        target = w.index.currentItem()
        w.index.setCurrentItem(w.index.topLevelItem(0))
        with patch.object(w.manage_menu, 'popup') as popup:
            w.index.customContextMenuRequested.emit(w.index.visualItemRect(target).center())
            popup.assert_called_once()
        self.assertEqual(w.group.id, gid)
        with patch.object(QMessageBox, 'exec_', side_effect=[QMessageBox.No,QMessageBox.Yes]):
            w.manage.click()
            self.assertIn(gid, w.catalogue.groups)
            w.remove_action.trigger()
        self.assertNotIn(gid, w.catalogue.groups)
        self.assertNotIn(gid, selection(self.path))
        self.assertFalse(Organization.load(self.path).labels(gid))
        self.assertEqual(self.db.execute('SELECT * FROM cards').fetchall(), [(42,)])
        for table in ('links','lm_sense_nuance'):
            self.assertFalse(self.db.execute(f'SELECT * FROM {table}').fetchall())
        self.assertFalse(self.db.execute('PRAGMA foreign_key_check').fetchall())
        new = save_group(self.db, None, [('rire','',''),('sourire','','')], '')
        self.assertGreater(new, gid)
        save_group(self.db, 1, [('arrêté','',''), ('arrêt','','')], 'Mes notes')
        with self.assertRaises(ValueError):
            remove_group(self.db, 1, 'arrêté', delete=True)
        w.catalogue.stamp = None
        w.refresh(1)
        app.follow('arrêté')
        self.assertFalse(w.group.created_here)
        with patch.object(QMessageBox, 'exec_', return_value=QMessageBox.Yes):
            w.manage.click()
        self.assertNotIn(1, w.catalogue.groups)
        self.assertFalse(w.catalogue.matching('arrêté'))
        self.assertFalse(app.nuance_matches)
        self.assertEqual(w.catalogue.hidden, {1:'arrêté'})
        w.restore_menu.actions()[0].trigger()
        self.assertEqual(w.group.id, 1)
        self.assertEqual(w.group.explanation, 'Mes notes')
        self.assertEqual(w.group.pages, {1})
        self.assertTrue(app.nuance_matches)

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

    def test_new_group_collections_and_return_to_browser(self):
        from nuance_editor import CollectionPicker
        from study_collections import Organization, create
        from PyQt5.QtCore import Qt, QTimer
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        browser = app.nuances
        browser.catalogue = Catalogue(self.path)
        create(self.path, 'Voyage', 1)
        app.show()
        app.show_nuances(1)
        app.title.setText('marcher')
        self.app.processEvents()

        def choose(picker):
            picker.list.item(0).setCheckState(Qt.Checked)
            picker.name.setText('Conversation')
            picker.add_name()
            picker.name.setText('conversation')
            picker.add_name()
            return True

        def fill():
            editor = QApplication.activeModalWidget()
            editor.collections_button.click()
            editor.table.item(0, 0).setText('marcher')
            editor.table.item(1, 0).setText('courir')
            editor.accept()

        with patch.object(CollectionPicker, 'exec_', choose), patch.object(app, 'follow') as follow:
            QTimer.singleShot(0, fill)
            browser.edit_group(None)
            self.app.processEvents()
            follow.assert_not_called()
        self.assertEqual(browser.group.title, 'marcher')
        self.assertEqual(browser.organization.labels(browser.group.id), ['Conversation', 'Voyage'])
        self.assertEqual(Organization.load(self.path).labels(1), ['Voyage'])
        self.assertEqual(browser.tabs.currentIndex(), 0)
        self.assertIs(browser.focusWidget(), browser.index)

    def test_cancel_new_group_discards_collections(self):
        from nuance_editor import GroupEditor, CollectionPicker
        from study_collections import Organization
        editor = GroupEditor(None, self.path)
        self.addCleanup(editor.close)
        def choose(picker):
            picker.name.setText('Essentiel')
            return True
        with patch.object(CollectionPicker, 'exec_', choose):
            editor.collections_button.click()
        self.assertEqual(editor.collections, ['Essentiel'])
        editor.reject()
        self.assertFalse(Organization.load(self.path).names)

    def test_prefill_respects_selected_chapter(self):
        from nuance_editor import GroupEditor, DraftWorker
        editor = GroupEditor(None, self.path)
        self.addCleanup(editor.close)
        editor.chapter.setCurrentIndex(3)
        editor.job = DraftWorker(['voir', 'regarder'])
        editor.job.result = ([('voir', '', ''), ('regarder', '', '')], 'Résumé', '', 7, None)
        editor.complete()
        self.assertEqual(editor.chapter.currentIndex(), 3)

    def test_generate_draft_image_then_save(self):
        from nuance_editor import GroupEditor
        from PyQt5.QtGui import QImage
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        browser = app.nuances
        browser.catalogue = Catalogue(self.path)
        browser.refresh(1)
        editor = GroupEditor(browser, self.path)
        image = QImage(20, 10, QImage.Format_RGB32)
        image.fill(0xff226655)
        sample = self.path.with_name('sample.png')
        image.save(str(sample))
        with patch('nuance_editor.GenerationDialog') as generate, patch('nuance_view.PICTURES', self.path.parent):
            editor.illustrate.click()
            generate.assert_not_called()
            editor.terms.setPlainText('marcher, courir')
            dialog = generate.return_value
            dialog.exec_.return_value = True
            dialog.file = ('sample.png', sample.read_bytes())
            editor.illustrate.click()
            self.assertEqual([r[0] for r in editor.rows()], ['marcher', 'courir'])
            self.assertIsNotNone(editor.pending_image)
            editor.discard_image.click()
            self.assertIsNone(editor.pending_image)
            editor.table.item(0, 1).setText('À pied')
            editor.summary.setPlainText('La vitesse')
            editor.illustrate.click()
            self.assertIn('À pied', generate.call_args.args[1])
            self.assertIn('La vitesse', generate.call_args.args[1])
            dialog.exec_.return_value = False
            editor.illustrate.click()
            self.assertIsNotNone(editor.pending_image)
            self.assertFalse(self.path.with_name('4.png').exists())
            editor.accept()
            with patch('nuance_editor.GroupEditor', return_value=editor), patch.object(editor, 'exec_', return_value=1):
                browser.edit_group(None)
            self.assertEqual(browser.group.title, 'marcher')
            self.assertEqual(QImage(str(browser.group.picture)), image)

    def illustrated_group(self):
        from library_db import store_file
        from PyQt5.QtGui import QImage
        root = self.path.parent
        folder = root / 'exports/nuances'
        folder.mkdir(parents=True)
        for name, value in [('ROOT', root), ('PICTURES', folder)]:
            override = patch('nuance_view.' + name, value)
            override.start()
            self.addCleanup(override.stop)
        catalogue = Catalogue(self.path)
        catalogue.reload()
        group = catalogue.groups[1]
        image = QImage(90, 45, QImage.Format_RGB32)
        image.fill(0xff224466)
        self.assertTrue(image.save(str(group.picture)))
        with self.db:
            self.db.execute('CREATE TABLE library_files(name TEXT PRIMARY KEY,stamp,sha256,content)')
            store_file(self.db, group.picture, root)
        return group

    def test_remove_illustration_undo_cancel_and_restart(self):
        from library_db import restore_files
        from nuance_editor import GroupEditor
        group = self.illustrated_group()
        original = group.picture.read_bytes()
        editor = GroupEditor(None, self.path, group)
        self.assertFalse(editor.thumbnail.pixmap().isNull())
        editor.discard_image.click()
        self.assertTrue(editor.image_changed)
        self.assertFalse(editor.undo_image.isHidden())
        self.assertEqual(group.picture.read_bytes(), original)
        editor.undo_image.click()
        self.assertFalse(editor.image_changed)
        self.assertFalse(editor.thumbnail.pixmap().isNull())
        editor.discard_image.click()
        editor.reject()
        self.assertEqual(group.picture.read_bytes(), original)
        self.assertEqual(self.db.execute('SELECT content FROM library_files').fetchone(), (original,))
        editor = GroupEditor(None, self.path, group)
        editor.discard_image.click()
        editor.accept()
        self.assertTrue(editor.result(), editor.error.text())
        self.assertFalse(self.db.execute('SELECT * FROM library_files').fetchall())
        restore_files(self.path, self.path.parent)
        self.assertFalse(group.picture.exists())
        self.assertEqual([p.read_bytes() for p in (group.picture.parent/'originals').glob('*.png')], [original])
        self.assertEqual(self.db.execute('SELECT appel_id FROM explications WHERE groupe_id=1').fetchone(), (1,))
        editor = GroupEditor(None, self.path, group)
        self.assertTrue(editor.discard_image.isHidden())
        editor.table.setRowCount(0)
        with patch('nuance_editor.GenerationDialog') as generate:
            editor.illustrate.click()
            generate.assert_not_called()
        editor.reject()

    def test_regenerate_illustration_uses_edits_and_recovers_from_save_failure(self):
        from library_db import restore_files
        from nuance_editor import GroupEditor
        from PyQt5.QtGui import QImage
        group = self.illustrated_group()
        original = group.picture.read_bytes()
        editor = GroupEditor(None, self.path, group)
        editor.append('interruption', 'Pause', 'Une courte interruption.')
        image = QImage(90, 45, QImage.Format_RGB32)
        image.fill(0xffaa4433)
        sample = self.path.with_name('replacement.png')
        self.assertTrue(image.save(str(sample)))
        with patch('nuance_editor.GenerationDialog') as generate:
            dialog = generate.return_value
            dialog.file = ('sample.png', sample.read_bytes())
            dialog.exec_.return_value = True
            editor.illustrate.click()
            self.assertIn('interruption', generate.call_args.args[1])
            dialog.exec_.return_value = False
            editor.illustrate.click()
            self.assertEqual(editor.pending_image, image)
        self.assertEqual(group.picture.read_bytes(), original)
        with patch('nuance_view.store_file', side_effect=sqlite3.OperationalError('disk full')):
            editor.accept()
        self.assertFalse(editor.result())
        self.assertIn('disk full', editor.error.text())
        self.assertEqual(group.picture.read_bytes(), original)
        self.assertFalse(self.db.execute("SELECT 1 FROM mots WHERE mot='interruption'").fetchone())
        editor.accept()
        self.assertTrue(editor.result(), editor.error.text())
        self.assertEqual(QImage(str(group.picture)), image)
        self.assertTrue(self.db.execute("SELECT 1 FROM mots WHERE mot='interruption'").fetchone())
        self.assertEqual([p.read_bytes() for p in (group.picture.parent/'originals').glob('*.png')], [original])
        restore_files(self.path, self.path.parent/'restored')
        self.assertEqual(QImage(str(self.path.parent/'restored/exports/nuances/1.png')), image)

    def test_prefill_new_group(self):
        import json
        from PyQt5.QtCore import QEventLoop, QTimer
        from nuance_editor import GroupEditor
        from nuances import MODEL
        dialog = GroupEditor(None, self.path)
        self.addCleanup(dialog.close)
        terms = ['regarder', 'observer', 'jeter un coup d’œil']
        data = dict(chapitre=7, resume='Choisir selon la durée.', resume_en='Choose by duration.', lignes=[
            dict(mot=word, nuance='Sens ' + word, exemple='Exemple ' + word) for word in terms])
        with patch('nuances.api_key', return_value='offline'), patch('openai.OpenAI') as client:
            create = client.return_value.__enter__.return_value.responses.create
            response = create.return_value
            response.status = 'completed'
            response.output_text = json.dumps(data)
            response.model = MODEL
            response.model_dump_json.return_value = response.output_text
            response.usage = None
            dialog.terms.setPlainText(' regarder, observer ;\njeter un coup d’œil ')
            dialog.prefill.click()
            loop = QEventLoop()
            dialog.job.finished.connect(loop.quit)
            QTimer.singleShot(5000, loop.quit)
            loop.exec_()
            self.assertIsNone(dialog.job)
            self.assertTrue(dialog.isEnabled())
            self.assertEqual(json.loads(create.call_args.kwargs['input']), terms)
            self.assertFalse(create.call_args.kwargs['store'])
            self.assertEqual([row[0] for row in dialog.rows()], terms)
            self.assertIn('Perception et apparence', create.call_args.kwargs['instructions'])
            self.assertEqual(dialog.chapter.currentIndex(), 7)
            self.assertEqual(dialog.summary.toPlainText(), data['resume'])
            self.assertEqual(dialog.english.toPlainText(), data['resume_en'])
            self.assertEqual(self.db.execute('SELECT count(*) FROM groupes').fetchone()[0], 3)
            dialog.table.item(0, 1).setText('Correction personnelle')
            dialog.accept()
            self.assertTrue(dialog.result())
            cat = Catalogue(self.path)
            cat.reload()
            self.assertEqual(cat.groups[dialog.gid].contrasts['regarder'][0], 'Correction personnelle')
            self.assertIn('Choose by duration.', cat.groups[dialog.gid].html())
            self.assertIn('Choose by duration.', cat.panel('regarder'))
            original = self.db.execute('SELECT reponse FROM appels a JOIN explications e ON e.appel_id=a.id '
                                       'WHERE e.groupe_id=?', (dialog.gid,)).fetchone()[0]
            self.assertEqual(json.loads(original), data)

    def test_prefill_validation_and_failed_request(self):
        from nuance_editor import GroupEditor, DraftWorker
        dialog = GroupEditor(None, self.path)
        self.addCleanup(dialog.close)
        with patch.object(DraftWorker, 'start') as start:
            dialog.terms.setPlainText('Mémoire, mémoire')
            dialog.generate()
            start.assert_not_called()
            dialog.terms.clear()
            dialog.table.item(0, 0).setText('recevoir')
            dialog.table.item(1, 0).setText('obtenir')
            dialog.generate()
            self.assertEqual(dialog.job.terms, ['recevoir', 'obtenir'])
            with patch('nuance_editor.draft_group', side_effect=RuntimeError('private')):
                dialog.job.run()
            dialog.complete()
            self.assertNotIn('private', dialog.error.text())
            self.assertEqual(dialog.rows()[0][0], 'recevoir')
            self.assertTrue(dialog.prefill.isEnabled())

    def test_translate_legacy_group_preserves_original(self):
        from nuance_editor import GroupEditor, DraftWorker
        self.db.execute('DROP TABLE explications_en')
        cat = Catalogue(self.path)
        cat.reload()
        dialog = GroupEditor(None, self.path, cat.groups[1])
        self.addCleanup(dialog.close)
        record = ('Astra', 'Explication du groupe.', '{}', 'completed', 50)
        with patch.object(DraftWorker, 'start'), patch('nuance_editor.translate_summary',
                return_value=('Explanation <here>.', record)) as translate:
            dialog.translate.click()
            dialog.job.run()
            dialog.complete()
            translate.assert_called_once_with('Explication du groupe.')
        self.assertEqual(dialog.english.toPlainText(), 'Explanation <here>.')
        dialog.accept()
        self.assertTrue(dialog.result())
        cat.reload()
        html = cat.panel('arrêté')
        self.assertIn('Explanation &lt;here&gt;.</i>', html)
        self.assertLess(html.index('Explication du groupe.'), html.index('Explanation &lt;here&gt;'))
        self.assertEqual(self.db.execute('SELECT * FROM explications WHERE groupe_id=1').fetchone(),
                         (1, 'Explication du groupe.', 1))
        self.assertFalse(self.db.execute('SELECT * FROM nuances_personnelles').fetchall())

    def test_remember_exact_member_after_clear_and_restart(self):
        from PyQt5.QtCore import QSettings
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        path = str(self.path.with_suffix('.ini'))

        def reopen():
            app = Dictionary(db, settings=QSettings(path, QSettings.IniFormat))
            self.addCleanup(app.close)
            app.nuances.catalogue = Catalogue(self.path)
            app.show_nuances()
            self.app.processEvents()
            return app

        first = reopen()
        window = first.nuances
        window.english.setChecked(False)
        window.all_words.setChecked(True)
        from PyQt5.QtWidgets import QHeaderView
        self.assertEqual(window.index.header().sectionResizeMode(3), QHeaderView.Stretch)
        for col in (0, 1, 2, 4):
            self.assertEqual(window.index.header().sectionResizeMode(col), QHeaderView.Interactive)
            window.index.setColumnWidth(col, 125 + col)
        window.all_words.setChecked(False)
        window.all_words.setChecked(True)
        window.search.setText('arrêt')
        rows = [window.index.topLevelItem(i) for i in range(window.index.topLevelItemCount())]
        window.index.setCurrentItem(next(row for row in rows if row.text(0) == 'arrêt' and row.text(1) == 'jugement'))
        window.search.clear()
        self.assertEqual(window.group.id, 2)
        self.assertEqual(window.index.currentItem().text(0), 'arrêt')
        window.close()
        first.show_nuances()
        self.assertEqual(window.index.currentItem().text(0), 'arrêt')
        first.close()
        second = reopen()
        self.assertFalse(second.nuances.english.isChecked())
        self.assertEqual([second.nuances.index.columnWidth(col) for col in (0, 1, 2, 4)], [125, 126, 127, 129])
        self.assertTrue(second.nuances.all_words.isChecked())
        self.assertEqual(second.nuances.group.id, 2)
        self.assertEqual(second.nuances.index.currentItem().text(0), 'arrêt')
        second.show_nuances(1)
        self.assertEqual(second.nuances.group.id, 1)

    def test_suggestion_rows_follow_wrapped_text(self):
        from nuance_editor import MemberPicker
        from PyQt5.QtWidgets import QLabel, QScrollArea
        reason = 'Ce terme exprime une attention soutenue et une observation minutieuse. '
        picker = MemberPicker(None, [(str(i), reason * (i + 1)) for i in range(6)])
        self.addCleanup(picker.close)
        picker.show()
        scroll = picker.findChild(QScrollArea)
        labels = scroll.widget().findChildren(QLabel)
        self.assertEqual(len(labels), 6)
        heights = []
        for width in (450, 900, 450):
            picker.resize(width, 270)
            self.app.processEvents()
            self.app.processEvents()
            for label in labels:
                self.assertGreaterEqual(label.height(), label.heightForWidth(label.width()))
            heights.append(labels[-1].height())
        self.assertGreater(heights[0], heights[1])
        self.assertEqual(heights[0], heights[2])
        self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
        self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)

    def test_suggestions_single_seed_and_checkbox_pick(self):
        import json
        from nuance_editor import GroupEditor, DraftWorker, MemberPicker
        editor = GroupEditor(None, self.path)
        self.addCleanup(editor.close)
        editor.terms.setPlainText('regarder')
        data = [dict(mot=m, raison='Différence') for m in
                ('Regarder', 'observer', 'OBSERVER', 'jeter un coup d’œil')]
        def pick(dialog):
            self.assertEqual([x for x, _ in dialog.options], ['observer', 'jeter un coup d’œil'])
            dialog.options[1][1].setChecked(True)
            return True
        with patch.object(DraftWorker, 'start'), patch('nuances.api_key', return_value='offline'), \
                patch('openai.OpenAI') as client, patch.object(MemberPicker, 'exec_', pick):
            create = client.return_value.__enter__.return_value.responses.create
            response = create.return_value
            response.status = 'completed'
            response.output_text = json.dumps(dict(candidats=data))
            response.model = 'test'
            response.model_dump_json.return_value = response.output_text
            response.usage = None
            editor.suggest.click()
            editor.job.run()
            editor.complete()
            self.assertFalse(create.call_args.kwargs['store'])
            self.assertEqual(json.loads(create.call_args.kwargs['input']), ['regarder'])
            self.assertEqual(editor.rows(), [['regarder', '', ''], ['jeter un coup d’œil', '', '']])
            self.assertFalse(editor.terms.toPlainText())
            editor.prefill.click()
            self.assertEqual(editor.job.terms, ['regarder', 'jeter un coup d’œil'])
            editor.job.error = 'Erreur simulée'
            editor.complete()
            self.assertEqual(self.db.execute('SELECT count(*) FROM groupes').fetchone()[0], 3)
            editor.accept()
            self.assertEqual(self.db.execute('SELECT count(*) FROM appels').fetchone()[0], 2)

    def test_booklet_selection_across_filters_and_restarts(self):
        from booklet_dialog import BookletDialog, selection
        from PyQt5.QtCore import Qt
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(1)
        window.include.click()
        self.assertEqual(selection(self.path), {1})
        window.refresh(2)
        self.assertFalse(window.include.isChecked())
        dialog = BookletDialog(window)
        dialog.search.setText('jugement')
        dialog.mark(Qt.Checked)
        self.assertEqual(dialog.ids, {1, 2})
        dialog.search.clear()
        dialog.illustrated = {1}
        dialog.presence.setChecked(True)
        self.assertEqual(dialog.print_ids, {1})
        dialog.mark(Qt.Unchecked)
        self.assertEqual(dialog.ids, {2})
        self.assertFalse(dialog.export.isEnabled())
        dialog.mark(Qt.Checked)
        dialog.presence.setChecked(False)
        self.assertEqual(dialog.print_ids, {1, 2})
        dialog.save_marks()
        self.assertEqual(selection(self.path), {1, 2})
        self.assertTrue(window.include.isChecked())
        window.include.click()
        self.assertEqual(selection(self.path), {1})

    def test_current_group_handout_with_dictionary_material(self):
        from PyQt5.QtCore import QSettings
        from PyQt5.QtTest import QTest
        import pymupdf
        import dictionary_expressions as expressions
        from booklet_dialog import BookletDialog, selection
        from booklet_material import collect, group_material
        from interface_language import configure
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        self.addCleanup(configure, None)
        initialize_schema(db)
        db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('arrêt','test',0),('arrêté','test',0),
                ('arrêter','test',0);
            INSERT INTO lexemes VALUES (1,'arrêt','arrêt','nom','masculin'),
                (2,'arrêté','arrêté','nom','masculin'),(3,'arrêter','arrêter','verbe',NULL);
            INSERT INTO sens VALUES (1,1,1,'Pause','Il attend.','courant');
            INSERT INTO expressions VALUES (1,1,'import original','ancien sens','exemple original'),
                (2,2,'prendre un arrêté','réglementer','Le maire prend un arrêté.'),
                (3,3,'hors groupe','ailleurs','absent');
            INSERT INTO collocations VALUES (1,1,NULL,'arrêt complet'),(2,NULL,1,'arrêt complet'),
                (3,NULL,1,'arrêt de bus'),(4,2,NULL,'arrêté municipal'),(5,3,NULL,'hors groupe');
        """)
        original = next(expressions.entries(db, {}))
        expressions.save(db, 'marquer un arrêt', 'Faire une pause.', 'Il marque un arrêt.',
                         words=[1,2], previous=original, source='Note privée')
        expressions.save(db, 'sans arrêt', 'Continuellement.', 'Il pleut sans arrêt.', words=[1])
        settings = QSettings(str(self.path.with_suffix('.ini')), QSettings.IniFormat)
        app = Dictionary(db, settings=settings, language='en')
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(1)
        self.assertEqual(window.group.id, 1)
        self.assertTrue(window.set_marks({2}))
        dialog = BookletDialog(window)
        self.addCleanup(dialog.close)
        self.assertTrue(dialog.full_booklet.isChecked())
        self.assertFalse(dialog.expressions.isChecked() or dialog.collocations.isChecked())
        dialog.search.setText('jugement')
        dialog.scope.setCurrentText('Current group')
        self.assertEqual(dialog.print_ids, {1})
        self.assertFalse(dialog.search.isEnabled())
        dialog.scope.setCurrentIndex(0)
        self.assertEqual(dialog.ids, {2})
        self.assertEqual(dialog.search.text(), 'jugement')
        dialog.scope.setCurrentText('Current group')
        dialog.full_booklet.setChecked(False)
        dialog.english.setChecked(False)
        dialog.expressions.setChecked(True)
        groups, material = dialog.print_content()
        rows, lists = group_material(window.group, material)
        self.assertEqual(len(rows), 3)
        self.assertFalse(lists)
        self.assertFalse(collect(db, groups))
        dialog.expressions.setChecked(False)
        dialog.collocations.setChecked(True)
        rows, lists = group_material(window.group, dialog.print_content()[1])
        self.assertFalse(rows)
        self.assertIn(('arrêt', 'arrêt complet, arrêt de bus'), lists)
        self.assertIn(('arrêté', 'arrêté municipal'), lists)
        dialog.expressions.setChecked(True)
        result = self.path.with_suffix('.pdf')
        with patch('nuance_view.PICTURES', self.path.parent), patch('booklet_dialog.ROOT', self.path.parent), \
                patch('booklet_dialog.QFileDialog.getSaveFileName', return_value=(str(result), '')), \
                patch('booklet_dialog.show_export') as success, patch('booklet_dialog.QMessageBox.warning') as warning:
            QTest.qWait(220)
            self.assertEqual(dialog.hint.text(), 'Handout · 1 page')
            dialog.generate()
            self.assertTrue(dialog.job.wait(5000))
            self.app.processEvents()
            warning.assert_not_called()
            success.assert_called_once_with(dialog, result, 1)
        self.assertEqual(selection(self.path), {2})
        with pymupdf.open(result) as doc:
            self.assertEqual(len(doc), 1)
            self.assertFalse(doc[0].get_links())
            text = ' '.join(doc[0].get_text().split())
            self.assertEqual(text.count('marquer un arrêt'), 1)
            for included in ('Faire une pause.', 'Il marque un arrêt.', 'prendre un arrêté', 'sans arrêt',
                             'arrêt complet, arrêt de bus', 'arrêté municipal'):
                self.assertIn(included, text)
            for excluded in ('Note privée', 'import original', 'hors groupe', 'Sommaire'):
                self.assertNotIn(excluded, text)
        reopened = BookletDialog(window)
        self.addCleanup(reopened.close)
        self.assertTrue(reopened.expressions.isChecked() and reopened.collocations.isChecked())
        self.assertTrue(reopened.full_booklet.isChecked())

    def test_summary_reading_layout(self):
        from PyQt5.QtGui import QTextDocument
        from nuance_view import summary_html
        terms = ['regarder', 'jeter un coup d’œil']
        fr = 'Regarder implique de l’attention. Jeter un coup d’œil est bref : « Regarde ! Vite ! »'
        en = 'Regarder & jeter un coup d’œil <example>. A glance is brief.'
        html = summary_html(fr, terms) + summary_html(en, terms, english=True)
        self.assertIn('>Jeter un coup d’œil</b>', html)
        self.assertIn('&lt;example&gt;', html)
        doc = QTextDocument()
        doc.setHtml(html)
        self.assertNotIn('<table', html)
        self.assertEqual(doc.toPlainText().replace('\n', ' '), fr + ' ' + en)
        self.assertGreaterEqual(doc.findBlockByNumber(2).blockFormat().topMargin(), 20)
        self.assertIn('#386fa2', doc.toHtml())

    def test_summary_after_image_and_examples(self):
        from nuance_view import Group
        group = Group(3, 'ici', 'Résumé.', 'test', contrasts={'ici': ('lieu', 'Ici.')})
        html = group.html(picture='<img>')
        self.assertLess(html.index('Exemple en contexte'), html.index('<img>'))
        self.assertLess(html.index('<img>'), html.index('À retenir'))

    def test_image_budget_and_skip_on_resume(self):
        import base64
        import illustrate_nuances as batch
        from PyQt5.QtGui import QImage
        root = self.path.parent
        image = QImage(10, 10, QImage.Format_RGB32)
        image.fill(0xff00aabb)
        image.save(str(root / '1.png'))
        original = (root / '1.png').read_bytes()
        with (patch('nuance_view.PICTURES', root),
              patch.object(batch, 'PICTURES', root),
              patch.object(batch, 'LEDGER', root / 'ledger'),
              patch.object(batch, 'Catalogue', return_value=Catalogue(self.path)),
              patch.object(batch, 'api_key', return_value='offline'),
              patch.object(batch, 'OpenAI') as client,
              patch('sys.argv', ['illustrate_nuances', '--budget', '0.50'])):
            generate = client.return_value.__enter__.return_value.images.generate
            response = generate.return_value
            response.usage.input_tokens = 100
            response.usage.output_tokens = 900
            response.usage.model_dump.return_value = {}
            response.data[0].b64_json = base64.b64encode(original)
            batch.main()
            batch.main()
            generate.assert_called_once()
            self.assertEqual((root / '1.png').read_bytes(), original)
            self.assertEqual(len(list(root.glob('*.png'))), 2)

    def test_targeted_retry_only_generates_missing_blocked_groups(self):
        import base64
        import json
        import illustrate_nuances as batch
        from PyQt5.QtGui import QImage
        root = self.path.parent
        cat = Catalogue(self.path)
        cat.reload()
        done, retry, other = cat.groups
        ledger = root / 'ledger'
        ledger.write_text(''.join(json.dumps(dict(group=gid, status='blocked', delta_usd_micro=0))
                                  + '\n' for gid in [done, retry]))
        prompts = root / 'scenes.json'
        prompts.write_text(json.dumps({done: 'Already saved', retry: 'Updated scene', other: 'Never blocked'}))
        image = QImage(10, 10, QImage.Format_RGB32)
        image.fill(0xff00aabb)
        saved = root / f'{done}.png'
        image.save(str(saved))
        with (patch('nuance_view.PICTURES', root),
              patch.object(batch, 'PICTURES', root),
              patch.object(batch, 'LEDGER', ledger),
              patch.object(batch, 'Catalogue', return_value=cat),
              patch.object(batch, 'api_key', return_value='offline'),
              patch.object(batch, 'OpenAI') as client,
              patch('sys.argv', ['illustrate_nuances', '--budget', '1', '--retry-prompts', str(prompts)])):
            generate = client.return_value.__enter__.return_value.images.generate
            response = generate.return_value
            response.usage.input_tokens = 100
            response.usage.output_tokens = 900
            response.usage.model_dump.return_value = {}
            response.data[0].b64_json = base64.b64encode(saved.read_bytes())
            batch.main()
            batch.main()
            generate.assert_called_once()
            self.assertIn('Updated scene', generate.call_args.kwargs['prompt'])
            self.assertTrue(cat.groups[retry].picture.exists())
            self.assertFalse(cat.groups[other].picture.exists())

    def test_tags_and_export_scope(self):
        from booklet_dialog import BookletDialog, selection
        import study_collections as study
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(1)
        window.include.click()
        study.create(self.path, 'Conversation', 1)
        study.create(self.path, 'Voyage', 1)
        study.assign(self.path, 1, 2, True)
        window.refresh(2)
        org = study.Organization.load(self.path)
        self.assertEqual(org.members, {1: {1, 2}, 2: {1}})
        dialog = BookletDialog(window)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.print_ids, {1})
        dialog.scope.setCurrentIndex(1)
        dialog.collection.setCurrentText('Sans étiquette')
        self.assertEqual(dialog.print_ids, set(window.catalogue.groups) - {1, 2})
        dialog.collection.setCurrentText('Conversation')
        self.assertEqual(dialog.print_ids, {1, 2})
        self.assertEqual(dialog.cover_collections(), {1: ['Conversation'], 2: ['Conversation']})
        dialog.collection.setCurrentText('Voyage')
        self.assertEqual(dialog.print_ids, {1})
        self.assertEqual(dialog.cover_collections(), {1: ['Voyage']})
        dialog.illustrated = {2}
        dialog.presence.setChecked(True)
        self.assertFalse(dialog.export.isEnabled())
        dialog.collection.setCurrentText('Conversation')
        self.assertEqual(dialog.print_ids, {2})
        dialog.search.setText('introuvable')
        self.assertFalse(dialog.print_ids)
        dialog.scope.setCurrentIndex(0)
        dialog.presence.setChecked(False)
        self.assertEqual(dialog.print_ids, {1})
        self.assertEqual(selection(self.path), {1})
        study.rename(self.path, 1, 'Conversation courante')
        study.remove(self.path, 2)
        org = study.Organization.load(self.path)
        self.assertEqual(org.names, {1: 'Conversation courante'})
        self.assertEqual(org.members, {1: {1, 2}})

    def test_picture_queue_follows_live_checkmarks(self):
        from booklet_dialog import save_selection
        from illustrate_nuances import queue
        cat = Catalogue(self.path)
        cat.reload()
        ids = list(cat.groups)
        with patch('nuance_view.PICTURES', self.path.parent):
            save_selection(self.path, {ids[1]}, set())
            pending = queue(cat, set(), True)
            self.assertEqual(next(pending), (cat.groups[ids[1]], True))
            save_selection(self.path, {ids[2]}, set())
            self.assertEqual(next(pending), (cat.groups[ids[2]], True))
            self.assertEqual(list(pending), [(cat.groups[ids[0]], False)])
            cat.groups[ids[1]].picture.touch()
            self.assertEqual(list(queue(cat, {ids[2]}, True)), [(cat.groups[ids[0]], False)])

    def test_inline_tags_under_sorting(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        from study_collections import Organization
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(1)
        window.tag_filter.setCurrentText('Sans étiquette')
        self.assertEqual(window.index.topLevelItemCount(), len(window.catalogue.groups))
        window.all_words.setChecked(True)
        window.show()
        tree = window.index
        tree.sortItems(3, Qt.DescendingOrder)
        self.app.processEvents()

        from nuance_tags import TagPicker
        from PyQt5.QtWidgets import QMessageBox
        picker = TagPicker(window, window.catalogue.groups[2])
        self.addCleanup(picker.close)
        for tag in ('Voyage', 'Conversation', 'voyage'):
            picker.name.setText(tag)
            picker.add.click()
        self.assertEqual(picker.tags.count(), 2)
        picker.show()
        self.app.processEvents()
        rect = picker.tags.visualItemRect(picker.tags.item(0))
        point = rect.center()
        point.setX(rect.right() - 5)
        QTest.mouseClick(picker.tags.viewport(), Qt.LeftButton, pos=point)
        self.assertEqual(Organization.load(self.path).labels(2), ['Voyage'])
        point.setX(40)
        QTest.mouseClick(picker.tags.viewport(), Qt.LeftButton, pos=point)
        picker.tags.setCurrentRow(1)
        with patch('nuance_tags.QInputDialog.getText', return_value=('Tourisme', True)):
            picker.rename.click()
        self.assertEqual(Organization.load(self.path).labels(2), ['Conversation', 'Tourisme'])

        row = next(i for i in range(tree.topLevelItemCount())
                   if tree.topLevelItem(i).data(0, Qt.UserRole) == 2)
        rect = tree.visualRect(tree.model().index(row, 3))
        from PyQt5.QtCore import QTimer
        def change():
            dialog = QApplication.activeModalWidget()
            dialog.tags.setCurrentRow(0)
            with patch('nuance_tags.QMessageBox.question', return_value=QMessageBox.Yes):
                dialog.remove.click()
            dialog.accept()
        QTimer.singleShot(0, change)
        QTest.mouseClick(tree.viewport(), Qt.LeftButton, pos=rect.center())
        self.assertEqual(window.tag_filter.currentText(), 'Sans étiquette')
        self.assertNotIn(2, [tree.topLevelItem(i).data(0, Qt.UserRole) for i in range(tree.topLevelItemCount())])
        self.assertEqual(Organization.load(self.path).labels(2), ['Tourisme'])
        window.tag_filter.setCurrentText('Tourisme')
        self.assertEqual(tree.topLevelItemCount(), 2)
        for i in range(2):
            self.assertIn('Tourisme', tree.topLevelItem(i).text(3))

    def test_provisional_levels_yield_to_dictionary(self):
        from nuance_view import Group
        from nuance_levels import group_tags, word_levels
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        group = Group(1, 'coup d’œil', '', '', words=['ramier', 'inconnu'])
        word_levels(db, iter([group]))
        self.assertEqual(group.level_label('coup d’œil'), '≈B1')
        self.assertEqual(group.level_label('ramier'), '≈C2')
        self.assertEqual(group.level_label('inconnu'), '—')
        self.assertIn('C2', group_tags(group, True))
        db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('ramier','test',0);
            INSERT INTO lexemes VALUES (1,'ramier','ramier','nom',NULL);
            INSERT INTO sens VALUES (1,1,1,'test','','');
            INSERT INTO details_sens(sens_id,niveau_cecr) VALUES (1,'C1');
        """)
        word_levels(db, [group])
        self.assertEqual(group.level_label('ramier'), 'C1')
        self.assertNotIn('C2', group_tags(group, True))

    def test_cecr_levels_and_bulk_tags(self):
        from nuance_levels import LevelDialog, VARIABLE, DIFFERENT, group_tags
        from study_collections import Organization, create
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('arrêt','test',0), ('jugement','test',0);
            INSERT INTO lexemes VALUES (1,'arrêt','arrêt','nom',NULL),(2,'jugement','jugement','nom',NULL);
            INSERT INTO sens VALUES (1,1,1,'test','',''),(2,1,2,'test','',''),(3,2,1,'test','','');
            INSERT INTO details_sens(sens_id,niveau_cecr) VALUES (1,'B1'),(2,'C1'),(3,'B1');
        """)
        create(self.path, 'Voyage', 2)
        app = Dictionary(db)
        self.addCleanup(app.close)
        window = app.nuances
        window.catalogue = Catalogue(self.path)
        window.refresh(2)
        group = window.group
        self.assertEqual(group.cecr['arrêt'], ('B1', 'C1'))
        self.assertEqual(group_tags(group, False), {'B1'})
        self.assertEqual(group_tags(group, True), {'B1', 'C1', VARIABLE, DIFFERENT})
        window.tag_filter.setCurrentText('Voyage')
        window.level_filter.setCurrentText(VARIABLE)
        self.assertEqual(window.index.topLevelItemCount(), 1)
        self.assertEqual(window.count.text(), 'Lignes  1 / 3')
        window.all_words.setChecked(True)
        self.assertEqual(window.count.text(), 'Lignes  1 / 6   ·   Groupes  1 / 3')
        window.search.setText('zzzz')
        self.assertEqual(window.count.text(), 'Lignes  0 / 6   ·   Groupes  0 / 3')
        window.search.clear()
        self.assertEqual(window.index.currentItem().text(0), 'arrêt')
        self.assertEqual(window.index.currentItem().text(4), 'B1 · C1')
        dialog = LevelDialog(window)
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.pending, {VARIABLE: {2}})
        dialog.members.setChecked(False)
        self.assertFalse(dialog.apply.isEnabled())
        dialog.members.setChecked(True)
        dialog.boxes['B1'].setChecked(True)
        dialog.save()
        org = Organization.load(self.path)
        self.assertEqual(set(org.labels(2)), {'Voyage', 'B1', VARIABLE})
        self.assertFalse(org.labels(1))
        window.refresh()
        dialog = LevelDialog(window)
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.apply.isEnabled())
        dialog.single.setChecked(True)
        dialog.target.setEditText('À étudier')
        dialog.save()
        self.assertIn('À étudier', Organization.load(self.path).labels(2))

    def test_member_bullets_and_examples(self):
        from PyQt5.QtGui import QTextDocument
        from nuance_view import summary_html
        doc = QTextDocument()
        doc.setHtml(summary_html('Deux verbes. Joindre : joindre les mains. Unir : « Il unit ses forces. »',
                                 ['joindre', 'unir']))
        self.assertIsNone(doc.firstBlock().textList())
        self.assertEqual(doc.lastBlock().textList().count(), 2)
        for phrase in ('les mains', 'ses forces'):
            self.assertTrue(doc.find(phrase).charFormat().fontItalic())

    def test_reveal_export_in_finder(self):
        from booklet_dialog import show_export
        from PyQt5.QtCore import QTimer
        def reveal():
            box = QApplication.activeModalWidget()
            next(btn for btn in box.buttons() if 'Finder' in btn.text()).click()
        with patch('booklet_dialog.sys.platform', 'darwin'), patch('booklet_dialog.QProcess.startDetached') as launch:
            QTimer.singleShot(0, reveal)
            path = self.path.with_name('Mon livret.pdf')
            show_export(None, path, 4)
            launch.assert_called_once_with('/usr/bin/open', ['-R', str(path)])
