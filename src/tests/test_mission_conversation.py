"""Handbook task 07, using only a disposable Atlas fixture."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QMessageBox

from import_atlas import MIGRATIONS
from interface_language import configure
from mission_conversation import Conversation, LIMIT, SUFFIX
from mission_dialogue import Dialogue
from mission_scenes import conversations, Node, intent, FINISH, FREE, STARTS
from missions_text import missions
from tests.test_import_atlas import FILES


class ConversationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(MIGRATIONS[0].read_text())
        missions(self.db,FILES)
        self.script = conversations(self.db)
        self.changes = self.db.total_changes
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/('trial'+SUFFIX)

    def tearDown(self):
        self.assertEqual(self.changes,self.db.total_changes)

    def guide(self,s,index=0):
        self.assertTrue(s.change(intent=index))
        s.compose(guided=True)
        s.change(frame=0)
        s.compose(ending=0)
        s.advance()

    def test_plan_branch_and_restore_preserves_evidence(self):
        s = Conversation(self.script)
        for _ in range(3):
            self.guide(s)
        self.assertEqual(s.run.node,FINISH)
        self.assertEqual([d.answer(n) for n,d in s.turns()],
            ['Je compte partir.', 'En mai. Tu viens ?', 'Non, je vais comparer les prix.'])
        s.assess('confirmed','retry')
        s.record()
        original = s.run
        s.revise(2)
        self.assertFalse(s.change(intent=1))
        self.assertEqual(s.run.draft, original.answers[2])
        self.assertTrue(s.change(intent=1,discard=True))
        self.guide(s,1)
        self.assertEqual(s.mission,'15.4')
        self.assertEqual(s.node.prompt,'Et si tu restais ?')
        self.guide(s)
        self.guide(s)
        self.assertEqual(s.run.node,FINISH)
        self.assertEqual(s.run.outcome,'unjudged')
        s.assess('unresolved','used')
        s.record()
        s.restore()
        self.assertEqual(s.run,original)
        self.assertEqual([r.mission for r in s.results],['15.1','15.4'])
        self.assertEqual([r.outcome for r in s.results],['confirmed','unresolved'])
        with self.assertRaises(ValueError):
            s.record()

    def test_full_hotel_requires_an_alternative(self):
        for option,key in enumerate(('tomorrow','quiet',FREE)):
            s = Conversation(self.script,'hotel')
            self.guide(s)
            self.guide(s)
            self.assertEqual(s.node.key,'full')
            self.assertIn('complets',s.node.prompt)
            s.change(intent=option)
            s.advance()
            self.assertEqual(s.node.key,key)
            s.advance()
            self.assertEqual(s.run.node,FINISH)
            self.assertEqual(s.run.outcome,'unjudged')

    def test_all_routes_and_all_endings_terminate(self):
        reached = set()
        def walk(key,path):
            s = Conversation(self.script,key)
            for i in path:
                s.change(intent=i)
                s.advance()
            if s.run.node == FINISH:
                self.assertLessEqual(len(path),LIMIT+1)
                return
            reached.add(s.node.key)
            for i,choice in enumerate(s.node.choices):
                for j,frame in enumerate(choice.frames):
                    s.change(intent=i,frame=j,discard=True)
                    s.compose(guided=True)
                    for k,ending in enumerate(frame.endings):
                        s.compose(ending=k)
                        self.assertEqual(s.run.draft.answer(s.node),frame.stem+' '+ending)
                walk(key,path+[i])
        for key in STARTS:
            walk(key,[])
        self.assertEqual(reached,{n.key for n in self.script.nodes})

    def test_invalid_destinations_loops_and_unreachable_nodes(self):
        for target in ('missing', '15.1'):
            node = self.script.nodes[0]
            broken = replace(node,choices=(replace(node.choices[0],destination=target),))
            with self.assertRaises(ValueError):
                replace(self.script,nodes=(broken,*self.script.nodes[1:])).validate()
        orphan = replace(self.script.nodes[0],key='orphan')
        with self.assertRaises(ValueError):
            replace(self.script,nodes=(*self.script.nodes,orphan)).validate()
        with self.assertRaises(ValueError):
            replace(self.script,nodes=self.script.nodes[:-1]).validate()

    def test_six_turn_limit_and_private_restart(self):
        extra = tuple(Node(str(i),'hotel','Et ensuite ?',(
            intent('Suite','Next',str(i+1) if i<8 else FINISH,('Je vais',('partir.',))),))
            for i in range(9))
        nodes = tuple(replace(n,choices=n.choices+(intent('Autre','Other','0'),))
                      if n.key=='hotel' else n for n in self.script.nodes)
        s = Conversation(replace(self.script,nodes=nodes+extra),'hotel')
        s.change(intent=1)
        s.advance()
        for _ in range(LIMIT-1):
            self.guide(s)
        self.assertEqual(s.node.key,FREE)
        s.advance()
        s.record()
        s.restart()
        self.assertEqual(s.run.node,'hotel')
        self.assertEqual(len(s.results),1)
        s.restore()
        self.assertEqual(s.run.node,FINISH)

    def test_free_text_has_no_automatic_grade_and_help_cannot_be_hidden(self):
        s = Conversation(self.script,'15.4')
        s.compose(text='Je préfère attendre.')
        s.advance()
        s.compose(guided=True)
        s.compose(guided=False)
        s.advance()
        s.advance()
        self.assertEqual(s.run.aid,1)
        self.assertEqual(s.run.outcome,'unjudged')
        self.assertEqual(s.run.rating,'unjudged')
        s.assess('confirmed','retry')
        s.record()
        self.assertNotIn('attendre',str(s.results))
        self.assertEqual(s.results[0].aid,1)
        s.restart()
        for _ in range(3):
            s.advance()
        self.assertEqual(s.run.aid,0)

    def test_draft_and_path_round_trip_excludes_prompts(self):
        s = Conversation(self.script,'hotel')
        s.compose(text='Une chambre tranquille, merci.')
        s.advance()
        self.guide(s)
        s.revise(1)
        s.select('15.1')
        s.compose(text='Je vais au Pérou.')
        s.save(self.file)
        self.assertFalse(s.dirty)
        self.assertEqual(self.file.stat().st_mode & 0o077,0)
        raw = self.file.read_text()
        for n in self.script.nodes:
            self.assertNotIn(n.prompt,raw)
        restored = Conversation.load(self.script,self.file)
        self.assertEqual(s.paths,restored.paths)
        self.assertEqual(restored.run.draft.text,'Je vais au Pérou.')
        restored.select('hotel')
        restored.restore()
        self.assertEqual(restored.run.node,'full')
        for change in ({'node':'finish'}, {'answers':[{'intent':400}]}, {'draft':{'frame':301}},
                       {'draft':{'guided':True,'frame':0,'aid':0}}):
            data = json.loads(raw)
            data['paths']['hotel'][0].update(change)
            self.file.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                Conversation.load(self.script,self.file)

    def test_reject_broken_import_and_changed_script(self):
        s = Conversation(self.script)
        s.save(self.file)
        nodes = (replace(self.script.nodes[0],prompt='Bonjour'),*self.script.nodes[1:])
        with self.assertRaises(ValueError):
            Conversation.load(replace(self.script,nodes=nodes),self.file)
        self.db.execute("UPDATE lm_turn SET next_json='[]' WHERE position=1")
        self.changes = self.db.total_changes
        with self.assertRaises(ValueError):
            conversations(self.db)

    def window(self,start='hotel',lang='en'):
        configure(None,lang)
        self.addCleanup(configure,None)
        d = Dialogue(self.script,start,Mock())
        self.addCleanup(d.hide)
        d.resize(800,560)
        d.show()
        d.activateWindow()
        QTest.qWait(20)
        return d

    def test_frame_swap_filters_completions_and_asks_first(self):
        d = self.window()
        d.next.click()
        d.cues.click()
        self.assertFalse(d.next.isEnabled())
        d.frame.setCurrentIndex(0)
        d.ending.setCurrentIndex(1)
        words = d.ending.currentText()
        d.frame.setCurrentIndex(1)
        self.assertEqual(d.ending.currentText(),words)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.No) as ask:
            d.frame.setCurrentIndex(2)
            ask.assert_called_once()
        self.assertEqual(d.frame.currentIndex(),1)
        self.assertEqual(d.ending.currentText(),words)
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes):
            d.frame.setCurrentIndex(2)
        self.assertEqual(d.frame.currentIndex(),2)
        self.assertEqual(d.ending.currentIndex(),-1)
        self.assertFalse(d.next.isEnabled())
        self.assertNotIn(words,[d.ending.itemText(i) for i in range(d.ending.count())])

    def test_speaker_sees_only_active_prompt_and_own_answers(self):
        for lang in ('fr','en'):
            d = self.window(lang=lang)
            self.assertEqual(d.width(),800)
            def shown():
                return ' '.join(w.text() for w in d.findChildren(QLabel) if w.isVisible())
            self.assertNotIn('complets',shown())
            d.hear.click()
            d.speak.assert_called_once_with(d.prompt.text())
            d.next.click()
            self.assertNotIn('complets',shown())
            d.next.click()
            self.assertIn('complets',shown())
            self.assertNotIn('à midi',shown())
            d.intent.setCurrentIndex(2)
            self.assertFalse(d.cues.isVisible())
            d.next.click()
            self.assertEqual(d.session.run.node,FREE)
            d.next.click()
            self.assertTrue(d.record.isEnabled())
            d.outcome.setCurrentIndex(1)
            d.rating.setCurrentIndex(2)
            d.record.click()
            self.assertEqual(d.session.results[0].outcome,'confirmed')
            self.assertEqual(d.session.results[0].rating,'retry')
            self.assertEqual(d.session.results[0].aid,0)
            d.hide()

    def test_explicit_exit_save_cancel_and_discard(self):
        d = self.window()
        d.words.setText('PRIVATE')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel):
            self.assertFalse(d.close())
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Save), \
                patch('mission_dialogue.QFileDialog.getSaveFileName',return_value=(str(self.file),'')):
            self.assertTrue(d.close())
        self.assertNotIn('PRIVATE',str(d.session.paths))
        self.assertEqual(Conversation.load(self.script,self.file).run.draft.text,'PRIVATE')
        d = self.window()
        d.words.setText('DISCARD')
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Discard):
            self.assertTrue(d.close())
        self.assertNotIn('DISCARD',str(d.session.paths))
        self.assertNotIn('DISCARD',self.file.read_text())

    def test_back_to_missions_during_a_turn_and_after_review(self):
        for lang in ('en','fr'):
            d = self.window('15.1',lang)
            self.assertTrue(d.back.isVisible())
            self.assertEqual(d.back.text(), 'Back to Missions' if lang=='en' else 'Retour à Missions')
            self.assertEqual(d.width(),800)
            d.words.setFocus()
            d.words.setText('Je pars demain.')
            with patch.object(QMessageBox,'question',return_value=QMessageBox.Cancel) as ask:
                QTest.keyClick(d.words,Qt.Key_W,Qt.ControlModifier)
                ask.assert_called_once()
            self.assertTrue(d.isVisible())
            self.assertEqual(d.words.text(),'Je pars demain.')
            for _ in range(3):
                d.next.click()
            self.assertTrue(d.review.isVisible())
            d.record.click()
            self.assertTrue(d.back.isVisible() and d.back.isEnabled())
            with patch.object(QMessageBox,'question',return_value=QMessageBox.Discard):
                QTest.mouseClick(d.back,Qt.LeftButton)
            self.assertFalse(d.isVisible())
            self.assertFalse(d.session.results)
            self.assertNotIn('Je pars demain.',str(d.session.paths))
            fresh = self.window(lang=lang)
            QTest.keyClick(fresh,Qt.Key_Escape)
            self.assertFalse(fresh.isVisible())
