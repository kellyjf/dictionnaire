"""Personal expressions in a disposable dictionary, including imported revisions."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QTimer, Qt, QUrl
from PyQt5.QtWidgets import QApplication, QMessageBox

import dictionary_expressions as catalog
from cards import Suggestions
from expression_browser import ExpressionEditor, source_html
from gui import Dictionary
from interface_language import configure
from mission_expressions import expressions
from mission_planning import HandoutItem
from storage import initialize_schema
from transfer import dictionary_snapshot


class DictionaryExpressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(configure, None)
        self.path = Path(tmp.name) / 'lexical.db'
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        initialize_schema(self.db)
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('jeter','test',0), ('eau','test',0);
            INSERT INTO lexemes VALUES (11,'jeter','jeter','verbe',NULL),(12,'eau','eau','nom','féminin');
            INSERT INTO sens VALUES (1,11,1,'Lancer.','Il jette la balle.','courant'),
                (2,11,2,'Se précipiter.','Elle se jette dans ses bras.','courant'),
                (3,12,1,'Liquide.','Il boit de l’eau.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES (1,0),(2,1);
            INSERT INTO expressions VALUES
                (1,11,'jeter un œil','Regarder rapidement.','Jette un œil ici.'),
                (2,12,'à l’eau','Sans suite.','Le projet est tombé à l’eau.');
        """)

    def window(self, lang='en'):
        w = Dictionary(self.db, language=lang)
        self.addCleanup(w.close)
        w.resize(800, 560)
        w.show()
        self.app.processEvents()
        return w

    def test_teaching_pack_keeps_edits_and_omits_private_sources(self):
        try:
            from suite_data import read, validate
        except ModuleNotFoundError:
            self.skipTest('Optional suite-data package is absent')
        from lesson_pack import export_dictionary
        original = next(catalog.entries(self.db, {}))
        catalog.save(self.db, 'Je me jette à l’eau', words=[11,12], previous=original,
                     source='private journal URL')
        self.db.executescript("""
            CREATE TABLE groupes(id INTEGER, titre TEXT);
            CREATE TABLE explications(groupe_id INTEGER, texte TEXT);
            CREATE TABLE nuances_masquees(groupe_id INTEGER);
            INSERT INTO groupes VALUES(1,'visible'),(2,'hidden');
            INSERT INTO explications VALUES(1,'a'),(2,'b');
            INSERT INTO nuances_masquees VALUES(2);
        """)
        dest = self.path.with_name('pack.db')
        export_dictionary(self.db, dest)
        self.assertEqual(validate(dest, 'dictionary')['total'], 6)
        items = read(dest, 'dictionary')
        self.assertNotIn('private journal URL', repr(items))
        self.assertNotIn(original.phrase, repr(items))
        self.assertEqual([x.title for x in items if x.kind=='nuance'], ['visible'])
        self.assertIn(('Je me jette à l’eau', 'jeter, eau'), [(x.title,x.reference) for x in items])

    def test_persistence_rollback_and_lexical_export(self):
        self.assertFalse(catalog.personal(self.db))
        original = next(catalog.entries(self.db, {}))
        eid = catalog.save(self.db, 'Je me jette à l’eau', words=[11,12], source='Journal')
        with self.assertRaises(sqlite3.IntegrityError):
            catalog.save(self.db, " JE me jette   à l'eau ")
        saved = catalog.personal(self.db)[eid]
        with self.assertRaises(sqlite3.IntegrityError):
            catalog.save(self.db, 'Changed', words=[11,555], previous=saved)
        self.assertEqual(catalog.personal(self.db)[eid], saved)
        revision = catalog.save(self.db, 'Autre formulation', previous=original, words=[12], source='Cahier')
        with closing(sqlite3.connect(self.path)) as copy:
            edits = catalog.personal(copy)
            self.assertEqual(edits[eid].words, (11,12))
            self.assertEqual(edits[eid].source, 'Journal')
            self.assertEqual(edits[revision].source, 'Cahier')
            self.assertEqual(list(catalog.entries(copy, edits, 11)), [saved])
            self.assertEqual(len(list(catalog.entries(copy, edits, 12))), 3)
        path = self.path.with_name('export.db')
        dictionary_snapshot(self.path, path)
        with closing(sqlite3.connect(path)) as copy:
            self.assertEqual(catalog.personal(copy), {})
            self.assertEqual(next(catalog.entries(copy, {})), original)
        catalog.delete(self.db, edits[revision])
        catalog.delete(self.db, saved)
        self.assertEqual(next(catalog.entries(self.db, {})), original)
        self.assertEqual(self.db.execute('SELECT count(*) FROM mots_expressions_personnelles').fetchone()[0], 0)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_add_search_and_follow_both_links(self):
        w = self.window()
        w.follow('jeter')
        w.sense_pane.nav.setCurrentIndex(2)
        url = 'https://example.org/lesson?a=1&b=2'
        def fill():
            editor = self.app.activeModalWidget()
            editor.phrase.setText('se jeter à l’eau')
            editor.definition.setText('Take the plunge.')
            editor.example.setText('Je me jette à l’eau.')
            editor.source.setText(url)
            editor.query.setText('eau')
            editor.words.item(0).setCheckState(Qt.Checked)
            editor.save_button.click()
        QTimer.singleShot(0, fill)
        w.detail_link(QUrl('expressions:add'))
        entry = next(iter(w.personal_expressions.values()))
        self.assertEqual(entry.words, (11,12))
        self.assertEqual(w.sense_pane.nav.currentIndex(), 2)
        self.assertIn(url, w.detail.toPlainText())
        self.assertIn('jeter un œil', w.detail.toPlainText())
        self.assertEqual(w.detail.document().find('example.org').charFormat().anchorHref(), url)
        w.search.setText("Je me jette a l'eau")
        w.enter()
        self.assertFalse(w.offer.isVisible())
        self.assertEqual(w.title.text(), entry.phrase)
        self.assertIn('Take the plunge.', w.detail.toPlainText())
        w.detail_link(QUrl('lexeme:12'))
        self.assertEqual((w.current, w.sense_pane.nav.currentIndex()), (12,2))
        self.assertIn(entry.phrase, w.detail.toPlainText())
        w.previous()
        self.assertIn(entry.phrase, w.detail.toPlainText())
        w.expressions_action.trigger()
        b = w.expression_browser
        self.assertEqual(b.count.text(), '3 / 3')
        b.query.setText("jette a l'eau")
        self.assertEqual(b.current(), entry)
        b.query.setText('example.org')
        self.assertEqual(b.count.text(), '1 / 3')
        with patch('expression_browser.QDesktopServices.openUrl') as open_url:
            b.link(QUrl(url))
            open_url.assert_called_once_with(QUrl(url))
            b.link(QUrl('file:///tmp/test'))
            self.assertEqual(open_url.call_count, 1)
        with patch.object(w, 'speak') as speak:
            b.link(QUrl('example:Je%20me%20jette.'))
            speak.assert_called_once_with('Je me jette.')
        b.open_word.click()
        self.assertEqual((w.current, w.sense_pane.nav.currentIndex()), (11,2))
        duplicate = ExpressionEditor(w, w, phrase="Se jeter à l'eau")
        self.assertFalse(duplicate.save_button.isEnabled())
        duplicate.query.setText('se jeter')
        self.assertEqual(duplicate.words.item(0).data(Qt.UserRole), 11)
        duplicate.reject()

    def test_edit_original_in_both_views_and_restore(self):
        w = self.window('fr')
        w.show_expressions()
        b = w.expression_browser
        b.resize(750, 450)
        b.query.setText('oeil')
        self.assertTrue(b.edit.isEnabled())
        self.assertFalse(b.remove.isVisible())
        def revise():
            editor = self.app.activeModalWidget()
            editor.definition.setText('Regarder brièvement.')
            editor.source.setText('Mon cahier <A>, page 9')
            editor.save_button.click()
        QTimer.singleShot(0, revise)
        b.edit.click()
        self.assertEqual(len(b.index), 2)
        self.assertEqual(b.current().original_id, 1)
        self.assertIn('Mon cahier <A>, page 9', b.details.toPlainText())
        self.assertIn('Regarder brièvement.', w.detail.toPlainText())
        self.assertNotIn('Regarder rapidement.', w.detail.toPlainText())
        b.mine.setChecked(True)
        self.assertEqual(b.count.text(), '1 / 2')
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.Yes):
            b.remove.click()
        self.assertIn('Regarder rapidement.', b.details.toPlainText())
        self.assertNotIn('Mon cahier', w.detail.toPlainText())
        self.assertFalse(w.personal_expressions)
        QTimer.singleShot(0, revise)
        w.detail_link(QUrl('edit-original:1'))
        self.assertIn('Mon cahier <A>, page 9', w.detail.toPlainText())
        self.assertEqual(self.db.execute('SELECT definition FROM expressions WHERE id=1').fetchone()[0],
                         'Regarder rapidement.')

    def test_standalone_can_be_edited_and_deleted(self):
        w = self.window()
        w.show_expressions()
        b = w.expression_browser
        b.query.setText('On verra bien')
        self.assertFalse(b.edit.isEnabled())
        QTimer.singleShot(0, lambda: self.app.activeModalWidget().save_button.click())
        b.add.click()
        self.assertEqual(b.current().phrase, 'On verra bien')
        self.assertFalse(b.current().words)
        self.assertIn('On verra bien', w.detail.toPlainText())
        def edit():
            editor = self.app.activeModalWidget()
            editor.source.setText('Conversation du lundi')
            editor.save_button.click()
        QTimer.singleShot(0, edit)
        w.detail_link(QUrl('edit-expression:1'))
        self.assertIn('Conversation du lundi', w.detail.toPlainText())
        with patch.object(QMessageBox, 'question', side_effect=[QMessageBox.No, QMessageBox.Yes]):
            b.remove.click()
            self.assertEqual(len(w.personal_expressions), 1)
            b.remove.click()
        self.assertFalse(w.personal_expressions)
        self.assertNotIn('Conversation du lundi', w.detail.toPlainText())
        self.assertNotIn('href', source_html('file:///tmp/example'))
        self.assertNotIn('<a ', source_html('A paper <a href="https://example.org">'))

    def test_card_and_lesson_pickers_use_visible_text(self):
        old = next(catalog.entries(self.db, {}))
        catalog.save(self.db, 'jeter un coup d’œil', 'Regarder.', 'Jette un coup d’œil ici.',
                     (11,12), old, 'Notes du matin')
        catalog.save(self.db, 'Et voilà !', source='Notes du soir')
        w = self.window()
        picker = Suggestions(w)
        self.addCleanup(picker.close)
        self.assertEqual(picker.results.count(), 3)
        with patch.object(w, 'edit_card', return_value=False) as edit:
            picker.search.setText('coup')
            picker.refresh()
            picker.prepare()
            data, links = edit.call_args.args
            self.assertEqual(data['source'], 'Notes du matin')
            self.assertEqual([x[:2] for x in links], [('lexeme','11'), ('lexeme','12')])
            picker.search.setText('voilà')
            picker.refresh()
            picker.prepare()
            data, links = edit.call_args.args
            self.assertEqual((data['front'], links), ('Et voilà !', []))
            picker.search.clear()
            picker.category.setCurrentIndex(2)
            picker.prepare()
            self.assertEqual(edit.call_args.args[1][0][0], 'sens')
        items = expressions(self.db)
        self.assertEqual(len(items), 3)
        self.assertEqual(len(set(e.id for e in items)), 3)
        lesson = HandoutItem.phrase(next(e for e in items if e.id == old.id))
        self.assertEqual(lesson.fr, 'jeter un coup d’œil')
        self.assertNotIn('Notes du matin', repr(lesson))
