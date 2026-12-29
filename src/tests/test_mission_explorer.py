"""Resource-first lesson planning in an isolated, synthetic library."""
from dataclasses import replace
from unittest.mock import patch

import pymupdf
from PyQt5.QtCore import QPoint, Qt, QUrl
from PyQt5.QtTest import QTest

from interface_language import configure
from mission_activity import activity_choices, apply_choice
from mission_activity_dialog import ActivityPreview
from mission_catalog import resolve, review
from mission_lessons import Conflict, Selection, projection
from mission_planning import CLOSING, FREE, REVIEW, goals, Proposal, Review
from mission_window import Missions
from tests.test_mission_lesson import LessonFixture


class ExplorerActivityTests(LessonFixture):
    def setUp(self):
        super().setUp()
        configure(None,'en')
        self.addCleanup(configure,None)
        self.w = Missions(self.db)
        self.addCleanup(self.w.close)
        self.ex = self.w.explorer
        self.catalog = self.ex.catalog

    def options(self,ident):
        return activity_choices(self.catalog,resolve(self.db,ident),self.w.current)

    def test_only_relevant_templates_are_offered(self):
        self.w.load_courses(*self.book.create('Empty',sample=False))
        for key,templates in [('bag',{'luggage'}),('saving',{'story'}),('15.1',{'round','missions'}),
                              ('use-0088',{'connect','workshop'}),('verbs',{'contrast'}),
                              ('surprise',{'missions'}),('travel',{'opening'})]:
            self.assertEqual({o.template[1] for o in self.options(self.ids[key])},templates)
        self.assertFalse(self.options(self.ids['workshop']))
        self.assertEqual({o.template[1] for o in self.options(self.example)},{'model'})
        self.w.save(self.w.current.steps,[],0,cue=(1,None,'A private direction'))
        self.assertFalse(self.options(self.w.current.selections[0].resource_id))

    def test_template_preview_and_insertion_ignore_unrelated_checks(self):
        w = self.w
        w.load_courses(*self.book.create('Manual',sample=False))
        w.save(w.current.steps,[Selection(3,self.ids['verbs'],'key')],0)
        original = w.current
        w.resize(800,560)
        w.show()
        ex = self.ex
        ex.checked.update((self.ids['15.4'],self.ids['bag']))
        ex.query.setText('use-0088')
        ex.search()
        self.app.processEvents()
        self.assertEqual(ex.selected(),self.ids['use-0088'])
        self.assertIn('Suggested activities',ex.details.toPlainText())
        index = next(i for i,c in enumerate(ex.details.choices) if c.template[1]=='connect')
        choice = ex.details.choices[index]
        self.assertNotIn(choice.step.activity_id,self.catalog.items)
        before = self.db.total_changes
        def preview(dialog):
            with pymupdf.open(stream=dialog.data,filetype='pdf') as doc:
                text = ' '.join(p.get_text() for p in doc)
            self.assertIn('Connect two ideas',text)
            self.assertIn('Si',text)
            self.assertNotIn('passeport',text)
        with patch.object(ActivityPreview,'exec_',preview):
            ex.details.anchorClicked.emit(QUrl(f'proof:{index}'))
        self.assertEqual(self.db.total_changes,before)
        # Exercise a real mouse click in the visible list, including at 2x.
        view = ex.details
        target = next((x,y) for y in range(0,view.viewport().height(),3)
                      for x in range(0,view.viewport().width(),8)
                      if view.anchorAt(QPoint(x,y))==f'plan:{index}')
        QTest.mouseClick(view.viewport(),Qt.LeftButton,pos=QPoint(*target))
        self.assertIs(w.tabs.currentWidget(),w.agenda)
        self.assertEqual(w.steps.currentRow(),1)
        self.assertEqual(w.current.version,original.version+1)
        self.assertEqual(w.current.steps[1],choice.step)
        self.assertEqual([s.activity_id for s in w.current.steps[-2:]],[FREE,CLOSING])
        self.assertEqual(w.current.selections,(Selection(2,self.ids['use-0088']),
                                               Selection(4,self.ids['verbs'],'key')))
        self.assertEqual(self.book.draft(w.lesson),w.current)
        self.assertEqual(ex.checked,{self.ids['15.4'],self.ids['bag']})
        self.assertFalse(resolve(self.db,self.ids['use-0088']).eligible)
        w.tabs.setCurrentWidget(ex)
        self.assertEqual(ex.selected(),self.ids['use-0088'])
        self.assertTrue(next(c for c in ex.details.choices if c.template[1]=='connect').linked)

    def test_private_resource_keeps_its_role_and_its_source_edition(self):
        frozen_id = self.publish()
        frozen = self.book.frozen(frozen_id)
        w = self.w
        w.load_lesson()
        w.save(w.current.steps,[p for p in w.current.selections if p.role!='partner'],5)
        existing = next(c for c in self.options(self.ids['surprise']) if c.existing)
        before = w.current
        w.choose_activity(existing)
        self.assertEqual(w.current.steps,before.steps)
        self.assertEqual(w.items.currentItem().data(Qt.UserRole).role,'partner')
        packet = self.book.build(w.current,for_review=True)
        self.assertNotIn('30 %',str(projection(packet,'participant',handout=True)))
        self.assertIn('30 %',str(projection(packet,'animator',handout=True)))
        self.assertEqual(self.book.frozen(frozen_id),frozen)
        linked, = self.options(self.ids['surprise'])
        self.assertTrue(linked.linked)
        before = self.db.total_changes
        w.choose_activity(linked)
        self.assertEqual(before,self.db.total_changes)

    def test_review_is_reused_and_examples_follow_their_specific_mission(self):
        goal = goals(self.db)[0]
        w = self.w
        w.load_courses(*self.book.create('Pair',proposal=Proposal((goal,),90,Review(goal.context,7))))
        i = next(i for i,s in enumerate(w.current.steps) if s.activity_id==REVIEW)
        pick = next(p for p in w.current.selections if p.position==i+1)
        w.save(w.current.steps,[p for p in w.current.selections if p!=pick],i)
        restore, = self.options(pick.resource_id)
        self.assertEqual(restore.existing,i+1)
        w.choose_activity(restore)
        self.assertEqual(w.current.steps[i].minutes,7)
        self.assertEqual(sum(s.activity_id==REVIEW for s in w.current.steps),1)
        model = self.db.execute('SELECT example_id FROM lm_ending WHERE example_id IS NOT NULL LIMIT 1').fetchone()[0]
        self.assertTrue(any(c.existing and c.template[1]=='round' for c in self.options(model)))
        self.assertFalse(any(c.existing for c in self.options(self.example)))

    def test_stale_source_or_draft_and_failed_insert_leave_no_partial_activity(self):
        ident = self.ids['use-0088']
        def get():
            return next(c for c in self.options(ident) if c.template[1]=='connect')
        choice = get()
        with self.assertRaises(Conflict):
            apply_choice(self.book,self.catalog,self.d,replace(choice,need=replace(choice.need,role='key')))
        with patch.object(self.book,'replace_steps',side_effect=Conflict):
            with self.assertRaises(Conflict):
                apply_choice(self.book,self.catalog,self.d,choice)
        self.assertIsNone(self.db.execute('SELECT 1 FROM lm_activity WHERE resource_id=?',
                                          (choice.step.activity_id,)).fetchone())
        review(self.db,choice.resource,True,True)
        with self.assertRaises(Conflict):
            apply_choice(self.book,self.catalog,self.d,choice)
        choice = get()
        updated = self.book.save_draft(self.d,self.d.steps,self.d.selections)
        with self.assertRaises(Conflict):
            apply_choice(self.book,self.catalog,self.d,choice)
        self.assertEqual(self.book.draft(self.lesson),updated)
