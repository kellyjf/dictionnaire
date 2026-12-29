"""Private, disposable lesson planning, dictionary lookup and audience boundaries."""
from contextlib import closing
from dataclasses import replace
import sqlite3
from unittest.mock import patch

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtWidgets import QToolBar
from interface_language import configure
from mission_catalog import resolve
from mission_expression_browser import ExpressionBrowser
from mission_expressions import expressions, snapshot_expressions
from mission_handouts import plan
from mission_lessons import Conflict, projection, move
from mission_planner import Planner, PointPicker, ReviewEditor
from mission_planning import (HandoutItem, goals, handout_resources, Proposal, Review,
                              REVIEW, update_review)
from mission_topics import TOPICS
from mission_window import Missions
from tests.test_mission_lesson import LessonFixture


LEXICON = """
CREATE TABLE expressions(id INTEGER PRIMARY KEY,lexeme_id,expression,definition,exemple);
INSERT INTO lexemes VALUES(1,'côté','n'),(2,'avis','n');
INSERT INTO expressions VALUES
    (17,1,'mettre de côté','PRIVATE DEFINITION','PRIVATE EXAMPLE'),
    (18,2,'à mon avis','opinion','Mon avis.'),
    (19,2,'de l’avis de','accord','Exemple.');
"""


class PlanningTests(LessonFixture):
    def setUp(self):
        super().setUp()
        self.addCleanup(configure,None)
        configure(None,'en')

    def window(self):
        w = Missions(self.db)
        self.addCleanup(w.close)
        return w

    def test_sidecar_is_only_lexical_and_never_replaces_an_existing_catalog(self):
        source = self.copy.with_name('reference.db')
        with closing(sqlite3.connect(source)) as db:
            db.executescript('CREATE TABLE lexemes(id,lemme,categorie); CREATE TABLE private_notes(secret);'+LEXICON)
        self.assertEqual(expressions(self.db),[])
        self.assertEqual(snapshot_expressions(source,self.copy),3)
        with self.assertRaises(FileExistsError):
            snapshot_expressions(source,self.copy)
        with self.assertRaises(ValueError):
            snapshot_expressions(self.copy,self.copy)
        source.unlink()
        path = self.copy.with_suffix('.expressions.db')
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[('phrases',)])
        self.assertEqual([e.id for e in expressions(self.db)],[18,19,17])
        self.db.executescript(LEXICON+'DELETE FROM expressions WHERE id!=18;')
        self.assertEqual([e.id for e in expressions(self.db)],[18])

    def test_expression_search_and_choice(self):
        self.db.executescript(LEXICON)
        w = self.window()
        browser = ExpressionBrowser(w,expressions(self.db))
        browser.query.setText("l'avis")
        self.assertEqual(browser.chosen.id,19)
        browser.query.setText('cote')
        self.assertEqual(browser.chosen.phrase,'mettre de côté')
        self.assertIn('PRIVATE DEFINITION',browser.details.toPlainText())
        self.assertIn('PRIVATE EXAMPLE',browser.details.toPlainText())
        browser.query.setText('opinion')
        self.assertFalse(browser.use.isEnabled())
        browser.full.setChecked(True)
        self.assertEqual(browser.count.text(),'1 / 3')
        self.assertEqual(browser.chosen.id,18)
        def next_lesson(browser):
            browser.for_lesson.setChecked(False)
            return True
        with patch.object(ExpressionBrowser,'exec_',next_lesson):
            w.browse_expressions()
        w.explorer.checked.add(self.ids['15.1'])
        dialog = Planner(w)
        self.assertEqual(dialog.panel.checked()[-1].source.id,18)
        dialog.panel.items.item(3).setCheckState(Qt.Unchecked)
        self.assertNotIn('expression',[n.kind for n in dialog.proposal.review.notes()])
        dialog.reject()
        self.assertEqual(len(w.lessons.plan(w.course)),1)

    def test_immediate_filters_history_and_help(self):
        w = self.window()
        w.require_review.setChecked(True)
        ex = w.explorer
        ex.kind.setCurrentIndex(ex.kind.findData('mission'))
        self.assertTrue(all(m.resource.kind=='mission' for m in ex.matches.values()))
        ex.link_filters[self.ids['travel']].setChecked(True)
        self.assertEqual(ex.last['roots'],(self.ids['travel'],))
        ex.link_filters[self.ids['condition']].setChecked(True)
        self.assertEqual(set(ex.last['roots']),{self.ids['condition'],self.ids['travel']})
        previous = ex.last
        self.assertEqual(len(ex.history),3)
        ex.find_related()
        self.assertEqual(ex.related_pane.currentIndex(),1)
        self.assertEqual(len(ex.history),3)
        ex.related_pane.done.click()
        self.assertEqual(ex.last,previous)
        self.assertEqual(len(ex.history),3)
        self.assertTrue(ex.link_filters[self.ids['travel']].isChecked() and ex.link_filters[self.ids['condition']].isChecked())
        self.assertIn('(2)',ex.links.text())
        ex.clear_links()
        self.assertEqual(ex.last['roots'],())
        ex.previous()
        self.assertEqual(ex.last,previous)
        ex.preview.setChecked(False)
        self.assertFalse(ex.matches)
        ex.all.setChecked(True)
        self.assertTrue(ex.last['all'])
        for field in (ex.related,ex.original,ex.check,ex.links,ex.kind,w.courses,w.lessons_box):
            self.assertTrue(field.toolTip())
            self.assertTrue(field.statusTip())
        bar = next(bar for bar in w.findChildren(QToolBar) if bar.windowTitle()=='Missions')
        self.assertEqual([a.text() for a in bar.actions() if a.text()],['New lesson…','Help'])
        self.assertEqual(self.d,self.book.draft(self.lesson))

    def test_expression_browser_can_attach_to_current_lesson_without_changing_other_lessons(self):
        self.db.executescript(LEXICON)
        w = self.window()
        def choose(browser):
            self.assertTrue(browser.for_lesson.isChecked())
            browser.query.setText('mon avis')
            return True
        def save(dialog):
            dialog.save()
            return True
        with patch.object(ExpressionBrowser,'exec_',choose):
            with patch.object(ReviewEditor,'exec_',return_value=False):
                w.browse_expressions()
                self.assertEqual(self.d,self.book.draft(self.lesson))
            with patch.object(ReviewEditor,'exec_',save):
                w.browse_expressions()
                w.browse_expressions()
        self.assertEqual(w.tabs.currentWidget(),w.agenda)
        self.assertIsNone(w.next_expression)
        self.assertIn('(5)',w.handout_button.text())
        draft = self.book.draft(self.lesson)
        notes = handout_resources(self.db,draft)
        self.assertEqual([n.fr for n in notes if n.kind=='expression'],['mettre de côté','à mon avis'])
        self.assertEqual(sum(s.activity_id==REVIEW for s in draft.steps),1)
        _,other = self.book.create('Other',self.course,sample=False)
        w.load_courses(self.course,other)
        self.assertIn('(0)',w.handout_button.text())
        w.explorer.checked = {self.ids['15.1']}
        w.explorer.kind.setCurrentIndex(w.explorer.kind.findData('expression'))
        w.explorer.fill(notes[-1].id)
        self.assertEqual(w.explorer.details.choices[0].template[1],'review')
        w.explorer.details.anchorClicked.emit(QUrl('plan:0'))
        self.assertEqual(handout_resources(self.db,w.current),[notes[-1]])
        self.assertEqual(w.explorer.checked,{self.ids['15.1']})
        self.assertEqual(draft,self.book.draft(self.lesson))

    def test_independent_points_persist_on_both_handouts_across_editions(self):
        self.db.executescript(LEXICON)
        w = self.window()
        pane = ReviewEditor(w)
        def change(picker):
            picker.kind.setCurrentIndex(picker.kind.findData('nuance'))
            picker.query.setText('aimerais')
            self.assertEqual(picker.count.text(),'1 / 3')
            for i in range(picker.options.count()):
                item = picker.options.item(i)
                if not item.isHidden():
                    item.setCheckState(Qt.Unchecked)
            return True
        with patch.object(PointPicker,'exec_',change):
            pane.panel.choose_points()
        pane.panel.extend([HandoutItem.phrase(expressions(self.db)[0])])
        pane.save()
        self.d = w.current
        self.assertEqual([r.kind for r in handout_resources(self.db,self.d)],
                         ['difficulty','rule','expression','expression'])
        steps = list(self.d.steps)
        steps[5] = replace(steps[5],minutes=steps[5].minutes-10)
        self.d = self.book.save_draft(self.d,*move(steps,self.d.selections,len(steps),2))
        w.reload()
        self.d = w.current
        edition = self.publish()
        original = self.book.frozen(edition)
        w.reload()
        editor = ReviewEditor(w)
        self.assertEqual(len(editor.panel.checked()),4)
        self.assertEqual([p.kind for p in editor.panel.checked()],['difficulty','rule','expression','expression'])
        editor.panel.items.item(2).setCheckState(Qt.Unchecked)
        editor.save()
        w.tabs.setCurrentWidget(w.proof)
        self.assertIn('Publish to print your changes',w.proof.help.text())
        self.d = w.current
        changed = self.book.frozen(self.publish())
        w.reload()
        self.assertNotIn('Publish to print your changes',w.proof.help.text())
        self.assertEqual(original,self.book.frozen(edition))
        for packet,expected in [(original,['mettre de côté','à mon avis']),(changed,['à mon avis'])]:
            for audience in ('participant','animator'):
                notes = [x for x in plan(packet,audience).packet['steps'][1]['items'] if x['role']=='handout']
                self.assertEqual([x['fr'] for x in notes if x['kind']=='expression'],expected)
                self.assertNotIn('nuance',[x['kind'] for x in notes])
            self.assertFalse(projection(packet,'participant')['steps'][1]['items'])
            self.assertNotIn('PRIVATE EXAMPLE',str(packet))
            self.assertNotIn('PRIVATE DEFINITION',str(packet))

    def test_planner_context_selection_time_and_legacy_modes(self):
        self.db.executescript(LEXICON)
        w = self.window()
        w.explorer.checked = {goals(self.db)[0].context.id}
        before = self.db.total_changes
        dialog = Planner(w)
        self.assertEqual(len(dialog.chosen),2)
        self.assertEqual(dialog.panel.checked()[-1].source.id,17)
        dialog.goal_items[0][0].setCheckState(0,Qt.Unchecked)
        self.assertEqual([g.mission.key for g in dialog.chosen],['15.4'])
        dialog.duration.setValue(12)
        self.assertFalse(dialog.create.isEnabled())
        dialog.duration.setValue(48)
        dialog.panel.duration.setValue(7)
        self.assertTrue(dialog.create.isEnabled())
        self.assertEqual(self.db.total_changes,before)
        dialog.save()
        new = self.book.draft(dialog.created[1])
        self.assertEqual(sum(s.minutes for s in new.steps),48)
        self.assertEqual(new.steps[1].minutes,7)
        self.assertIn(self.ids['15.4'],[s.resource_id for s in new.selections])
        self.assertNotIn(self.ids['15.1'],[s.resource_id for s in new.selections])
        self.assertEqual(self.book.draft(self.lesson),self.d)
        for mode,expected in [('empty',3),('sample',11)]:
            p = Planner(w)
            p.mode.setCurrentIndex(p.mode.findData(mode))
            p.save()
            self.assertEqual(len(self.book.draft(p.created[1]).steps),expected)

    def test_language_notes_are_print_only_and_individually_gated(self):
        self.db.executescript(LEXICON)
        chosen = tuple(goals(self.db))
        review = Review(chosen[0].context,8,expressions(self.db)[-1])
        proposal = Proposal(chosen,60,review)
        cid,lid = self.book.create('PRIVATE PLAN',minutes=60,proposal=proposal)
        self.d = self.book.draft(lid)
        with self.assertRaises(ValueError):
            self.book.build(self.d)
        self.assertFalse(any(resolve(self.db,p.resource_id).eligible for p in self.d.selections))
        packet = self.book.frozen(self.publish())
        self.assertNotIn('PRIVATE',str(packet))
        self.assertEqual(projection(packet,'participant')['steps'][1]['items'],[])
        for role in ('participant','animator'):
            for english in (True,False):
                layout = plan(packet,role,english=english)
                notes = [x for x in layout.packet['steps'][1]['items'] if x['role']=='handout']
                self.assertEqual([x['kind'] for x in notes],['difficulty','nuance','rule','expression'])
                text = ' '.join(block[0] for page in layout.pages for block in page.blocks)
                self.assertIn('mettre de côté',text)
                self.assertEqual('For a realistic condition' in text,english)
                self.assertIn('Si je peux, je viendrai.',text)
                self.assertEqual('Describe your plan.' in text,english)
                self.assertNotIn('PRIVATE',text)
        self.assertFalse(self.db.execute('PRAGMA foreign_key_check').fetchall())

    def test_review_edit_preserves_existing_steps_and_checks_concurrency(self):
        self.db.executescript(LEXICON)
        w = self.window()
        edit = ReviewEditor(w)
        edit.panel.duration.setValue(6)
        edit.save()
        new = w.current
        self.assertEqual(new.steps[:-1],self.d.steps)
        self.assertEqual(new.steps[-1].activity_id,REVIEW)
        self.assertTrue(w.overrun)
        review = ReviewEditor(w)
        self.assertEqual(review.panel.duration.value(),6)
        self.assertEqual(review.panel.checked()[-1].fr,'mettre de côté')
        review.panel.duration.setValue(9)
        review.panel.items.item(3).setCheckState(Qt.Unchecked)
        review.save()
        self.assertEqual(w.current.steps[-1].minutes,9)
        self.assertEqual(len(w.current.steps),9)
        self.assertFalse(any(resolve(self.db,p.resource_id).kind=='expression' for p in w.current.selections))
        with self.assertRaises(Conflict):
            update_review(self.book,new,review.panel.review)

    def test_stale_preview_and_missing_dictionary_never_create_placeholder_entries(self):
        w = self.window()
        dialog = Planner(w)
        self.assertFalse(dialog.create.isEnabled())
        dialog.goal_items[0][0].setCheckState(0,Qt.Checked)
        proposal = dialog.proposal
        self.assertIsNone(proposal.review.expression)
        self.assertEqual(len(list(proposal.review.notes())),3)
        with self.assertRaises(ValueError):
            self.book.create('Invalid',proposal=replace(proposal,review=replace(proposal.review,minutes=11)))
        self.assertEqual(self.db.execute('SELECT count(*) FROM lm_course').fetchone()[0],1)
        self.db.execute("UPDATE lm_resource SET retired=1 WHERE id=?",(self.ids['15.1'],))
        self.db.commit()
        with self.assertRaises(ValueError):
            self.book.create('Stale',proposal=proposal)
        self.assertEqual(self.db.execute('SELECT count(*) FROM lm_lesson').fetchone()[0],1)

    def test_review_ranges_and_conversational_topics(self):
        self.assertEqual(len(TOPICS),13)
        for topic in TOPICS.values():
            for fr,en in (topic.difficulty,topic.nuance,topic.rule):
                self.assertTrue(fr and en)
                self.assertNotIn('passé simple',(fr+en).lower())
        g = goals(self.db)[0]
        for n in (1,2,6,15,57):
            for mins in (5,10):
                for total in range(10+3*n+mins,361):
                    plan = Proposal((g,)*n,total,Review(g.context,mins))
                    rows = list(plan.agenda())
                    self.assertEqual(sum(r[1] for r in rows),total)
                    self.assertTrue(all(r[1]>=3 for r in rows))
                    self.assertEqual(rows[1][1],mins)
