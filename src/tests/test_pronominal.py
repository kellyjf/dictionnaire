"""Dictionary sense filters, lookup and navigation on a disposable library."""
import os
import sqlite3
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtTest import QTest
from gui import QApplication, Dictionary, startup_options
from interface_language import configure
from storage import initialize_schema


class PronominalSenses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.addCleanup(configure, None)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        initialize_schema(self.db)
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('appeler','test',0),
                ('acheter','test',0),('se fier','test',0),('aider','test',0),('appel','test',0);
            INSERT INTO lexemes VALUES (1,'appeler','appeler','verbe',NULL),
                (2,'acheter','acheter','verbe',NULL),(3,'se fier','se fier','verbe',NULL),
                (4,'aider','aider','verbe',NULL),(5,'appel','appel','nom','masculin');
            INSERT INTO sens VALUES (11,1,1,'Téléphoner.','Il appelle Paul.','courant'),
                (14,1,4,'Avoir pour nom.','Elle s’appelle Inès.','courant'),
                (15,1,5,'Inviter.','Il appelle au calme.','courant'),
                (17,1,7,'Se téléphoner.','On s’appelle demain.','courant'),
                (21,2,1,'Obtenir en payant.','Il achète un livre.','courant'),
                (31,3,1,'Avoir confiance.','Je me fie à lui.','courant'),
                (41,4,1,'Assister.','Elle l’aide à se lever.','courant'),
                (51,5,1,'Action d’appeler.','Il reçoit un appel.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES
                (11,0),(14,1),(17,1),(21,0),(31,1);
            INSERT INTO constructions(sens_id,construction,exemple) VALUES
                (14,'s’appeler + nom','Il s’appelle Luc.'),
                (21,'acheter qqch','Elle achète un pull.'),
                (21,'s''acheter qqch','Elle s’achète une veste.'),
                (41,'aider qqn à se lever','Je l’aide à se lever.');
            INSERT INTO traductions(sens_id,anglais) VALUES (14,'to be called');
            INSERT INTO relations_lexicales(sens_id,type_relation,terme_cible)
                VALUES (14,'synonyme','se nommer');
        """)

    def window(self, lang='en'):
        w = Dictionary(self.db, language=lang)
        self.addCleanup(w.close)
        w.resize(800, 560)
        w.show()
        self.app.processEvents()
        return w

    def test_tabs_keep_numbers_links_and_current_sense(self):
        w = self.window()
        w.follow('appeler')
        self.app.processEvents()
        tabs, table = w.sense_tabs, w.table
        self.assertGreaterEqual(tabs.height(), tabs.sizeHint().height())
        self.assertEqual(tabs.tabText(0), 'appeler (2)')
        self.assertEqual(tabs.tabText(1), 's’appeler (2)')
        self.assertEqual([table.item(i,0).text() for i in range(4) if not table.isRowHidden(i)], ['1','5'])
        self.assertIn('Non-pronominal', tabs.tabToolTip(0))
        self.assertIn('reflexive', tabs.tabToolTip(1))
        QTest.mouseClick(tabs, Qt.LeftButton, pos=tabs.tabRect(1).center())
        self.assertEqual([table.item(i,0).text() for i in range(4) if not table.isRowHidden(i)], ['4','7'])
        self.assertEqual(table.currentRow(), 1)
        self.assertEqual(table.item(1,1).data(Qt.UserRole), 'to be called')
        self.assertEqual(table.item(1,1).data(Qt.UserRole+1), 's’appeler')
        self.assertTrue(w.synonyms.buttons[0][1].isChecked())
        table.setCurrentCell(3,1)
        self.assertEqual(w.sense_links(3)[0][:2], ('sens','17'))
        w.refresh()
        self.assertEqual((tabs.currentIndex(),table.currentRow()), (1,3))
        w.follow('appel')
        self.assertFalse(tabs.isVisible())
        self.assertFalse(table.isRowHidden(0))
        w.previous()
        self.assertEqual((tabs.currentIndex(),table.currentRow()), (1,3))
        w.sense_pane.nav.setCurrentIndex(5)
        w.detail_link(QUrl('sense:11'))
        self.assertEqual((tabs.currentIndex(),table.currentRow()), (0,0))
        self.assertEqual(w.sense_pane.nav.currentIndex(), 5)
        self.assertEqual([table.item(i,0).text() for i in range(4) if not table.isRowHidden(i)], ['1','5'])
        w.detail_link(QUrl('sense:17'))
        self.assertEqual((tabs.currentIndex(),table.currentRow()), (1,3))
        self.assertEqual(w.current_example(), 'On s’appelle demain.')
        self.assertEqual(w.sense_pane.nav.currentIndex(), 5)

    def test_form_search_and_explicit_sense_links(self):
        w = self.window('fr')
        w.search.setText("s'app")
        w.filter()
        self.assertTrue(w.list.item(0).text().startswith('s’appeler'))
        w.choose(w.list.item(0))
        self.assertEqual((w.current, w.sense_tabs.currentIndex(), w.table.currentRow()), (1,1,1))
        self.assertEqual(w.sense_tabs.tabText(1), 's’appeler (2)')
        self.assertIn('non pronominaux', w.sense_tabs.tabToolTip(0))
        w.open_startup(startup_options(['--word',"s'appeler",'--sense','7']))
        self.assertEqual((w.sense_tabs.currentIndex(), w.table.currentRow()), (1,3))
        w.jump(QUrl('sens/15'))
        self.assertEqual(w.table.currentRow(), 2)
        self.assertFalse(w.table.isRowHidden(2))
        w.follow('se fier')
        self.assertFalse(w.sense_tabs.isTabVisible(0))
        self.assertEqual(w.sense_tabs.currentIndex(), 1)
        self.assertEqual(w.sense_tabs.tabText(1), 'se fier (1)')
        w.follow('aider')
        self.assertFalse(w.sense_tabs.isVisible())
        w.follow('absent')
        self.assertFalse(w.sense_tabs.isVisible())

    def test_first_sense_pronominal_and_no_explicit_infinitive(self):
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('laver','test',0);
            INSERT INTO lexemes VALUES (6,'laver','laver','verbe',NULL);
            INSERT INTO sens VALUES (61,6,1,'Faire sa toilette.','Il se lave.','courant'),
                (62,6,2,'Nettoyer.','Il lave sa voiture.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES (61,1),(62,0);
        """)
        w = self.window()
        w.follow('laver')
        tabs, table = w.sense_tabs, w.table
        self.assertEqual([tabs.tabText(i) for i in range(2)], ['laver (1)', 'se laver (1)'])
        self.assertEqual(table.currentRow(), 1)
        self.assertTrue(table.isRowHidden(0))
        self.assertEqual(w.current_example(), 'Il lave sa voiture.')
        w.open_startup(startup_options(['--word', 'laver', '--sense', '1']))
        self.assertEqual((tabs.currentIndex(), table.currentRow()), (1,0))
        self.assertTrue(table.isRowHidden(1))
        self.assertEqual(w.current_example(), 'Il se lave.')
        tabs.setCurrentIndex(0)
        self.assertEqual(table.currentRow(), 1)
        w.follow('se laver')
        self.assertEqual((tabs.currentIndex(), table.currentRow()), (1,0))

    def test_mixed_use_plays_and_captures_the_displayed_example(self):
        w = self.window()
        before = self.db.total_changes
        w.follow('acheter')
        self.assertTrue(w.sense_tabs.isTabVisible(0))
        self.assertEqual(w.sense_tabs.tabText(0), 'acheter (1)')
        self.assertEqual(w.sense_tabs.tabText(1), 's’acheter (1)')
        self.assertIsNone(w.table.item(0,1).data(Qt.UserRole+1))
        self.assertEqual(w.current_example(), 'Il achète un livre.')
        w.search.setText('s’acheter')
        w.enter()
        self.assertEqual(w.sense_tabs.currentIndex(), 1)
        with patch.object(w, 'speak') as speak, patch.object(w,'edit_card') as edit:
            w.example_action.trigger()
            speak.assert_called_once_with('Elle s’achète une veste.')
            w.from_sense()
            data, links = edit.call_args.args
            self.assertEqual(data['sentence'], 'Elle s’achète une veste.')
            self.assertEqual(links[0][:2], ('sens','21'))
        w.sense_pane.nav.setCurrentIndex(3)
        self.assertIn('s’acheter', w.detail.toPlainText())
        w.sense_tabs.setCurrentIndex(0)
        self.assertEqual(w.current_example(), 'Il achète un livre.')
        self.assertNotIn('s’acheter', w.detail.toPlainText())
        self.assertIsNone(w.table.item(0,1).data(Qt.UserRole+1))
        self.assertEqual(self.db.total_changes, before)

    def test_explicit_constructions_split_a_marked_sense(self):
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('fermer','test',0);
            INSERT INTO lexemes VALUES (6,'fermer','fermer','verbe',NULL);
            INSERT INTO sens VALUES (61,6,1,'Clore.','La porte se ferme.','courant'),
                (62,6,2,'Cesser son activité.','Il ferme sa boutique.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES (61,1),(62,1);
            INSERT INTO constructions(sens_id,construction,exemple) VALUES
                (61,'fermer qqch','Il ferme la porte.'),
                (61,'qqch se fermer','La porte se ferme toute seule.'),
                (62,'fermer un commerce','Il ferme sa boutique avant de se coucher.');
        """)
        w = self.window()
        w.follow('fermer')
        tabs = w.sense_tabs
        self.assertEqual([tabs.tabText(i) for i in range(2)], ['fermer (2)', 'se fermer (1)'])
        self.assertEqual(w.current_example(), 'Il ferme la porte.')
        w.sense_pane.nav.setCurrentIndex(3)
        self.assertNotIn('yes', w.detail.toPlainText())
        tabs.setCurrentIndex(1)
        self.assertEqual(w.current_example(), 'La porte se ferme toute seule.')
        self.assertTrue(w.table.isRowHidden(1))
        self.assertIn('se fermer', w.detail.toPlainText())
        tabs.setCurrentIndex(0)
        self.assertEqual(w.current_example(), 'Il ferme la porte.')
        self.assertFalse(w.table.isRowHidden(1))

    def test_pronominal_variants_keep_their_own_form(self):
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('prendre','test',0);
            INSERT INTO lexemes VALUES (6,'prendre','prendre','verbe',NULL);
            INSERT INTO sens VALUES (61,6,1,'Saisir.','Il prend un livre.','courant'),
                (62,6,2,'Attaquer.','Il s’en prend à moi.','courant'),
                (63,6,3,'Se coincer.','Son manteau se prend dans la porte.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES (62,1),(63,1);
            INSERT INTO constructions(sens_id,construction,exemple) VALUES
                (62,'s’en prendre à qqn','Il s’en prend à moi.'),
                (63,'se prendre dans qqch','Sa veste se prend dans la porte.');
        """)
        w = self.window('fr')
        w.follow("s'en prendre")
        self.assertEqual(w.sense_tabs.tabText(1), 'se prendre (2)')
        self.assertEqual(w.table.item(w.table.currentRow(),1).data(Qt.UserRole+1), 's’en prendre')
        w.follow('se prendre')
        self.assertEqual(w.table.currentRow(), 2)
