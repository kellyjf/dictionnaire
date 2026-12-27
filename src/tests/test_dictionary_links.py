"""Phase 2 dictionary acceptance, with disposable lexical and reference data."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QPoint, QUrl, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from dictionary_links import Relationships, ReviewRequired, key
from gui import Dictionary, open_trial
from import_atlas import MIGRATIONS, run_script
from interface_language import configure
from nuances import SCHEMA, save_group
from relationship_dialogs import RuleDialog, SenseDialog
from storage import initialize_schema

MEMBERS = [('assister', 'Aider dans une tâche.', 'Elle assiste le maire.'),
           ('aider', 'Apporter son aide.', 'Elle aide son voisin.')]
FIXTURE = """
INSERT INTO entries(word,model,cost_usd) VALUES ('assister','test',0),('aider','test',0),('zéro','test',0);
INSERT INTO lexemes VALUES (1,'assister','assister','verbe',NULL),
 (2,'aider','aider','verbe',NULL),(3,'zéro','zéro','nom',NULL);
INSERT INTO sens VALUES (11,1,1,'Être présent.','Il assiste au concert.','courant'),
 (12,1,2,'Être témoin.','Elle a assisté au match.','courant'),
 (13,1,3,'Apporter de l’aide.','Il assiste son collègue.','courant'),
 (14,2,1,'Seconder.','Elle aide Paul.','courant'), (15,3,1,'Chiffre.','','');
INSERT INTO relations_lexicales VALUES (1,11,'synonyme','être présent à',NULL),
 (2,12,'synonyme','ÊTRE PRÉSENT À',NULL),(3,12,'synonyme','être témoin de',NULL),
 (4,13,'synonyme','aider',NULL),(5,13,'quasi-synonyme','épauler',NULL),
 (6,13,'antonyme','gêner',NULL);
CREATE TABLE outline(book TEXT,entry INTEGER,page INTEGER,x REAL,y REAL,w REAL,h REAL,
 title TEXT,section INTEGER,preview TEXT);
INSERT INTO outline VALUES ('Test.pdf',1,1,3,35,111,10,'MALGRÉ',0,''),
 ('Test.pdf',1,1,3,49,111,10,'MALGRÉ',1,'Malgré que'),
 ('Test.pdf',1,1,3,70,111,10,'MALGRÉ',2,'Autre sens'),
 ('Test.pdf',2,1,3,90,111,10,'Aider',0,'');
CREATE TABLE pages_difficultes(book TEXT, page INTEGER, body TEXT);
INSERT INTO pages_difficultes VALUES ('Test.pdf',1,'MALGRÉ Malgré que + subj. Autre sens. Aider quelqu’un.');
CREATE TABLE library_files(name TEXT PRIMARY KEY);
CREATE TABLE rules(id INTEGER PRIMARY KEY,statement TEXT,explanation TEXT,status TEXT,norm_status TEXT);
INSERT INTO rules VALUES (1253,'Malgré que','Un emploi discuté.','draft','disputed'),
 (900,'Autre règle','Deuxième exemple.','draft','standard');
"""

GRAMMAR = """
CREATE TABLE sources(id INTEGER PRIMARY KEY,code TEXT,short_title TEXT,title TEXT);
INSERT INTO sources VALUES (1,'etudiant','Livre','Grammaire'),(2,'precis','Autre','Autre livre');
CREATE TABLE pages(id INTEGER PRIMARY KEY,source_id INTEGER,pdf_page INTEGER,pdf_half TEXT,printed_page TEXT);
INSERT INTO pages VALUES (1,1,1,'',NULL),(2,1,2,'L','42'),(3,1,2,'R','43'),(4,1,3,'','44'),
 (5,2,6,'','8');
CREATE TABLE topics(id INTEGER PRIMARY KEY,source_id INTEGER,title TEXT,pdf_page INTEGER,
 parent_id INTEGER,seq INTEGER,number_label TEXT,start_page_id INTEGER,y REAL);
INSERT INTO topics VALUES (1,1,'Concession',2,3,2,'1.',2,155),(2,2,'Temps',6,NULL,0,NULL,5,NULL),
 (3,1,'La phrase',2,NULL,1,'Partie 1',2,40),(4,1,'Sommaire',1,NULL,0,NULL,1,NULL),
 (5,1,'Le complément',2,3,3,'2.',3,690);
