import os
import sqlite3
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from gui import QApplication, Dictionary, QInputDialog, startup_options
from storage import initialize_schema, save


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.execute("INSERT INTO frequencies VALUES(1,'créer',1,1,1)")
        self.word = dict(lemma='faire', part_of_speech='verbe', gender=None,
                         feminine_forms=[], plural_forms=[], feminine_plural_forms=[],
                         ipa=[], collocations=[], senses=[dict(
                             sense_id=1, gloss='produire', example='Faire un dessin.',
                             register='courant', synonyms=['créer'], antonyms=[],
                             near_synonyms=[], collocations=[], valences=[])])
        save(db, 'faire', [self.word], 'test', 0)
        self.w = Dictionary(db)
        self.addCleanup(self.w.close)
        self.w.show()
        self.app.processEvents()

    def test_visual_filter_targets_visible_word(self):
        db = self.w.db
        db.execute("INSERT INTO categories_visuelles VALUES(1,'Corps','Body')")
        db.execute("INSERT INTO images_visuelles VALUES(10,1,'test.pdf',0,'',9,'','pus')")
        db.execute("INSERT INTO mots_visuels VALUES(10,0,'pouce','thumb','pouce')")
        db.execute("INSERT INTO mots_visuels VALUES(10,1,'ongle','nail','ongle')")
        self.w.open_visual(9,'pouce')
        view = self.w.visual_view
        view.search.setText('ongle')
        self.assertEqual(view.current().fr,'ongle')
        view.exclude()
        self.assertTrue(view.topic.terms[0].included)
        self.assertFalse(view.topic.terms[1].included)
        self.w.open_visual(1)
        self.assertEqual(view.search.text(),'ongle')
        view.search.setText('ʁ')
        self.assertEqual(view.count.text(),'0 / 2')
        self.assertIsNone(view.current())

    def test_speak_clicked_html_cell_and_selection(self):
        from PyQt5.QtWidgets import QMenu
        from sense_view import table
        view = self.w.nuances.text
        view.setHtml(table(['Mot', 'Nuance', 'Exemple'], [20, 38, 42], [
            ('voir', 'Apercevoir<br>sans effort', 'Je vois un chat.'),
            ('regarder', 'Observer', 'Regarde ici.')]))
        self.w.nuances.show()
        self.app.processEvents()
        view.setTextCursor(view.document().find('un chat'))
        for word, expected in [('voir', 'voir'), ('effort', 'Apercevoir\nsans effort'),
                               ('Je vois', 'Je vois un chat.'), ('Observer', 'Observer')]:
            rect = view.cursorRect(view.document().find(word))
            with patch.object(self.w, 'speak') as speak, patch.object(QMenu, 'exec_', return_value=None):
                self.w.menu(view, rect.center())
                menu = self.w.findChildren(QMenu)[-1]
                actions = {a.text(): a for a in menu.actions()}
                actions['Écouter le champ'].trigger()
                speak.assert_called_once_with(expected)
                actions['Écouter la sélection'].trigger()
                speak.assert_called_with('un chat')

    def test_example_speaker_uses_saved_voice_and_selected_row(self):
        w = self.w
        w.db.executemany('INSERT INTO sens(lexeme_id,numero,definition,exemple,registre) '
                         'VALUES (1,?,?,?,?)', [(2, 'réaliser', 'Faire un voyage.', 'courant'),
                                                (3, 'effectuer', '', 'courant')])
        w.open_entry(1)
        self.app.processEvents()
        voice = w.settings.voice
        voice.addItem('Test A', 'test-a')
        voice.addItem('Test B', 'test-b')
        voice.setCurrentIndex(voice.findData('test-a'))
        w.settings.apply()
        with patch('gui.command', return_value=('mock', [])) as command, patch.object(w.voice, 'start'):
            rect = w.table.visualItemRect(w.table.item(1, 2))
            QTest.mouseClick(w.table.viewport(), Qt.LeftButton, pos=rect.center())
            command.assert_not_called()
            w.table.setCurrentCell(0, 1)
            speaker = QPoint(rect.left()+15, rect.center().y())
            QTest.mouseClick(w.table.viewport(), Qt.LeftButton, pos=speaker)
            command.assert_called_once_with('test-a', 'Faire un voyage.')
            self.assertEqual(w.table.currentRow(), 1)
            voice.setCurrentIndex(voice.findData('test-b'))
            w.settings.apply()
            QTest.keyClick(w.table, Qt.Key_L, Qt.ControlModifier)
            command.assert_called_with('test-b', 'Faire un voyage.')
            w.listen.click()
            command.assert_called_with('test-b', 'faire')
            w.tabs.setCurrentWidget(w.settings)
            self.assertFalse(w.example_action.isEnabled())
            w.tabs.setCurrentIndex(0)
            self.assertTrue(w.example_action.isEnabled())
            w.table.setCurrentCell(2, 1)
            self.assertFalse(w.example_action.isEnabled())
            w.follow('créer')
            self.assertFalse(w.example_action.isEnabled())
            QTest.keyClick(w, Qt.Key_L, Qt.ControlModifier)
            self.assertEqual(command.call_count, 3)

    def test_detail_examples_play_only_the_sentence_and_remain_selectable(self):
        from cards import selected_card
        from PyQt5.QtWidgets import QMenu
        w = self.w
        sentence = 'Il a fait 50 % du trajet à pied. Et toi ?'
        w.db.execute('INSERT INTO constructions(sens_id,construction,exemple) VALUES (1,?,?)',
                     ('faire le trajet', sentence))
        w.db.execute('INSERT INTO expressions(lexeme_id,expression,definition,exemple) VALUES (1,?,?,?)',
                     ('faire mouche', 'atteindre son but', 'Sa réponse a fait mouche.'))
        w.open_entry(1)
        view = w.detail
        for tab, expected in [(1, sentence), (2, 'Sa réponse a fait mouche.'), (5, sentence)]:
            w.sense_pane.nav.setCurrentIndex(tab)
            self.app.processEvents()
            speaker = view.document().find('\ufffc')
            self.assertIn('voix', speaker.charFormat().toolTip())
            point = view.cursorRect(speaker).center() - QPoint(8, 0)
            with patch.object(w, 'speak') as speak:
                QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=point)
                speak.assert_called_once_with(expected)
            self.assertEqual(w.sense_pane.nav.currentIndex(), tab)
        view.setTextCursor(view.document().find('50 %'))
        card = selected_card(view)
        self.assertEqual(card['sentence'], sentence)
        self.assertEqual(card['back'], '50 %')
        self.assertEqual(card['front'], sentence.replace('50 %', '____'))
        with patch.object(w, 'speak') as speak, patch.object(QMenu, 'exec_', return_value=None):
            w.menu(view, point)
            menu = w.findChildren(QMenu)[-1]
            next(a for a in menu.actions() if a.text() == 'Écouter le champ').trigger()
            speak.assert_called_once_with(sentence)

    def test_robert_in_combinations(self):
        from robert_examples import SCHEMA
        db = self.w.db
        db.executescript("""
            INSERT INTO pages_robert VALUES(1,'','hash');
            INSERT INTO articles_robert VALUES(1,'pluie','pluie (nom)',1);
            INSERT INTO collocations_robert VALUES(1,1,1,'pluie + VERBE','reprendre',NULL,95);
            INSERT INTO collocations_robert VALUES(2,1,1,'pluie + VERBE','tomber','La pluie tombe.',95);
        """)
        db.execute(SCHEMA)
        db.execute("""INSERT INTO exemples_robert_luna
            SELECT id,'pluie','pluie (nom)',construction,expression,1,'La pluie reprit.',
                   'gpt-6-luna',CURRENT_TIMESTAMP FROM collocations_robert""")
        save(db, 'pluie', [dict(self.word, lemma='pluie', part_of_speech='nom',
                                collocations=['pluie fine'])], 'test', 0)
        w = Dictionary(db)
        self.addCleanup(w.close)
        w.open_startup(startup_options(['--word', 'pluie']))
        w.sense_pane.nav.setCurrentIndex(1)
        text = w.detail.toPlainText()
        self.assertIn('pluie fine', text)
        self.assertIn('GPT-6 Luna (1)', text)
        self.assertIn('La pluie tombe.', text)
        self.assertEqual(text.count('La pluie reprit.'), 1)
        self.assertIn('#635490', w.detail.toHtml())
        from PyQt5.QtCore import QUrl
        for example in ('La pluie tombe.', 'La pluie reprit.'):
            cursor = w.detail.document().find(example)
            cursor.setPosition(cursor.selectionStart()-1)
            with patch.object(w, 'speak') as speak:
                w.detail.anchorClicked.emit(QUrl(cursor.charFormat().anchorHref()))
                speak.assert_called_once_with(example)
        w.detail_link(QUrl('robert:1'))
        self.assertEqual(w.robert.article, 1)
        self.assertTrue(w.robert.isVisible())
        self.app.processEvents()
        table = w.robert.table
        with patch.object(w, 'speak') as speak:
            for row in range(2):
                item = table.item(row, 3)
                rect = table.visualItemRect(item)
                QTest.mouseClick(table.viewport(), Qt.LeftButton, pos=QPoint(rect.x()+17, rect.center().y()))
                speak.assert_called_with(item.text())

    def test_startup(self):
        w = self.w
        w.db.execute("INSERT INTO sens(lexeme_id, numero, definition, exemple, registre) "
                     "VALUES (1, 2, 'réaliser', 'Faire un voyage.', 'courant')")
        w.open_startup(startup_options(['--definition', 'faire', '--sense', '2']))
        self.assertEqual(w.table.currentRow(), 1)
        w.open_startup(startup_options([]))
        self.assertEqual(w.table.currentRow(), 1)
        w.open_startup(startup_options(['--sense-id', str(w.senses[0][0])]))
        self.assertEqual(w.table.currentRow(), 0)
        w.open_startup(startup_options(['--word', 'créer']))
        self.assertEqual(w.title.text(), 'créer')
        self.assertFalse(w.loading)
        w.open_startup(startup_options(['--collocation', 'accord']))
        self.assertTrue(w.robert.isVisible())
        self.assertEqual(w.robert.search.text(), 'accord')
        w.open_startup(startup_options(['--tab', 'review']))
        self.assertIs(w.tabs.currentWidget(), w.review)
        with patch('sys.stderr'):
            for args in (['--sense', '2'], ['--word', 'faire', '--nuance', 'ici']):
                with self.assertRaises(SystemExit):
                    startup_options(args)

    def test_recent_words_and_restart(self):
        from tempfile import TemporaryDirectory
        from PyQt5.QtCore import QSettings
        with TemporaryDirectory() as tmp:
            def launch():
                settings = QSettings(tmp + '/prefs.ini', QSettings.IniFormat)
                w = Dictionary(self.w.db, settings=settings)
                self.addCleanup(w.close)
                return w

            w = launch()
            w.refresh()
            self.assertFalse(w.recent)
            w.follow("faire")
            self.assertEqual(launch().recent, ["faire"])
            for n in range(12):
                w.follow(f'mot {n}')
            w.follow('créer')
            w.follow('faire')
            w.follow('créer')
            self.assertEqual(len(w.recent), 10)
            self.assertEqual(w.recent[:3], ['créer', 'faire', 'mot 11'])
            w.search.setText('inachevé')
            restored = launch()
            self.assertEqual(restored.search.text(), 'créer')
            self.assertEqual(restored.title.text(), 'créer')
            self.assertFalse(restored.loading)
            restored.populate_recent()
            restored.recent_menu.actions()[1].trigger()
            self.assertEqual(restored.title.text(), 'faire')
            self.assertEqual(launch().title.text(), 'faire')

    def test_difficulty_entry_and_browser_link(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from PyQt5.QtCore import QUrl
        import pymupdf
        from reference import index_book
        from difficulty_entries import matches

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = self.w
        books = w.difficulties
        books.directory = Path(tmp.name)
        books.index = books.directory / 'test.db'
        path = books.directory / 'Test.pdf'
        with pymupdf.open() as doc:
            doc.new_page().insert_text((35, 90), 'Faire un dessin.')
            page = doc.new_page()
            page.insert_text((35, 80), 'Suite de la notice.')
            page.insert_text((35, 180), 'Faire-part : autre notice.')
            doc.save(path)
        index_book(path, books.index)
        db = sqlite3.connect(books.index)
        with db:
            db.execute('CREATE TABLE outline(book,entry,title,page,x,y,w,h,section)')
            db.executemany('INSERT INTO outline VALUES(?,?,?,?,35,?,70,15,0)', [
                (path.name, 1, 'FAI RE', 1, 70), (path.name, 2, 'Faire-part', 2, 160)])
        db.close()
        self.assertFalse(matches(books.index, 'fai'))
        w.open_startup(startup_options(['--difficulty', 'faire']))
        self.assertTrue(books.isVisible())
        self.assertEqual(books.viewer.number.value(), 1)
        w.open_entry(1)
        nav = w.sense_pane.nav
        self.assertTrue(nav.isTabVisible(4))
        nav.setCurrentIndex(4)
        body = w.detail.toPlainText()
        self.assertIn('FAI RE', body)
        self.assertNotIn('Faire un dessin.', body)
        self.assertNotIn('Suite de la notice.', body)
        self.assertNotIn('autre notice', body)
        self.assertEqual(w.detail.document().find('PDF 1').charFormat().anchorHref(), 'passage:0')
        self.assertEqual(w.detail.document().find('PDF 2').charFormat().anchorHref(), 'difficulty:0/2')
        w.detail.anchorClicked.emit(QUrl('difficulty:0/2'))
        self.assertEqual(books.viewer.number.value(), 2)
        self.assertEqual(books.scope.currentData(), path)
        self.assertTrue(books.isVisible())
        self.assertFalse(books.worker.state())
        w.entries[1] = (1, 'autre', 'nom', None, 'autre')
        w.open_entry(1)
        self.assertFalse(nav.isTabVisible(4))
        self.assertNotIn('Suite de la notice.', w.detail.toPlainText())

    def test_search_and_link(self):
        w = self.w
        w.search.setText('creer')
        w.enter()
        self.assertEqual(w.current, 'créer')
        self.assertTrue(w.offer.isVisible())
        with patch.object(QInputDialog, 'getDouble', return_value=(0.02, False)):
            w.request()
        self.assertIsNone(w.loading)
        w.previous()
        self.assertEqual(w.title.text(), 'faire')
        w.follow(w.targets[0])
        save(w.db, 'créer', [dict(self.word, lemma='créer')], 'test', 0)
        w.refresh()
        self.assertFalse(w.offer.isVisible())
        w.previous()
        self.assertEqual(w.title.text(), 'faire')
        w.follow(w.targets[0])
        self.assertEqual(w.title.text(), 'créer')
        self.assertEqual(w.table.rowCount(), 1)

    def test_sense_pane_navigation_and_cloze(self):
        from cards import selected_card
        w = self.w
        pane = w.sense_pane
        self.assertEqual(pane.nav.currentIndex(), 0)
        self.assertFalse(pane.nav.isTabEnabled(3))
        pane.nav.setCurrentIndex(1)
        self.assertEqual(w.targets, ['créer'])
        cursor = w.detail.document().find('un dessin')
        w.detail.setTextCursor(cursor)
        self.assertEqual(selected_card(w.detail)['front'], 'Faire ____.')
        w.db.executemany('INSERT INTO constructions(sens_id,construction,exemple) VALUES (1,?,?)',
                         [(f'faire {n}', 'Exemple') for n in range(20)])
        w.describe()
        self.app.processEvents()
        self.assertEqual(pane.nav.currentIndex(), 1)
        self.assertIn('faire 19', w.detail.toPlainText())
        w.detail.verticalScrollBar().setValue(100)
        self.assertGreater(w.detail.verticalScrollBar().value(), 0)
        pane.nav.setCurrentIndex(0)
        self.assertNotIn('faire 19', w.detail.toPlainText())
        self.assertEqual(w.detail.verticalScrollBar().value(), 0)
        # A local reference book may contain créer even when the dictionary does not.
        with patch('difficulty_entries.matches', return_value=()):
            w.follow('créer')
            self.assertTrue(pane.nav.isHidden())
        w.previous()
        self.assertTrue(pane.nav.isVisible())

    def test_relations_first_and_links_survive_grouping(self):
        w = self.w
        w.db.executemany("INSERT INTO relations_lexicales VALUES(NULL,1,?,?,?)", [
            ('quasi-synonyme', 'réaliser', 'Mettre en œuvre un projet.'),
            ('antonyme', 'défaire', None)])
        w.describe()
        text = w.detail.toPlainText().strip()
        self.assertTrue(text.startswith('Synonymes'))
        self.assertLess(text.index('Antonymes'), text.index('Autres relations'))
        self.assertIn('Mettre en œuvre', text)
        self.assertIn('Type', text)
        self.assertIn('Mot', text)
        self.assertNotIn('Faire un dessin.', text)
        self.assertNotIn('produire', text)
        for term in ('créer', 'défaire', 'réaliser'):
            link = w.detail.document().find(term).charFormat().anchorHref()
            self.assertEqual(w.targets[int(link)], term)

    def test_ipa_in_headword_bar(self):
        w = self.w
        w.db.executemany('INSERT INTO prononciations(lexeme_id,api) VALUES (1,?)',
                         [('/fɛʁ/',), ('/fɛːʁ/',)])
        w.open_entry(1)
        self.assertEqual(w.ipa.text(), '/fɛʁ/  ·  /fɛːʁ/')
        self.assertEqual(w.title.text(), 'faire')
        w.follow('créer')
        self.assertEqual(w.ipa.text(), '')
        w.previous()
        self.assertIn('/fɛʁ/', w.ipa.text())
