"""Exercise the resource guide and both private draft previews on disposable copies."""
from dataclasses import replace
from unittest.mock import patch

import pymupdf
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QInputDialog

from interface_language import configure
from mission_activity_dialog import ActivityEditor, ActivityPreview, ResourceGuide
from mission_catalog import resolve
from mission_lessons import Conflict, Selection, move
from mission_planning import FREE, REVIEW, Proposal, Review, goals
from mission_window import Missions
from tests.test_mission_lesson import LessonFixture


def proof(dialog):
    with pymupdf.open(stream=dialog.data,filetype='pdf') as doc:
        return ' '.join(' '.join(page.get_text() for page in doc).split())


class ActivityTests(LessonFixture):
    def setUp(self):
        super().setUp()
        configure(None,'en')
        self.addCleanup(configure,None)
        self.w = Missions(self.db)
        self.addCleanup(self.w.close)
        self.w.tabs.setCurrentWidget(self.w.agenda)

    def guide(self):
        dialog = ResourceGuide(self.w)
        self.addCleanup(dialog.close)
        return dialog

    def test_editor_uses_available_height_for_text_in_both_languages(self):
        w = self.w
        w.resize(800,560)
        for language in ('en','fr'):
            configure(None,language)
            step = replace(self.d.steps[0],prompt='Une question ?\n'*18,prompt_en='A question?\n'*18)
            dialog = ActivityEditor(w,'Conversation',step,'')
            self.addCleanup(dialog.close)
            dialog.show()
            self.app.processEvents()
            self.assertLess(dialog.height(),560)
            self.assertLess(dialog.width(),800)
            self.assertLess(dialog.minutes.width(),dialog.width()//4)
            self.assertEqual(dialog.prompt.y(),dialog.english.y())
            self.assertLess(dialog.prompt.x(),dialog.english.x())
            self.assertGreater(dialog.prompt.height(),dialog.note.height())
            height = dialog.prompt.height()
            dialog.resize(dialog.width(),dialog.height()+120)
            self.app.processEvents()
            self.assertGreaterEqual(dialog.prompt.height(),height+100)
            dialog.split.setSizes([170,240])
            self.assertGreater(dialog.note.height(),120)
            self.assertEqual(dialog.note.height(),dialog.cue.height())
            dialog.prompt.setPlainText('   ')
            self.assertFalse(dialog.save.isEnabled())
            dialog.prompt.setPlainText('On commence ?')
            self.assertTrue(dialog.save.isEnabled())
            dialog.reject()

    def test_editor_cancel_and_save_preserve_review_duration_bounds(self):
        w = self.w
        goal = goals(self.db)[0]
        proposal = Proposal((goal,),90,Review(goal.context,8))
        w.load_courses(*self.book.create('Pair',proposal=proposal))
        initial = w.current
        i = next(i for i,s in enumerate(initial.steps) if s.activity_id==REVIEW)
        w.steps.setCurrentCell(i,1)
        def edit(dialog):
            self.assertEqual((dialog.minutes.minimum(),dialog.minutes.maximum()),(5,10))
            dialog.minutes.setValue(7)
            dialog.prompt.setPlainText('Posez une question.')
            dialog.english.setPlainText('Ask a question.')
            dialog.note.setPlainText('Private reminder')
            return accepted
        with patch.object(ActivityEditor,'exec_',edit):
            accepted = False
            w.edit_step()
            self.assertEqual(self.book.draft(w.lesson),initial)
            accepted = True
            w.edit_step()
        self.assertEqual(self.book.draft(w.lesson).steps[i],replace(initial.steps[i],minutes=7,
                         prompt='Posez une question.',prompt_en='Ask a question.',notes='Private reminder'))
        self.assertEqual(w.current.selections,initial.selections)

    def test_missing_list_guides_after_reorder_and_saves_once(self):
        w = self.w
        w.explorer.checked.add(self.ids['15.4'])
        self.assertIn('No extra',w.guide_text.text())
        self.assertFalse(w.choose.isEnabled())
        steps,picks = move(self.d.steps,self.d.selections,3,1)
        # The right list used as an animator reference cannot fill a shared need.
        w.save(steps,[replace(p,role='reference') if p.position==1 else p for p in picks],0)
        self.assertIn('Six-word list',w.guide_text.text())
        self.assertIn('!',w.steps.item(0,3).text())
        self.assertTrue(w.choose.isEnabled())
        dialog = self.guide()
        self.assertEqual(dialog.options.count(),1)
        self.assertEqual(dialog.options.item(0).data(Qt.UserRole).id,self.ids['bag'])
        dialog.search.setText('nothing matches')
        self.assertFalse(dialog.add.isEnabled())
        dialog.search.clear()
        dialog.add.click()
        self.assertFalse(dialog.add.isEnabled())
        self.assertNotIn('!',w.steps.item(0,3).text())
        draft = self.book.draft(self.lesson)
        self.assertEqual({(p.role,p.resource_id) for p in draft.selections if p.position==1},
                         {('prompt',self.ids['bag']),('reference',self.ids['bag'])})
        self.assertEqual(w.explorer.checked,{self.ids['15.4']})
        self.assertFalse(resolve(self.db,self.ids['bag']).eligible)
        self.assertEqual(w.steps.currentRow(),0)

    def test_guide_advances_and_limits_private_cues_to_this_activity(self):
        w = self.w
        w.save(self.d.steps,[p for p in self.d.selections if p.position!=6],5,
               cue=(1,None,'A private cue from another step'))
        dialog = self.guide()
        self.assertEqual(dialog.need.kind,'mission')
        dialog.attach()
        self.assertEqual(dialog.need.role,'partner')
        self.assertEqual(dialog.options.count(),1)
        self.assertNotIn('another step',dialog.detail.toPlainText())
        self.assertIn('Animator only',dialog.audience.text())
        with patch.object(QInputDialog,'getMultiLineText',return_value=('Only at noon',True)):
            dialog.write_cue()
        self.assertFalse(dialog.need.required)
        self.assertIn('Required resources attached',dialog.progress.text())
        self.assertEqual(len([p for p in w.current.selections if p.position==6]),2)
        dialog.checklist.setCurrentRow(1)
        self.assertEqual(dialog.options.count(),1)
        self.assertFalse(dialog.add.isEnabled())
        self.assertIn('Only at noon',dialog.detail.toPlainText())
        with patch.object(QInputDialog,'getMultiLineText',return_value=('Only at dusk',True)):
            dialog.write_cue()
        private = [p for p in w.current.selections if p.position==6 and p.role=='partner']
        self.assertEqual(len(private),1)
        self.assertEqual(resolve(self.db,private[0].resource_id).fr,'Only at dusk')

    def test_linked_model_is_optional_and_one_guide_cannot_overwrite_other_window(self):
        w = self.w
        w.steps.setCurrentCell(3,1)
        dialog = self.guide()
        self.assertEqual(dialog.need.kind,'example')
        self.assertIn('Optional',dialog.checklist.currentItem().text())
        self.assertEqual(dialog.options.count(),1)
        self.assertEqual(dialog.options.currentItem().data(Qt.UserRole).id,self.example)
        self.book.save_draft(self.d,self.d.steps,self.d.selections)
        with self.assertRaises(Conflict):
            dialog.attach()
        self.assertEqual(self.book.draft(self.lesson).selections,self.d.selections)

    def test_replacing_pair_goal_and_handout_choices(self):
        w = self.w
        goal,other = goals(self.db)
        proposal = Proposal((goal,),90,Review(goal.context,8))
        w.load_courses(*self.book.create('Pair',proposal=proposal))
        i = next(i for i,s in enumerate(w.current.steps) if s.activity_id==REVIEW)
        w.steps.setCurrentCell(i,1)
        with patch.object(w,'language_review') as review:
            w.choose.click()
            review.assert_called_once()
        w.steps.setCurrentCell(i+1,1)
        self.assertIn(goal.mission.key,w.prompt.toPlainText())
        w.unlink()
        self.assertNotIn(goal.mission.key,w.prompt.toPlainText())
        dialog = self.guide()
        dialog.search.setText(other.mission.key)
        self.assertEqual(dialog.count.text(),'1 / 2')
        dialog.attach()
        self.assertIn(other.mission.key,w.prompt.toPlainText())
        self.assertNotIn(goal.mission.key,w.prompt.toPlainText())
        edited = list(w.current.steps)
        custom = edited[i+1].prompt+' · à vous de choisir'
        edited[i+1] = replace(edited[i+1],prompt=custom)
        w.save(edited,w.current.selections,i+1)
        self.assertEqual(w.current.steps[i+1].prompt,custom)

    def test_preview_is_scoped_unpublished_read_only_and_audience_safe(self):
        w = self.w
        revision = self.publish()
        frozen = self.book.frozen(revision)
        w.load_lesson()
        steps = list(w.current.steps)
        steps[5] = replace(steps[5],notes='NEVER SHOW THIS',prompt='Nouveau projet',prompt_en='Updated plan')
        w.save(steps,[*w.current.selections,Selection(6,self.example)],5)
        w.proof.english.setChecked(True)
        before = self.db.total_changes
        def inspect(dialog):
            self.assertEqual(dialog.role.currentData(),'participant')
            public = proof(dialog)
            for value in ('Updated plan','Si je peux, je pars.', '06', 'DRAFT'):
                self.assertIn(value,public)
            for value in ('30 %','NEVER SHOW THIS','Packing a bag','Teaching tip','Answer key'):
                self.assertNotIn(value,public)
            dialog.role.setCurrentIndex(1)
            private = proof(dialog)
            self.assertIn('30 %',private)
            self.assertNotIn('NEVER SHOW THIS',private)
            dialog.english.setChecked(False)
            self.assertIn('Nouveau projet',proof(dialog))
            dialog.role.setCurrentIndex(0)
            self.assertNotIn('30 %',proof(dialog))
        with patch.object(ActivityPreview,'exec_',inspect):
            w.preview_activity()
        self.assertTrue(w.proof.english.isChecked())
        self.assertEqual(self.db.total_changes,before)
        self.assertEqual(w.steps.currentRow(),5)
        self.assertEqual(frozen,self.book.frozen(revision))
        self.assertEqual(w.proof.revision.count(),1)
        self.assertIsNone(w.console)
        self.assertFalse(resolve(self.db,self.example).eligible)

    def test_preview_template_and_continuation_pages(self):
        w = self.w
        w.load_courses(*self.book.create('Manual',sample=False))
        w.template.setCurrentIndex(w.template.findData(FREE))
        before = self.db.total_changes
        def template(dialog):
            for level in ('A2','B1','B2'):
                self.assertIn(level,proof(dialog))
        with patch.object(ActivityPreview,'exec_',template):
            w.preview_template()
        self.assertEqual(self.db.total_changes,before)
        steps = list(w.current.steps)
        steps[0] = replace(steps[0],prompt_en='Long directions. '*160+'Last line.')
        w.save(steps,w.current.selections,0)
        def continuation(dialog):
            self.assertGreater(dialog.pages,1)
            self.assertIn('Last line.',proof(dialog))
            dialog.next.click()
            self.assertEqual(dialog.viewer.page,1)
            dialog.english.setChecked(False)
            self.assertEqual(dialog.viewer.page,0)
            self.assertFalse(dialog.next.isEnabled())
        with patch.object(ActivityPreview,'exec_',continuation):
            w.preview_activity()