CREATE TABLE passages(id INTEGER PRIMARY KEY,topic_id INTEGER,page_id INTEGER,y0 REAL,y1 REAL);
INSERT INTO passages VALUES (10,1,3,710,760),(11,1,2,100,130),(12,2,5,84,130);
CREATE TABLE rule_passages(rule_id INTEGER,passage_id INTEGER,support TEXT);
INSERT INTO rule_passages VALUES (1253,10,'states'),(900,12,'states');
CREATE TABLE source_refs(from_page_id INTEGER,from_topic_id INTEGER,ref_kind TEXT,resolved INTEGER,
 x0 REAL,y0 REAL,x1 REAL,y1 REAL,to_page_id INTEGER,to_y REAL);
INSERT INTO source_refs VALUES (1,4,'pdf_link',1,10,10,140,70,3,690),
 (1,4,'toc',1,10,80,140,155,2,155),(1,4,'pdf_link',1,10,170,140,225,5,0);
CREATE VIRTUAL TABLE search_fts USING fts5(kind,title,text,ref_id UNINDEXED);
INSERT INTO search_fts VALUES ('passage','','Malgré tout',11),
 ('passage','','Malgré que',10),('topic','Malgré tout','',1);
"""


class DictionaryLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(configure, None)
        self.directory = Path(folder.name)
        self.path = self.directory / 'copy.db'
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        initialize_schema(self.db)
        self.db.executescript(SCHEMA + FIXTURE)
        self.gid = save_group(self.db, None, MEMBERS, 'Exemple')
        with self.db:
            run_script(self.db, MIGRATIONS[1].read_text())
        self.repo = Relationships(self.db)

    def window(self, language='fr'):
        with patch('practice.voices', return_value={}):
            w = Dictionary(self.db, language=language)
        self.addCleanup(w.close)
        w.difficulties.directory = self.directory
        w.show()
        w.follow('assister')
        QTest.qWait(25)
        return w

    def test_normalization_and_union_keep_all_sense_ids(self):
        self.assertEqual(key(' L’ÉTÉ '), key("l'e\u0301te\u0301"))
        self.assertNotEqual(key('a'), key('à'))
        self.assertEqual([(x.label, x.senses) for x in self.repo.synonyms(1)], [
            ('être présent à',(11,12)), ('être témoin de',(12,)), ('aider',(13,))])
        self.assertEqual([(x.label,x.senses) for x in self.repo.antonyms(1)], [('gêner',(13,))])

    def test_contrasting_antonyms_highlight_and_back_without_synonyms(self):
        with self.db:
            self.db.execute("INSERT INTO relations_lexicales VALUES (7,12,'antonyme','GÊNER',NULL)")
            self.db.execute("INSERT INTO relations_lexicales VALUES (8,15,'antonyme','aider',NULL)")
        w = self.window('en')
        self.assertIn('Antonyms · 1',w.synonym_title.text())
        term,button = w.synonyms.antonyms[0]
        self.assertEqual(term.senses,(12,13))
        self.assertTrue(button.property('opposite'))
        self.assertFalse(button.isChecked())
        self.assertIn('Antonyms',button.toolTip())
        w.table.setCurrentCell(2,1)
        self.assertTrue(button.text().startswith('• '))
        w.follow('zéro')
        self.assertTrue(w.related.isVisible())
        self.assertTrue(w.synonyms.isVisible())
        self.assertNotIn('Synonyms',w.synonym_title.text())
        self.assertFalse(w.synonyms.buttons)
        w.synonyms.antonyms[0][1].click()
        self.assertEqual(w.title.text(),'aider')
        w.previous()
        self.assertEqual(w.title.text(),'zéro')

    def test_unmigrated_usage_and_compare_open_marked_pdf_without_writing(self):
        import pymupdf
        with self.db:
            self.db.execute('DROP TABLE lm_sense_nuance')
            self.db.execute('DROP TABLE lm_difficulty_rule')
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page()
            doc.save(self.directory/'Test.pdf')
        before = self.path.read_bytes()
        w = self.window('en')
        self.assertFalse(w.relationships.enabled)
        w.search.setText('malgré')
        w.enter()
        self.assertTrue(w.compare_action.isVisible())
        self.assertFalse(w.difficulty_badge.isHidden())
        self.assertEqual(w.detail.document().find('Compare with a rule').charFormat().anchorHref(),'compare:0')
        self.assertNotIn('Malgré que + subj.',w.detail.toPlainText())
        self.assertIn('§ 2',w.detail.toPlainText())
        opened = []
        with patch.object(RuleDialog,'exec_',lambda dialog: opened.append(dialog)):
            w.detail_link(QUrl('compare:1'))
            dialog, = opened
            dialog.show()
            self.assertEqual(dialog.passage.item.section,2)
            self.assertEqual(dialog.viewer.mark,(1,(3,70,111,10)))
            dialog.query.setText('1253')
            self.assertEqual(dialog.rule.id,1253)
            self.assertFalse(dialog.approve.isVisible())
            self.assertFalse(dialog.confirm.isVisible())
            self.assertFalse(dialog.approve.isEnabled())
            dialog.reject()
        self.assertEqual(self.path.read_bytes(),before)

    def test_usage_viewer_comparison_follows_the_current_numbered_marker_only(self):
        import pymupdf
        with pymupdf.open() as doc:
            doc.new_page()
            doc.new_page()
            doc.save(self.directory/'Test.pdf')
        w = self.window()
        books = w.difficulties
        path = self.directory/'Test.pdf'
        books.books[path] = (2,[])
        books.read_outline(self.db,path)
        w.follow('malgré')
        w.detail_link(QUrl('passage:1'))
        self.assertTrue(books.compare.isEnabled())
        with patch.object(w,'compare_passage') as compare:
            books.compare.click()
            self.assertEqual(compare.call_args.args[0].section,2)
            self.assertIs(compare.call_args.args[1],books)
            books.viewer.next.click()
            self.assertFalse(books.compare.isEnabled())
            books.viewer.prev.click()
            self.assertTrue(books.compare.isEnabled())

    def compare_books(self, language='en'):
        import pymupdf
        from grammar import common
        self.db.executescript(GRAMMAR)
        self.repo = Relationships(self.db)
        passage = self.repo.passage('Test.pdf','malgré',1,self.directory)
        with pymupdf.open() as doc:
            doc.new_page()
            spread = doc.new_page(width=800,height=900)
            spread.draw_rect((0,0,400,900),color=None,fill=(0,0,1))
            doc.new_page()
            doc.save(self.directory/'etudiant.pdf')
            doc.save(self.directory/'Test.pdf')
        files = patch.object(common,'reference_pdf',lambda code: self.directory/(code+'.pdf'))
        files.start()
        self.addCleanup(files.stop)
        w = self.window(language)
        w.resize(800,560)
        dialog = RuleDialog(w,self.repo,passage,self.directory)
        self.addCleanup(dialog.close)
        dialog.show()
        QTest.qWait(100)
        return dialog

    def test_comparison_shows_the_actual_half_and_scrolls_to_the_rule(self):
        d = self.compare_books()
        view = d.preview
        self.assertEqual(view.current,(2,'R'))
        self.assertIn('Right',view.printed.text())
        self.assertIn('p. 43',d.results.currentText())
        self.assertNotIn('Malgré que',d.results.currentText())
        self.assertLessEqual(d.width(),770)
        pix = view.image.pixmap().toImage()
        # The right half is white with the orange margin only at the marked height.
        self.assertEqual(pix.pixelColor(2,20).name(),'#ffffff')
        self.assertGreater(pix.pixelColor(2,int(pix.height()*730/900)).red(),200)
        self.assertLess(pix.pixelColor(2,int(pix.height()*730/900)).blue(),100)
        top = view.image.height()*710/900 - view.scroll.verticalScrollBar().value()
        self.assertTrue(0 <= top < view.scroll.viewport().height())
        d.confirm.click()
        self.assertTrue(d.approve.isEnabled())
        view.prev.click()
        self.assertEqual(view.current,(2,'L'))
        self.assertEqual(view.image.pixmap().toImage().pixelColor(10,10).name(),'#0000ff')
        self.assertFalse(d.confirm.isChecked())
        self.assertFalse(d.confirm.isEnabled())
        view.prev.click()
        self.assertFalse(view.prev.isEnabled())
        view.number.setValue(3)
        self.assertFalse(view.next.isEnabled())
        view.back.click()
        self.assertEqual(view.current,(2,'R'))
        self.assertTrue(d.confirm.isEnabled())
        self.assertFalse(d.approve.isEnabled())
        view.plus.click()
        self.assertGreater(view.zoom,1)
        view.fit.click()
        self.assertEqual(view.zoom,1)
        self.assertEqual(d.viewer.number.value(),1)
        d.confirm.click()
        d.viewer.next.click()
        self.assertFalse(d.approve.isEnabled())
        d.viewer.prev.click()
        self.assertTrue(d.confirm.isEnabled())
        self.assertFalse(d.confirm.isChecked())

    def test_usage_panel_fits_the_marked_column_on_mirrored_pages(self):
        import pymupdf
        from reference import PageView
        path = self.directory/'Larousse-demo.pdf'
        with pymupdf.open() as doc:
            for _ in range(2):
                doc.new_page(width=342, height=506)
            doc.save(path)
        view = PageView(compact=True, focus_entry=True)
        self.addCleanup(view.close)
        view.resize(380, 420)
        view.show()
        QTest.qWait(80)
        with patch('difficulty_index.edition', return_value='Larousse'):
            # On a verso page this short heading begins left of the geometric midpoint.
            view.open(path, 2, mark=(166, 220, 21, 11))
            bar = view.scroll.horizontalScrollBar()
            self.assertGreater(bar.value(), 0.9 * bar.maximum())
            view.open(path, 1, mark=(25, 220, 141, 11))
            self.assertEqual(bar.value(), 0)
            self.assertGreater(bar.maximum(), 0)

    def test_search_all_passages_is_view_only_and_clears_stale_results(self):
        d = self.compare_books('fr')
        d.confirm.click()
        d.scope.setCurrentIndex(1)
        self.assertEqual(d.results.count(),2)
        self.assertEqual(d.count.text(),'2 / 3')
        self.assertFalse(d.confirm.isEnabled())
        self.assertFalse(d.approve.isEnabled())
        self.assertIsNone(d.rule)
        QTest.keyClick(d.query, Qt.Key_Down)
        self.assertEqual(d.results.currentIndex(),1)
        d.query.setText('malgre tout')
        QTest.keyClick(d.query, Qt.Key_Return)
        self.assertTrue(d.isVisible())
        self.assertEqual(d.results.count(),1)
        self.assertEqual(d.preview.current,(2,'L'))
        self.assertIn('Gauche',d.preview.printed.text())
        self.assertLessEqual(d.width(),770)
        d.query.setText('" * !!!')
        QTest.qWait(240)
        self.assertFalse(d.preview.current)
        self.assertIsNone(d.preview.image.pixmap())
        self.assertTrue(d.preview.message.isVisible())
        self.assertFalse(d.preview.next.isEnabled())
        self.assertEqual(self.repo.rule_links(d.passage.item),[])

    def test_missing_grammar_file_or_page_never_reuses_a_previous_scan(self):
        d = self.compare_books()
        d.confirm.click()
        d.query.setText('900')
        self.assertIn('Missing PDF',d.preview.message.text())
        self.assertIsNone(d.preview.image.pixmap())
        self.assertFalse(d.approve.isEnabled())
        (self.directory/'precis.pdf').write_bytes((self.directory/'etudiant.pdf').read_bytes())
        d.query.setText('1253')
        self.assertTrue(d.preview.at_target())
        d.query.setText('900')
        self.assertIn('does not match',d.preview.message.text())
        self.assertFalse(d.preview.at_target())
        self.assertFalse(d.confirm.isEnabled())
        self.assertIsNone(d.preview.image.pixmap())

    def test_contents_opens_at_the_selected_section_and_restores_the_rule(self):
        d = self.compare_books()
        d.query.clear()
        d.results.setCurrentIndex(1)
        self.assertEqual(d.rule.id,1253)
        d.confirm.click()
        self.assertTrue(d.approve.isEnabled())
        d.scope.setCurrentIndex(d.scope.findData('contents'))
        QTest.qWait(80)
        c = d.contents
        self.assertEqual(d.book.currentData(),'etudiant')
        self.assertTrue(c.tree.isVisible())
        self.assertTrue(d.viewer.isVisible())
        self.assertFalse(d.preview.isVisible())
        self.assertFalse(d.query.isVisible())
        self.assertFalse(d.confirm.isChecked())
        self.assertFalse(d.approve.isEnabled())
        self.assertIsNone(d.rule)
        self.assertEqual(c.tree.currentItem(),c.items[1])
        self.assertEqual(c.items[1].parent(),c.items[3])
        self.assertTrue(c.items[3].isExpanded())
        self.assertEqual(c.items[1].text(1),'p. 42')
        QTest.keyClick(c.tree,Qt.Key_Return)
        self.assertEqual(d.preview.current,(2,'L'))
        self.assertFalse(c.isVisible())
        self.assertTrue(d.preview.isVisible())
        self.assertFalse(d.confirm.isEnabled())
        d.preview.next.click()
        self.assertEqual(d.preview.current,(2,'R'))
        self.assertFalse(d.confirm.isEnabled())
        d.show_contents.click()
        c.search.setText('complement')
        self.assertEqual(c.count.text(),'1 / 4')
        self.assertFalse(c.items[3].isHidden())
        self.assertTrue(c.items[1].isHidden())
        QTest.keyClick(c.search,Qt.Key_Return)
        self.assertEqual(d.preview.target.topic_id,5)
        self.assertEqual(d.preview.current,(2,'R'))
        d.scope.setCurrentIndex(0)
        self.assertEqual(d.query.text(),'')
        self.assertEqual(d.results.currentIndex(),1)
        self.assertEqual(d.rule.id,1253)
        self.assertEqual(d.preview.target.top,710)
        self.assertTrue(d.confirm.isEnabled())
        self.assertFalse(d.approve.isEnabled())
        self.assertLessEqual(d.width(),770)
        self.assertEqual(d.viewer.number.value(),1)

    def test_contents_without_a_search_match_and_printed_page_jump(self):
        d = self.compare_books('fr')
        d.query.setText('introuvable')
        d.scope.setCurrentIndex(d.scope.findData('contents'))
        self.assertEqual(d.scope.currentText(),'Sommaire')
        d.contents.printed.click()
        self.assertEqual(d.preview.current,(1,''))
        with patch('grammar.preview.QInputDialog.getInt',return_value=(43,True)):
            d.preview.go_printed.trigger()
        self.assertEqual(d.preview.current,(2,'R'))
        with patch('grammar.preview.QInputDialog.getInt',return_value=(42,True)):
            d.preview.printed.linkActivated.emit('print')
        self.assertEqual(d.preview.current,(2,'L'))
        self.assertEqual(d.preview.number.value(),2)
        d.book.setCurrentIndex(d.book.findData('precis'))
        self.assertTrue(d.contents.tree.isVisible())
        self.assertFalse(d.contents.printed.isVisible())
        self.assertFalse(d.preview.isVisible())
        QTest.qWait(50)
        tree = d.contents.tree
        QTest.mouseClick(tree.viewport(),Qt.LeftButton,pos=tree.visualItemRect(d.contents.items[2]).center())
        self.assertIn('PDF introuvable',d.preview.message.text())
        self.assertIsNone(d.preview.image.pixmap())
        d.show_contents.click()
        d.book.setCurrentIndex(d.book.findData('etudiant'))
        self.assertTrue(d.contents.printed.isVisible())
        d.scope.setCurrentIndex(0)
        self.assertEqual(d.query.text(),'introuvable')
        self.assertIsNone(d.preview.current)
        self.assertFalse(d.confirm.isEnabled())
        self.assertEqual(self.repo.rule_links(d.passage.item),[])

    def test_contents_shortcut_returns_to_the_passage_without_a_pending_search(self):
        d = self.compare_books()
        d.scope.setCurrentIndex(1)
        d.results.setCurrentIndex(1)
        target = d.preview.target
        QTest.keyClick(d.query, Qt.Key_T, Qt.ControlModifier)
        self.assertTrue(d.contents.isVisible())
        d.contents.printed.click()
        self.assertEqual(d.preview.current,(1,''))
        QTest.keyClick(d.preview.scroll, Qt.Key_T, Qt.ControlModifier)
        self.assertTrue(d.contents.isVisible())
        QTest.keyClick(d.contents.tree, Qt.Key_T, Qt.ControlModifier)
        self.assertEqual(d.scope.currentData(),'passages')
        self.assertEqual(d.preview.target,target)
        self.assertEqual(d.results.currentIndex(),1)
        d.query.setText('malgré tout')
        d.scope.setCurrentIndex(d.scope.findData('contents'))
        QTest.qWait(240)
        self.assertTrue(d.contents.isVisible())
        self.assertIsNone(d.rule)
        d.scope.setCurrentIndex(1)
        self.assertEqual(d.count.text(),'1 / 3')
        self.assertEqual(d.preview.current,(2,'L'))

    def test_control_click_over_a_contents_link_opens_the_menu_without_following_it(self):
        d = self.compare_books()
        d.scope.setCurrentIndex(d.scope.findData('contents'))
        d.contents.printed.click()
        QTest.qWait(100)
        p = d.preview
        p.plus.click()
        self.assertTrue(p.zoom_input.can_pan)
        width, height = p.page_size
        point = QPoint(round(80*p.image.width()/width), round(40*p.image.height()/height))
        self.assertTrue(p.link_at(point))
        menu = p.page_menu
        self.addCleanup(menu.hide)
        with patch('pdf_zoom.sys.platform', 'darwin'):
            QTest.mousePress(p.image, Qt.LeftButton, Qt.MetaModifier, point)
            self.assertIsNone(p.zoom_input.drag)
            self.assertIsNone(p.pressed)
            QTest.mouseRelease(p.image, Qt.LeftButton, Qt.MetaModifier, point)
        self.assertTrue(p.at_target())
        self.assertIs(self.app.activePopupWidget(), menu)
        self.assertIn(p.go_printed, menu.actions())
        menu.hide()
        QTest.mouseClick(p.image, Qt.RightButton, pos=point)
        self.assertTrue(menu.isVisible())
        self.assertTrue(p.at_target())
        contents = next(a for a in menu.actions() if a.shortcut().toString() == 'Ctrl+T')
        QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(contents).center())
        self.assertTrue(d.contents.isVisible())

    def test_original_contents_links_ignore_drag_inferred_and_cross_book_targets(self):
        d = self.compare_books()
        d.scope.setCurrentIndex(d.scope.findData('contents'))
        d.contents.printed.click()
        QTest.qWait(100)
        p = d.preview
        self.assertEqual(len(p.page_links[1,'']),1)
        def point(y):
            width, height = p.page_size
            return QPoint(round(80*p.image.width()/width),round(y*p.image.height()/height))
        QTest.mouseClick(p.image,Qt.LeftButton,pos=point(120))
        self.assertTrue(p.at_target())
        QTest.mousePress(p.image,Qt.LeftButton,pos=point(15))
        QTest.mouseRelease(p.image,Qt.LeftButton,pos=point(65))
        self.assertTrue(p.at_target())
        p.plus.click()
        QTest.mouseClick(p.image,Qt.LeftButton,pos=point(40))
        self.assertEqual(p.current,(2,'R'))
        self.assertEqual(p.page_top,690)
        self.assertIsNone(p.zoom_input.drag)
        p.back.click()
        self.assertTrue(p.at_target())
        self.assertFalse(d.approve.isEnabled())

    def test_highlight_back_and_no_empty_badges(self):
        for language in ('fr','en'):
            w = self.window(language)
            before = [term.label for term, button in w.synonyms.buttons]
            for i, expected in enumerate(([True,False,False],[True,True,False],[False,False,True])):
                w.table.setCurrentCell(i,1)
                self.assertEqual([term.label for term, button in w.synonyms.buttons], before)
                self.assertEqual([b.text().startswith('• ') for _,b in w.synonyms.buttons], expected)
            w.resize(800,560)
            QTest.qWait(50)
            self.assertTrue(w.table.viewport().rect().intersects(w.table.visualItemRect(w.table.item(2,1))))
            self.assertTrue(w.nuance_badge.isVisible())
            self.assertFalse(w.difficulty_badge.isVisible())
            w.sense_pane.nav.setCurrentIndex(8)
            w.synonyms.buttons[-1][1].click()
            self.assertEqual(w.title.text(),'aider')
            self.assertTrue(w.difficulty_badge.isVisible())
            w.previous()
            self.assertEqual((w.current,w.table.currentRow(),w.sense_pane.nav.currentIndex()), (1,2,8))
            w.follow('zéro')
            self.assertTrue(w.related.isHidden())
            self.assertFalse(any(a.isVisible() for a in w.badge_actions.values()))
            self.assertFalse(w.synonyms.isVisible())

    def test_checkbox_links_survive_reorder_reopen_and_reverse_navigation(self):
        w = self.window()
        dialog = SenseDialog(w,self.repo,self.gid,'assister','assister')
        for node,row,_ in dialog.rows:
            if row.sense_id in (12,13):
                node.setCheckState(0,Qt.Checked)
        dialog.save()
        self.assertEqual(dialog.result(),dialog.Accepted)
        save_group(self.db,self.gid,MEMBERS[::-1],'Nouveau titre')
        with closing(sqlite3.connect(self.path)) as db:
            saved = Relationships(db).group_senses(self.gid)
            self.assertEqual([row.sense_id for row in saved if row.verified],[12,13])
        w.refresh()
        w.follow('aider')
        w.sense_pane.nav.setCurrentIndex(8)
        url = w.detail.document().find('assister · Sens 2').charFormat().anchorHref()
        self.assertTrue(url.startswith('linked:'))
        w.nuances.link(QUrl(url))
        self.assertEqual((w.current,w.table.currentRow()),(1,1))
        w.previous()
        self.assertEqual((w.current,w.sense_pane.nav.currentIndex()),(2,8))
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_long_synonym_set_wraps_and_ambiguous_target_waits_for_selection(self):
        with self.db:
            self.db.execute("INSERT INTO lexemes VALUES (4,'aider','aider','nom',NULL)")
            self.db.executemany("""INSERT INTO relations_lexicales(sens_id,type_relation,terme_cible)
                VALUES (11,'synonyme',?)""", [(f'proposition {n}',) for n in range(20)])
        w = self.window()
        w.resize(800,560)
        QTest.qWait(40)
        self.assertEqual(len(w.synonyms.buttons),23)
        self.assertGreater(w.synonyms.verticalScrollBar().maximum(),0)
        button = next(button for term,button in w.synonyms.buttons if term.label=='aider')
        button.click()
        self.assertEqual(w.current,1)
        self.assertEqual(w.list.count(),2)
        self.assertIn('Plusieurs entrées',w.statusBar().currentMessage())
        self.assertFalse(button.isChecked())

    def test_review_after_member_removal_and_linked_navigation(self):
        w = self.window()
        choice = self.repo.group_senses(self.gid,candidates=True)[1]
        self.repo.save_senses(self.gid, [(choice,True)])
        w.refresh_nuance_panel()
        w.sense_pane.nav.setCurrentIndex(8)
        url = QUrl(w.detail.document().find('assister · Sens 2').charFormat().anchorHref())
        w.detail_link(url)
        self.assertEqual(w.table.currentRow(),1)
        w.previous()
        self.assertEqual(w.table.currentRow(),0)
        with self.db:
            self.db.execute("DELETE FROM mots WHERE mot='assister'")
        with patch('gui.warn') as warn:
            w.detail_link(url)
            warn.assert_called_once()
        self.assertEqual(w.table.currentRow(),0)
        self.assertIn('À vérifier',w.member_links(self.gid))

    def test_changed_definition_and_duplicate_member_require_review(self):
        row = self.repo.group_senses(self.gid,candidates=True)[0]
        self.repo.save_senses(self.gid, [(row,True)])
        ref = (self.gid,row.member_key,row.sense_id)
        self.assertTrue(self.repo.verified_sense(*ref).verified)
        with self.db:
            self.db.execute('UPDATE sens SET definition=? WHERE id=?',('Modifié',row.sense_id))
        with self.assertRaises(ReviewRequired):
            self.repo.verified_sense(*ref)
        current = self.repo.group_senses(self.gid)[0]
        self.repo.save_senses(self.gid, [(current,True)])
        with self.db:
            self.db.execute("INSERT INTO mots VALUES (?,'ASSISTER','assister',1,3)",(self.gid,))
        with self.assertRaises(ReviewRequired):
            self.repo.verified_sense(*ref)
        bad = self.repo.group_senses(self.gid)[0]
        self.assertIsNone(bad.evidence)
        with self.assertRaises(ReviewRequired):
            self.repo.save_senses(self.gid,[(bad,True)])
        self.repo.save_senses(self.gid,[(bad,False)])
        self.assertEqual(self.repo.group_senses(self.gid),[])

    def test_concurrent_member_edit_rolls_back_all_choices(self):
        candidates = self.repo.group_senses(self.gid,candidates=True)
        with self.db:
            self.db.execute("UPDATE contrastes SET nuance='Changé' WHERE mot='aider'")
        with self.assertRaises(ReviewRequired):
            self.repo.save_senses(self.gid,[(r,True) for r in candidates])
        self.assertEqual(self.repo.group_senses(self.gid),[])

    def test_numbered_passage_without_lexeme_and_explicit_review(self):
        w = self.window('en')
        w.search.setText('malgré')
        w.enter()
        self.assertTrue(w.difficulty_badge.isVisible())
        self.assertFalse(w.offer.isVisible())
        self.assertEqual([p.section for p in w.passages],[1,2])
        self.assertEqual(w.detail.document().find('§ 1').charFormat().anchorHref(),'passage:0')
        passage = self.repo.passage('Test.pdf','malgré',1,self.directory)
        self.assertEqual(passage.text,'Malgré que + subj.')
        self.assertEqual(self.repo.passage('Test.pdf','aider',0,self.directory).text,'Aider quelqu’un.')
        dialog = RuleDialog(w,self.repo,passage,self.directory)
        dialog.query.setText('1253')
        self.assertIn('Disputed usage', dialog.status.text())
        self.assertFalse(dialog.approve.isEnabled())
        self.assertEqual(self.repo.rule_links(passage.item),[])
        dialog.confirm.click()
        dialog.query.setText('900')
        self.assertFalse(dialog.approve.isEnabled())
        dialog.query.setText('1253')
        dialog.confirm.click()
        dialog.approve.click()
        link, = self.repo.rule_links(rule_id=1253)
        self.assertEqual(self.repo.resolve_rule(link,self.directory)[0],passage)
        self.assertEqual(self.repo.rule(1253).status,'draft')
        self.assertIn('linkedrule:',w.difficulty_panel())
        self.assertIn('source:',w.rule_sources(1253))
        self.repo.unlink_rule(link)
        with self.assertRaises(ReviewRequired):
            self.repo.resolve_rule(link,self.directory)

    def test_rule_and_excerpt_fingerprints_and_duplicate_heading(self):
        passage = self.repo.passage('Test.pdf','malgré',1,self.directory)
        rule = self.repo.rule(1253)
        self.repo.approve_rule(passage,rule,self.directory)
        link, = self.repo.rule_links(passage.item)
        with self.db:
            self.db.execute("UPDATE rules SET statement='Autre' WHERE id=1253")
        with self.assertRaises(ReviewRequired):
            self.repo.resolve_rule(link,self.directory)
        with self.assertRaises(ReviewRequired):
            self.repo.approve_rule(passage,rule,self.directory)
        with self.db:
            self.db.execute("UPDATE rules SET statement='Malgré que' WHERE id=1253")
            self.db.execute("UPDATE pages_difficultes SET body=replace(body,'subj.','indic.')")
        with self.assertRaises(ReviewRequired):
            self.repo.resolve_rule(link,self.directory)
        with self.db:
            self.db.execute("INSERT INTO outline SELECT * FROM outline WHERE section=1")
        with self.assertRaises(ReviewRequired):
            self.repo.passage('Test.pdf','malgré',1,self.directory)

    def test_copy_launcher_guards_live_and_unmigrated_files(self):
        with patch('gui.DB',self.path):
            with self.assertRaisesRegex(ValueError,'disposable'):
                open_trial(self.path,None)
        self.db.execute('DROP TABLE lm_sense_nuance')
        with self.assertRaisesRegex(ValueError,'0002'):
            open_trial(self.path,None)
