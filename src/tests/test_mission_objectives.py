"""Goal selection, grammar and private rehearsal on an in-memory Atlas mirror."""
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from import_atlas import MIGRATIONS
from interface_language import configure
from mission_binding import Workshop, load_groups
from mission_workshop import ConnectorWorkshop
from missions_source import catalog, mirror, MIRRORS
from tests.test_import_atlas import SOURCE
from tests.test_mission_workshop import INFINITIVE


EXTRA = """
INSERT INTO atlas_family VALUES ('fam-002',2,'Cause','Cause','','','','','','{}'),
 ('fam-005',5,'Concession','Concession','','','','','','{}');
INSERT INTO atlas_construction VALUES ('con-005','clause','Début','Front only',NULL,'{}'),
 ('con-002','sequence','Suite','Next idea',NULL,'{}');
INSERT INTO atlas_slot VALUES ('con-005','m',1,'Principale',NULL,NULL),
 ('con-005','c',2,'Connecteur',NULL,NULL),('con-005','s',3,'Raison',NULL,'finite'),
 ('con-002','a',1,'Obstacle',NULL,NULL),('con-002','c',2,'Connecteur',NULL,NULL),
 ('con-002','b',3,'Résultat',NULL,NULL);
INSERT INTO atlas_slot_order VALUES ('con-005',1,1,'c'),('con-005',1,2,'s'),('con-005',1,3,'m'),
 ('con-002',1,1,'a'),('con-002',1,2,'c'),('con-002',1,3,'b');
"""


class ObjectiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        configure(None,'en')
        self.addCleanup(configure,None)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(MIGRATIONS[0].read_text())
        with closing(sqlite3.connect(':memory:')) as src:
            src.executescript(SOURCE+INFINITIVE+EXTRA)
            for n, family, frame, connector, mood in [
                    (13,2,4,'Parce que','indicative'),(16,2,5,'Comme','indicative'),
                    (56,5,2,'Pourtant',None),(62,5,4,'Même si','indicative'),
                    (63,5,4,'Bien que','subjunctive'),(91,7,4,'Pourvu que','subjunctive')]:
                key,context,sense = f'use-{n:04}',f'ctx-{n:04}',f'sen-{n:04}'
                family,frame = f'fam-{family:03}',f'con-{frame:03}'
                src.execute('INSERT INTO atlas_context VALUES (?,?,?,?,?,?)',(context,family,frame,n,connector,connector))
                src.execute("""INSERT INTO atlas_sense VALUES (?,?,?,'','','other','needs_review','{}')""",
                            (sense,family,connector))
                src.execute("""INSERT INTO atlas_use VALUES (?,?,?,?,1,NULL,NULL,?,'needs_review','{}')""",
                            (key,sense,frame,context,connector))
                if mood:
                    src.execute("""INSERT INTO atlas_restriction VALUES (?,1,'s','finite','required',?,'{}')""",
                                (key,mood))
            src.row_factory = sqlite3.Row
            catalog(self.db,{n:mirror(src,self.db,n) for n in MIRRORS})

    def window(self):
        w = ConnectorWorkshop(self.db)
        self.addCleanup(w.close)
        w.show_builder()
        w.resize(765,420)
        w.show()
        self.app.processEvents()
        return w

    def test_build_change_mood_and_compare_concession(self):
        before = self.db.total_changes
        w = self.window()
        b = w.builder
        self.assertEqual(b.goal.count(),3)
        b.goal.setCurrentIndex(b.goal.findData('fam-005'))
        self.assertEqual(b.left.text.text(),'il pleut beaucoup')
        b.left.starter.activated.emit(1)
        self.assertEqual(b.left.text.text(),'il pleut ')
        b.left.text.clear()
        self.assertFalse(b.connect.isEnabled())
        b.left.models.itemClicked.emit(b.left.models.item(0))
        b.connect.click()
        self.assertIn('Même s’il pleut',w.reading.text())
        self.assertIn('Obstacle',w.board.condition.title.text().title())
        self.assertNotIn('use-0088',w.options)
        original = w.session.current
        w.options['use-0063'].trigger()
        self.assertTrue(w.answer.isVisible())
        self.assertTrue(w.board.condition.error.isVisible())
        self.assertNotIn('pleuve',w.feedback.text())
        w.answer.setText('pleuve')
        QTest.keyClick(w.answer,Qt.Key_Return)
        self.assertIn('Bien qu’il pleuve beaucoup',w.reading.text())
        self.assertEqual(w.session.current,original)
        w.apply.click()
        self.assertIn('Fits',w.options['use-0063'].text())
        w.options['use-0056'].trigger()
        self.assertTrue(w.answer.isVisible())
        w.convert.trigger()
        self.assertIn('Il pleut beaucoup. Pourtant, on va au parc.',w.reading.text())
        w.cancel.click()
        w.undo.click()
        w.options['use-0056'].trigger()
        self.assertIn('Il pleut beaucoup. Pourtant, on va au parc.',w.reading.text())
        self.assertLess(w.board.condition.x(),w.board.marker.x())
        w.cancel.click()
        self.assertEqual(w.session.current,original)
        self.assertEqual(self.db.total_changes,before)

    def test_fixed_order_is_previewed_before_acceptance(self):
        w = self.window()
        w.open_connector('use-0013')
        self.assertEqual(w.reading.text(),'On prend la voiture parce qu’il pleut beaucoup.')
        original = w.session.current
        w.options['use-0016'].trigger()
        self.assertTrue(w.board.draft.first)
        self.assertIn('Comme il pleut beaucoup, on prend la voiture.',w.reading.text())
        w.swap.click()
        self.assertEqual(w.session.current,original)
        w.apply.click()
        w.swap.click()
        self.assertTrue(w.session.current.first)
        self.assertIn('fixed order',w.feedback.text())
        w.undo.click()
        self.assertEqual(w.session.current,original)

    def test_tense_correction_and_additional_connector_in_menu(self):
        uses = load_groups(self.db)['fam-007']
        s = Workshop(uses)
        s.start('je réserverai','je pourrai partir')
        self.assertEqual(s.current.check(uses['use-0088']).slots['s'].reason,'present')
        self.assertEqual(s.preview('use-0088',reveal=True).condition.surface,'je peux partir')
        s.start('tu réserveras','je pourrai partir')
        self.assertEqual(s.preview('use-0090',reveal=True).condition.surface,'je puisse partir')
        w = self.window()
        w.builder.connect.click()
        w.options['use-0091'].trigger()
        self.assertTrue(w.answer.isVisible())
        self.assertTrue(w.convert.isEnabled())
        w.convert.trigger()
        self.assertIn('Pourvu que je puisse',w.reading.text())
        w.cancel.click()
        self.assertEqual(w.session.current.use_id,'use-0088')

    def test_dictation_is_opt_in_and_submitting_free_text_does_not_grade_it(self):
        w = self.window()
        b = w.builder
        with patch('mission_recording.HELPER',Path(__file__)):
            b.left.dictate.click()
            self.assertIsNone(w.recorder.mic)
            w.recorder.text.setText('brouillon')
            w.recorder.reject()
            self.assertEqual(b.left.text.text(),'je peux partir')
            b.left.dictate.click()
            w.recorder.text.setText('je dessine un train')
            w.recorder.submit()
        self.assertEqual(b.left.text.text(),'je dessine un train')
        b.connect.click()
        self.assertFalse(w.board.condition.error.isVisible())
        self.assertIn('Ungraded',w.options['use-0091'].text())
        self.assertFalse(w.options['use-0090'].isEnabled())
        w.back.click()
        b.goal.setCurrentIndex(1)
        b.goal.setCurrentIndex(0)
        self.assertEqual(b.left.text.text(),'je dessine un train')

    def test_subjunctive_remains_available_for_concession_and_pourvu_que(self):
        w = self.window()
        w.builder.connect.click()
        self.assertFalse(w.options['use-0090'].isEnabled())
        self.assertTrue(w.options['use-0091'].isEnabled())
        w.back.click()
        b = w.builder
        b.goal.setCurrentIndex(b.goal.findData('fam-005'))
        b.pair.setCurrentIndex(1)
        b.pick_pair()
        b.connect.click()
        w.options['use-0063'].trigger()
        self.assertTrue(w.answer.isVisible())
        w.convert.trigger()
        self.assertIn('Bien que je sois fatigué, je continue à marcher.',w.reading.text())
