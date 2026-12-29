"""Handbook p. 60. Offline fixtures only, with simulated review decisions."""
from contextlib import closing
from dataclasses import replace
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pymupdf
from PyQt5.QtCore import Qt, QSettings, QUrl
from PyQt5.QtWidgets import QApplication

from import_atlas import import_atlas
from interface_language import configure
from mission_catalog import Catalog, resolve, review, review_items, source_details
from mission_handouts import duplex_sheets, plan, render, ROLES
from mission_lessons import Lessons, Selection, move, Conflict
from mission_pilot import install_pilot
from mission_window import Missions
from missions_source import ATLAS, digest
from tests.test_import_atlas import FILES, SOURCE


class LessonFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'atlas'
        self.copy = Path(tmp.name)/'library.db'
        source = self.root/ATLAS
        source.parent.mkdir(parents=True)
        with closing(sqlite3.connect(source)) as db:
            db.executescript(SOURCE)
        for name,value in FILES.items():
            path = self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(value)
        self.db = sqlite3.connect(self.copy)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE lexemes(id INTEGER PRIMARY KEY,lemme TEXT,categorie TEXT);
            CREATE TABLE sens(id INTEGER PRIMARY KEY,lexeme_id INTEGER,numero INTEGER,definition TEXT);
            CREATE TABLE groupes(id INTEGER PRIMARY KEY,titre TEXT);
            CREATE TABLE mots(groupe_id,mot,cle,position);
            CREATE TABLE outline(book,entry,page,x,y,w,h,title,section,preview);
            CREATE TABLE rules(id INTEGER PRIMARY KEY,statement,explanation,status,norm_status);
        """)
        import_atlas(self.root,self.copy,apply=True)
        self.book = Lessons(self.db)
        self.ids = install_pilot(self.db)
        # Preserve the exact original eight-step Phase 5 fixture for compatibility checks.
        self.course,self.lesson = self.book.create('PRIVATE COURSE TITLE',hosted=False)
        self.d = self.book.draft(self.lesson)
        self.example = self.db.execute("SELECT id FROM lm_resource WHERE source_key='ex-032'").fetchone()[0]

    def approve(self):
        ids = {s.activity_id for s in self.d.steps} | {s.resource_id for s in self.d.selections}
        review_items(self.db,[(resolve(self.db,i),True,True) for i in ids])

    def publish(self):
        self.approve()
        return self.book.publish(self.d,digest(self.book.build(self.d)))


class LessonTests(LessonFixture):
    def test_explorer_paths_pins_ranking_and_cache_after_review_and_import(self):
        catalog = Catalog(self.db)
        roots = [self.ids['travel'],self.ids['condition']]
        filters = dict(roots=roots,language='en',kind='use',preview=True)
        initial = catalog.find_resources(filters)
        self.assertIs(catalog.find_resources(filters),initial)
        self.assertEqual(initial.matched,2)
        self.assertEqual({m.label for m in initial.rows},{'If','Provided'})
        self.assertTrue(all(len(m.reasons)>=2 for m in initial.rows))
        self.assertIn('Condition + indicative',initial.rows[0].reasons)
        self.assertEqual(catalog.find_resources(dict(filters,preview=False)).matched,0)
        self.approve()
        revised = catalog.find_resources(dict(filters,preview=False))
        self.assertEqual(revised.matched,2)
        self.assertTrue(all(m.resource.eligible for m in revised.rows))
        self.assertEqual(catalog.find_resources(dict(filters,language='fr')).rows[0].label,'Si')
        code = self.ids['use-0090']
        other = self.ids['use-0088']
        results = catalog.find_resources(dict(filters,gaps=[code],carry=[code]),[other,'absent'])
        self.assertEqual([m.score for m in results.rows],[3,6])
        self.assertEqual(results.missing_pins,('absent',))
        self.assertIn('subjunctive',source_details(self.db,resolve(self.db,code)))
        with closing(sqlite3.connect(self.root/ATLAS)) as src,src:
            src.execute("UPDATE atlas_use SET gloss_en='New wording' WHERE id='use-0090'")
        import_atlas(self.root,self.copy,apply=True)
        updated = catalog.find_resources(filters)
        self.assertEqual({m.label for m in updated.rows},{'If','New wording'})
        self.assertEqual(catalog.find_resources(dict(filters,preview=False)).matched,1)

    def test_only_approved_edges_and_three_hops_no_cycles(self):
        cat = Catalog(self.db)
        filters = dict(roots=[self.ids['next-year']],preview=True,all=True)
        result = cat.find_resources(filters)
        self.assertNotIn(self.example,[m.resource.id for m in result.rows])
        self.assertIn(self.ids['use-0088'],[m.resource.id for m in result.rows])
        with self.db:
            self.db.execute("UPDATE lm_edge SET state='pending' WHERE relation='takes_place_in'")
        self.assertEqual(cat.find_resources(filters).matched,0)
        self.assertEqual(len(cat.find_resources(dict(preview=True,kind='activity')).rows),5)
        self.assertEqual(cat.find_resources(dict(preview=True,kind='activity',all=True)).matched,8)

    def test_draft_is_atomic_and_reorder_carries_links(self):
        changed,picks = move(self.d.steps,self.d.selections,6,2)
        self.assertEqual(sum(p.position==2 for p in picks),3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.book.save_draft(self.d,changed,[*picks,Selection(14,'missing')])
        self.assertEqual(self.book.draft(self.lesson),self.d)
        with closing(sqlite3.connect(self.copy)) as other:
            saved = Lessons(other).save_draft(self.d,changed,picks)
        with self.assertRaises(Conflict):
            self.book.save_draft(self.d,self.d.steps,self.d.selections)
        self.assertEqual(self.book.draft(self.lesson),saved)

    def test_independent_review_missing_records_and_audience_gate(self):
        self.approve()
        d = self.book.save_draft(self.d,self.d.steps,(*self.d.selections,Selection(4,self.example)))
        for flag,rights in [(False,False),(True,False),(False,True)]:
            review(self.db,resolve(self.db,self.example),flag,rights)
            with self.assertRaisesRegex(ValueError,'ex-032'):
                self.book.build(d)
        review(self.db,resolve(self.db,self.example),True,True)
        self.assertIn('Si je peux',str(self.book.build(d)))
        with self.db:
            self.db.execute("UPDATE lm_resource SET retired=1 WHERE id=?",(self.example,))
        with self.assertRaisesRegex(ValueError,'unavailable'):
            self.book.build(d)
        bad = self.book.save_draft(d,d.steps,[Selection(4,self.ids['surprise'],'prompt')])
        with self.assertRaisesRegex(ValueError,'surprise'):
            self.book.build(bad)
        with self.db:
            self.db.execute("UPDATE lm_resource SET state='pending' WHERE kind='activity'")
        with self.assertRaisesRegex(ValueError,'opening'):
            self.book.build(bad)

    def test_agenda_revision_journal_and_replay(self):
        self.assertEqual(len(self.d.steps),8)
        self.assertEqual(sum(s.minutes for s in self.d.steps),90)
        steps = list(self.d.steps)
        steps[3] = replace(steps[3],minutes=20,notes='SECRET')
        steps[5] = replace(steps[5],minutes=15)
        self.approve()
        d = self.book.save_draft(self.d,steps,self.d.selections)
        packet = self.book.build(d)
        self.assertEqual(packet['minutes'],90)
        self.assertNotIn('SECRET',str(packet))
        rid = self.book.publish(d,digest(packet))
        m = self.book.start(self.course,rid)
        self.book.record(m,4,311,'paused')
        self.assertEqual(self.db.execute('SELECT position,remaining_sec FROM lm_meeting').fetchone(),(4,889))
        self.book.record(m,4,995,'done',close=True)
        with self.assertRaises(ValueError):
            self.book.record(m,4,0,'paused')
        with self.assertRaises(sqlite3.IntegrityError),self.db:
            self.db.execute('UPDATE lm_step SET minutes=4 WHERE revision_id=?',(rid,))
        with self.assertRaises(sqlite3.IntegrityError),self.db:
            self.db.execute('DELETE FROM lm_run WHERE meeting_id=?',(m,))
        with self.assertRaises(Conflict):
            self.book.save_draft(d,[],[])
        fresh = self.book.draft(self.lesson)
        self.book.save_draft(fresh,self.d.steps,[])
        _,second = self.book.create('Encore',self.course)
        self.book.reorder(self.course,[self.lesson,second],[second,self.lesson])
        self.assertEqual(self.db.execute('SELECT revision_id,state FROM lm_meeting').fetchone(),(rid,'closed'))
        before = self.copy.read_bytes()
        self.assertFalse(import_atlas(self.root,self.copy)['counts']['added'])
        self.assertNotIn('backup',import_atlas(self.root,self.copy,apply=True))
        self.assertEqual(self.copy.read_bytes(),before)
        self.assertEqual(self.book.frozen(rid),packet)
        self.assertEqual(self.db.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_changed_preview_and_overrun(self):
        self.approve()
        long = [replace(self.d.steps[0],minutes=10),*self.d.steps[1:]]
        d = self.book.save_draft(self.d,long,self.d.selections)
        with self.assertRaises(ValueError):
            self.book.build(d)
        proof = self.book.build(d,allow_overrun=True)
        self.assertEqual(proof['minutes'],95)
        with self.db:
            self.db.execute("UPDATE lm_mission SET goal_fr='Autre projet'")
        with self.assertRaises(Conflict):
            self.book.publish(d,digest(proof),allow_overrun=True)
        self.assertEqual(self.book.draft(self.lesson),d)

    def test_private_follow_up_persists_across_reopen(self):
        mid = self.book.start(self.course,self.publish())
        self.book.observe(mid,'SECRET',links=[self.ids['15.1']])
        with self.assertRaises(ValueError):
            self.book.observe(mid,'SECRET','Secret')
        nid = self.book.observe(mid,'SECRET','Un autre contexte')
        _,second = self.book.create('Deux',self.course,hosted=False)
        with closing(sqlite3.connect(self.copy)) as db:
            reopened = Lessons(db)
            self.assertEqual(reopened.queue(self.course),[(nid,'Un autre contexte')])
            self.assertEqual(reopened.queue('other'),[])
            draft = reopened.take(self.course,nid,reopened.draft(second),1)
            self.assertEqual(reopened.queue(self.course),[])
            with self.assertRaises(ValueError):
                reopened.build(draft)
            follow = resolve(db,draft.selections[0].resource_id)
            self.assertEqual(follow.fr,'Un autre contexte')
            review(db,follow,True,True)
            self.assertNotIn('SECRET',str(reopened.build(draft)))

    def test_desktop_search_history_hidden_choices_and_timing(self):
        self.addCleanup(configure,None)
        for lang in ('fr','en'):
            configure(None,lang)
            w = Missions(self.db)
            self.addCleanup(w.close)
            w.resize(800,560)
            w.show()
            self.app.processEvents()
            self.assertEqual(w.width(),800)
            ex = w.explorer
            ex.link_filters[self.ids['travel']].setChecked(True)
            ex.link_filters[self.ids['condition']].setChecked(True)
            ex.kind.setCurrentIndex(ex.kind.findData('use'))
            ex.search()
            self.assertEqual(ex.results.rowCount(),2)
            ex.results.setCurrentCell(1,0)
            rid = ex.selected()
            self.assertIsNone(ex.results.item(1,0).data(Qt.CheckStateRole))
            ex.journal_checks.setChecked(True)
            ex.results.item(1,0).setCheckState(Qt.Checked)
            ex.query.setText('missing string')
            ex.search()
            self.assertEqual(ex.results.rowCount(),0)
            self.assertEqual(ex.checked,{rid})
            ex.previous()
            self.assertEqual(ex.selected(),rid)
            self.assertEqual(ex.results.item(ex.results.currentRow(),0).checkState(),Qt.Checked)
            ex.find_related()
            links = ex.related_pane.list
            self.assertIn(self.ids['condition'],[links.item(i).data(Qt.UserRole).resource.id for i in range(links.count())])
            ex.related_pane.done.click()
            self.assertEqual(ex.selected(),rid)
            original = w.current
            index = next(i for i,c in enumerate(ex.details.choices) if c.linked)
            ex.details.anchorClicked.emit(QUrl(f'plan:{index}'))
            self.assertEqual(original,w.current)
            self.assertEqual(w.steps.currentRow(),3)
            with patch('mission_window.form',return_value=True):
                w.transfer()
            self.assertEqual(w.total.text(),'90 / 90 min')
            self.assertEqual(sum(s.resource_id==rid and s.position==4 for s in w.current.selections),1)
            w.close()

    def test_explorer_opens_private_workshop_without_changing_the_lesson(self):
        from PyQt5.QtCore import QUrl
        from PyQt5.QtTest import QTest
        self.addCleanup(configure,None)
        configure(None,'en')
        w = Missions(self.db)
        self.addCleanup(w.close)
        w.resize(800,560)
        w.show()
        w.activateWindow()
        QTest.qWait(30)
        ex, practice = w.explorer, w.workshop
        w.require_review.setChecked(True)
        writes = self.db.total_changes
        ex.query.setText('use-0090')
        ex.search()
        self.assertIn('workshop:use-0090', ex.details.toHtml())
        ex.details.anchorClicked.emit(QUrl('workshop:use-0090'))
        self.assertIs(w.tabs.currentWidget(), practice)
        self.assertIn('same subject',practice.feedback.text())
        self.assertIsNone(practice.selected)
        practice.example.setCurrentIndex(2)
        practice.choices['use-0090'].click()
        self.assertEqual(practice.selected, 'use-0090')
        self.assertIn('pending',practice.source.text())
        practice.convert.trigger()
        practice.apply.click()
        self.assertEqual(practice.session.current.use_id,'use-0090')
        w.tabs.setCurrentWidget(ex)
        QTest.keyClick(ex, Qt.Key_5, Qt.ControlModifier)
        self.assertIs(w.tabs.currentWidget(), practice)
        self.assertEqual(w.width(),800)
        self.assertEqual(self.book.draft(self.lesson), self.d)
        self.assertEqual(self.db.total_changes, writes)
        self.assertFalse(self.db.execute("SELECT 1 FROM lm_release_eligible").fetchone())

    def test_private_conversation_from_explorer_and_cancel_parent_close(self):
        from PyQt5.QtCore import QUrl
        from PyQt5.QtTest import QTest
        from PyQt5.QtWidgets import QMessageBox
        w = Missions(self.db)
        self.addCleanup(w.hide)
        w.resize(800,560)
        w.show()
        w.activateWindow()
        QTest.qWait(30)
        changes = self.db.total_changes
        w.explorer.query.setText('15.4')
        w.explorer.search()
        self.assertIn('conversation:15.4',w.explorer.details.toHtml())
        w.explorer.details.anchorClicked.emit(QUrl('conversation:15.4'))
        dialog = w.dialogue
        self.assertEqual(dialog.session.start,'15.4')
        dialog.words.setText('PRIVATE')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            self.assertFalse(w.close())
        self.assertEqual(dialog.words.text(),'PRIVATE')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Discard):
            self.assertTrue(w.close())
        self.assertIsNone(w.dialogue)
        self.assertEqual(self.db.total_changes,changes)

    def test_preview_english_preference_and_one_up(self):
        self.publish()
        self.addCleanup(configure,None)
        configure(None,'en')
        settings = QSettings(str(self.copy.with_suffix('.ini')),QSettings.IniFormat)
        w = Missions(self.db,settings)
        self.addCleanup(w.close)
        w.tabs.setCurrentWidget(w.proof)
        p = w.proof
        self.assertTrue(p.english.isChecked())
        self.assertFalse(p.duplex.isEnabled())
        self.assertTrue(p.cut.isHidden() and p.duplex.isHidden())
        p.up.setCurrentIndex(2)
        self.assertTrue(p.duplex.isEnabled() and p.duplex.isChecked())
        self.assertFalse(p.cut.isChecked())
        p.cut.setChecked(True)
        self.assertTrue(p.duplex.isEnabled())
        self.assertTrue(p.duplex.isChecked())
        p.duplex.setChecked(False)
        p.english.setChecked(False)
        self.assertTrue(p.cut.isChecked())
        self.assertIn('1  4  7  10',p.sheet.itemText(0))
        p.duplex.setChecked(True)
        self.assertIn('1 front   /   1  5  9  –',p.sheet.itemText(0))
        self.assertIn('1 back   /   6  2  –  10',p.sheet.itemText(1))
        self.assertIn('long edge',p.help.text())
        p.up.setCurrentIndex(1)
        self.assertIn('short edge',p.help.text())
        p.up.setCurrentIndex(0)
        self.assertFalse(p.cut.isChecked() or p.cut.isEnabled())
        self.assertFalse(p.duplex.isChecked() or p.duplex.isEnabled())
        w2 = Missions(self.db,settings)
        self.addCleanup(w2.close)
        self.assertFalse(w2.proof.english.isChecked())

    def test_odd_pile_depth_and_image_presets(self):
        packet = self.book.frozen(self.publish())
        packet['steps'].extend(packet['steps'][:2])
        for up in (2,4):
            layout = plan(packet,'participant',up,True)
            self.assertEqual(len(layout.pages),13)
            self.assertEqual([n for pile in zip(*layout.sheets) for n in pile if n is not None],list(range(13)))
            self.assertIsNone(layout.sheets[-1][-1])
            with pymupdf.open(stream=render(layout),filetype='pdf') as doc:
                self.check_links(doc,layout)
        widths = []
        for preset in ('smallest','subcompact','compact','standard','high'):
            with pymupdf.open(stream=render(layout,quality=preset),filetype='pdf') as doc:
                widths.append(doc[0].get_images()[0][2])
        self.assertEqual(widths,sorted(set(widths)))

    def test_lesson_and_paper_preferences_reopen_per_copy(self):
        settings = QSettings(str(self.copy.with_suffix('.ini')),QSettings.IniFormat)
        _,later = self.book.create('Deuxième leçon',self.course)
        w = Missions(self.db,settings)
        self.addCleanup(w.close)
        w.lessons_box.setCurrentIndex(1)
        w.proof.up.setCurrentIndex(2)
        w.proof.paper.setCurrentIndex(1)
        w.proof.cut.setChecked(True)
        w.proof.duplex.setChecked(True)
        w.close()
        reopened = Missions(self.db,settings)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.lesson,later)
        self.assertTrue(reopened.proof.cut.isChecked())
        self.assertTrue(reopened.proof.duplex.isChecked())
        self.assertEqual(reopened.proof.up.currentData(),4)
        self.assertEqual(reopened.proof.paper.currentData(),'A4')

    def test_empty_oversize_reflow_and_exact_contents_header(self):
        packet = self.book.frozen(self.publish())
        with self.assertRaises(ValueError):
            plan(dict(packet,steps=[]),'participant')
        with self.assertRaises(ValueError):
            plan(packet,'participant',1,True)
        packet['steps'] *= 2
        packet['steps'][-1]['prompt'] = 'é'*1500
        layout = plan(packet,'participant',4)
        self.assertTrue(any(p.toc==2 for p in layout.pages))
        with pymupdf.open(stream=render(layout,'A4'),filetype='pdf') as doc:
            self.assertTrue(any(link['page']==1 and link['to'].x>0
                                for page in doc for link in page.get_links()))
            for page in doc:
                self.assertTrue(all(b[0]>=0 and b[2]<page.rect.width for b in page.get_text('blocks')))

    def test_cut_both_sides_then_stack_in_reading_order(self):
        for up in (2,4):
            for count in range(1,66):
                sides = list(duplex_sheets(count,up))
                self.assertEqual(len(sides), 2*((count+2*up-1)//(2*up)))
                pages = []
                for slot in range(up):
                    for front,back in zip(sides[::2],sides[1::2]):
                        # Turn the sheet over left to right before cutting each row.
                        reverse = [back[1],back[0]] if up==2 else [back[1],back[0],back[3],back[2]]
                        pages.extend([front[slot], reverse[slot]])
                self.assertEqual(pages[:count],list(range(count)))
                self.assertTrue(all(n is None for n in pages[count:]))
        packet = self.book.frozen(self.publish())
        with self.assertRaises(ValueError):
            plan(packet,'participant',1,False,duplex=True)
        for up in (2,4):
            self.assertEqual(plan(packet,'participant',up,duplex=True).sheets,plan(packet,'participant',up).sheets)

    def test_english_instructions_for_earlier_editions_and_custom_text(self):
        packet = self.book.frozen(self.publish())
        for step in packet['steps']:
            for item in step['items']:
                item.pop('kind',None)
        packet['steps'][3]['support'] = ('Choose a constraint and a plan. Put the result in the future. '
                                         'Move the condition to the end, then try without a cue.')
        packet['steps'][1]['support'] = 'Try « aider » first.'
        packet['steps'][2]['support'] = ''
        packet['steps'][2]['prompt'] = 'Un texte sans traduction.'
        packet['steps'][3]['items'].append(dict(role='prompt',kind='example',
            fr='Si je peux, je pars.',en='If I can, I go.'))
        original = digest(packet)
        with pymupdf.open(stream=render(plan(packet,'participant',english=True)),filetype='pdf') as doc:
            text = ' '.join(' '.join(page.get_text() for page in doc).split())
            for phrase in ('Try « aider » first.', 'Un texte sans traduction.', '« Si je peux… »',
                           'Si je peux, je pars.', 'Describe your plan.'):
                self.assertIn(phrase,text)
            for phrase in ('If I can, I go.', 'Dites votre projet.', 'Une voisine prépare'):
                self.assertNotIn(phrase,text)
        self.assertEqual(digest(packet),original)

    def test_all_layouts_all_roles_and_internal_destinations(self):
        packet = self.book.frozen(self.publish())
        packet['steps'][0]['notes'] = 'PRIVATE NOTE'
        for role in ROLES:
            for up,cut,duplex in ((1,False,False),(2,False,False),(4,False,False),(2,False,True),(4,False,True),
                                  (2,True,False),(4,True,False),(2,True,True),(4,True,True)):
                for en in (False,True):
                    with self.subTest(role=role,up=up,cut=cut,en=en,duplex=duplex):
                        layout = plan(packet,role,up,cut,en,duplex=duplex)
                        if cut and duplex:
                            self.assertEqual(layout.sheets,list(duplex_sheets(len(layout.pages),up)))
                        elif cut:
                            self.assertEqual([x for pile in zip(*layout.sheets) for x in pile if x is not None],
                                             list(range(len(layout.pages))))
                        else:
                            self.assertEqual(layout.sheets[0],[0])
                        if cut and not duplex and up==4 and not en and role=='participant':
                            self.assertEqual(layout.sheets[0],[0,3,6,9])
                        with pymupdf.open(stream=render(layout),filetype='pdf') as doc:
                            self.assertEqual(len(doc),len(layout.sheets))
                            self.assertEqual(doc.embfile_count(),0)
                            self.assertTrue(any(row[0]==2 for row in doc.get_toc()))
                            text = ' '.join(' '.join(page.get_text() for page in doc).split())
                            self.assertNotIn('INDEX',text)
                            self.assertFalse(any(title=='Index' for _,title,_ in doc.get_toc()))
                            self.assertNotIn('PRIVATE',text)
                            self.assertNotIn('source_json',text)
                            self.assertEqual('What would you like' in text,en)
                            self.assertEqual('Describe your plan.' in text,en)
                            self.assertEqual('Dites votre projet.' in text,not en)
                            self.assertEqual('How to use this packet' in text,en)
                            self.assertEqual('Sommaire' in text,not en)
                            self.assertEqual('Choisis une contrainte' in text,not en)
                            for phrase in ('« Je vais… »','« Si je peux… »'):
                                self.assertIn(phrase,text)
                            for phrase in ('Un passeport','une trousse'):
                                self.assertEqual(phrase in text,True)
                            self.assertNotIn('A passport',text)
                            self.assertEqual('« aider » and « assister »' in text,en)
                            self.assertEqual('30 %' in text,role!='participant')
                            self.assertEqual('Après la première proposition' in text,not en and role!='participant')
                            self.assertEqual('After the first proposal' in text,en and role!='participant')
                            self.assertEqual('puisse partir' in text,role=='animator')
                            self.assertEqual('quatre binômes' in text,not en and role=='animator')
                            self.assertEqual('Form four pairs' in text,en and role=='animator')
                            self.assertEqual('REPÈRE DE CORRECTION' in text,not en and role=='animator')
                            self.assertEqual('ANSWER KEY' in text,en and role=='animator')
                            if up>1:
                                flip = '/DuplexFlipLongEdge' if up==4 else '/DuplexFlipShortEdge'
                                self.assertEqual(doc.xref_get_key(doc.pdf_catalog(),'ViewerPreferences/Duplex')[1],
                                                 flip if duplex else '/Simplex')
                                if cut and duplex:
                                    edge = ('long edge' if up==4 else 'short edge') if en else (
                                        'bord long' if up==4 else 'bord court')
                                    self.assertIn(edge,text)
                            self.check_links(doc,layout)

    def check_links(self,doc,layout):
        locations = {}
        width = doc[0].rect.width/min(layout.up,2)
        height = doc[0].rect.height/(2 if layout.up==4 else 1)
        for sheet,slots in enumerate(layout.sheets):
            for slot,n in enumerate(slots):
                if n is not None:
                    locations[n] = (sheet,slot%2*width,slot//2*height)
        for page,slots in zip(doc,layout.sheets):
            expected = []
            for n in slots:
                if n is None:
                    continue
                p = layout.pages[n]
                if n==0:
                    expected.append(1)
                elif p.contents:
                    expected.extend([0,*[b[1] for b in p.blocks]])
                else:
                    expected.extend([p.toc,*[b[-1] for b in p.blocks if b[-1] is not None]])
            links = page.get_links()
            self.assertEqual(len(links),len(expected))
            for link,dest in zip(links,expected):
                number,x,y = locations[dest]
                self.assertEqual(link['kind'],pymupdf.LINK_GOTO)
                self.assertEqual(link['page'],number)
                self.assertAlmostEqual(link['to'].x,x,places=2)
                self.assertAlmostEqual(link['to'].y,y,places=2)
                self.assertTrue(page.rect.contains(link['from']))
