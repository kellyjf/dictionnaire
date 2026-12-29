"""Opt-in clearance never grants permissions or changes who receives private prompts."""
from unittest.mock import patch

from PyQt5.QtCore import QSettings

from interface_language import configure
from mission_catalog import resolve, review, source_details
from mission_lessons import Selection, projection
from mission_meeting import Meeting
from mission_publication import Publication
from mission_window import Missions
from tests.test_mission_lesson import LessonFixture


class ReviewPreferenceTests(LessonFixture):
    def setUp(self):
        super().setUp()
        configure(None,'en')
        self.addCleanup(configure,None)

    def window(self):
        settings = QSettings(str(self.copy.with_suffix('.missions.ini')),QSettings.IniFormat)
        window = Missions(self.db,settings)
        self.addCleanup(window.close)
        return window

    def test_opt_in_survives_reopen_and_hiding_it_clears_stale_filter(self):
        w = self.window()
        ex = w.explorer
        ex.kind.setCurrentIndex(ex.kind.findData('use'))
        self.assertFalse(w.require_review.isChecked())
        self.assertTrue(ex.preview.isHidden() and ex.check.isHidden() and w.resource_check.isHidden())
        self.assertTrue(ex.results.isColumnHidden(2))
        self.assertEqual(len(ex.matches),2)
        self.assertNotIn('source review',ex.details.toPlainText())
        self.assertNotIn('Text and rights',ex.details.toPlainText())
        self.assertNotIn('approved',source_details(self.db,resolve(self.db,self.ids['use-0088']),show_review=False))
        w.require_review.trigger()
        self.assertFalse(ex.preview.isHidden() or ex.check.isHidden() or w.resource_check.isHidden())
        self.assertFalse(ex.results.isColumnHidden(2))
        ex.preview.setChecked(False)
        self.assertFalse(ex.matches)
        w.settings.sync()
        w.close()
        w = self.window()
        self.assertTrue(w.require_review.isChecked())
        ex = w.explorer
        ex.kind.setCurrentIndex(ex.kind.findData('use'))
        ex.preview.setChecked(False)
        w.require_review.trigger()
        self.assertEqual(len(ex.matches),2)
        ex.previous()
        self.assertTrue(ex.last['preview'])
        w.settings.sync()
        self.assertFalse(self.window().require_review.isChecked())

    def test_publish_print_and_present_without_review_writes(self):
        draft = self.book.add_host_steps(self.d,True)
        review(self.db,resolve(self.db,self.ids['use-0088']),True,False)
        w = self.window()
        def statuses():
            return self.db.execute('SELECT id,state,release_ok FROM lm_resource ORDER BY id').fetchall()
        before = statuses()
        with patch.object(Publication,'exec_',side_effect=AssertionError('Unexpected checklist')):
            w.publish()
        self.assertEqual(statuses(),before)
        self.assertEqual(w.proof.revision.currentData(),draft.id)
        self.assertTrue(w.proof.data.startswith(b'%PDF'))
        packet = self.book.frozen(draft.id)
        public = projection(packet,'participant')
        self.assertNotIn(self.ids['surprise'],str(public))
        self.assertNotIn(self.ids['verbs'],str(public))
        self.assertIn(self.ids['surprise'],str(packet))
        mid = w.lessons.start(self.course,draft.id)
        meeting = Meeting(w.lessons,mid)
        self.assertEqual(meeting.presentation(),public['steps'][0])
        w.require_review.trigger()
        with self.assertRaises(ValueError):
            meeting.presentation()
        with patch.object(Publication,'exec_',return_value=False) as shown:
            w.publish()
            shown.assert_called_once()
        self.assertEqual(statuses(),before)

    def test_hidden_review_does_not_expose_private_material_or_retired_sources(self):
        w = self.window()
        with self.assertRaises(ValueError):
            w.lessons.activity_content(self.d.steps[0],[Selection(1,self.ids['surprise'],'prompt')])
        with self.db:
            self.db.execute('UPDATE lm_resource SET retired=1 WHERE id=?',(self.ids['use-0088'],))
        with self.assertRaises(ValueError):
            w.lessons.build(self.d)

    def test_including_pending_keeps_ready_shortlist_and_highlight(self):
        w = self.window()
        w.require_review.trigger()
        ex = w.explorer
        # The last alphabetic activity would lose its place to the first five.
        rid, = self.db.execute("SELECT id FROM lm_resource WHERE kind='activity' ORDER BY label_fr DESC LIMIT 1").fetchone()
        review(self.db,resolve(self.db,rid),True,True)
        ex.kind.setCurrentIndex(ex.kind.findData('activity'))
        ex.preview.setChecked(False)
        self.assertEqual(set(ex.matches),{rid})
        ex.preview.setChecked(True)
        self.assertEqual(ex.selected(),rid)
        self.assertEqual(len(ex.matches),6)
        self.assertIn(rid,ex.matches)
        ex.all.setChecked(True)
        self.assertEqual(len(ex.matches),8)

    def test_old_travel_key_is_corrected_for_new_drafts_without_rewriting_it(self):
        from mission_pilot import EARLIER_MOOD_KEY, MOOD_KEY
        ident = self.ids['mood']
        with self.db:
            self.db.execute('UPDATE lm_resource SET label_fr=? WHERE id=?',(EARLIER_MOOD_KEY,ident))
        before = self.db.total_changes
        packet = self.book.build(self.d,for_review=True)
        self.assertIn(MOOD_KEY,str(projection(packet,'animator')))
        self.assertNotIn(MOOD_KEY,str(projection(packet,'participant')))
        self.assertEqual(self.db.total_changes,before)
        with self.db:
            self.db.execute("UPDATE lm_resource SET label_fr='Ma réponse' WHERE id=?",(ident,))
        self.assertEqual(resolve(self.db,ident).fr,'Ma réponse')
