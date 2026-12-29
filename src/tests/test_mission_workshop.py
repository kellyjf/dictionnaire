"""Handbook task 06. Real mirror schema, authored evidence and offscreen interaction."""
from contextlib import closing
from dataclasses import replace
import os
import sqlite3
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from import_atlas import MIGRATIONS
from interface_language import configure
from mission_binding import Workshop, check_binding, clause, load_uses
from mission_workshop import ConnectorWorkshop
from missions_source import catalog, mirror, MIRRORS
from tests.test_import_atlas import SOURCE


INFINITIVE = """
INSERT INTO atlas_construction VALUES ('con-008','infinitive','Condition',NULL,NULL,'{}');
INSERT INTO atlas_slot VALUES ('con-008','m',1,'Principale',NULL,NULL),
 ('con-008','c',2,'Connecteur',NULL,NULL),('con-008','i',3,'Condition',NULL,'infinitive');
INSERT INTO atlas_slot_order VALUES ('con-008',1,1,'m'),('con-008',1,2,'c'),('con-008',1,3,'i'),
 ('con-008',2,1,'c'),('con-008',2,2,'i'),('con-008',2,3,'m');
INSERT INTO atlas_context VALUES ('ctx-use-0089','fam-007','con-008',3,'À condition de','Provided');
INSERT INTO atlas_sense VALUES ('sen-0085','fam-007','À condition de','','','other','needs_review','{}');
INSERT INTO atlas_use VALUES ('use-0089','sen-0085','con-008','ctx-use-0089',1,NULL,NULL,'Provided','needs_review','{}');
INSERT INTO atlas_restriction VALUES ('use-0089',1,'i','infinitive','inapplicable',NULL,'{}');
"""
SI, QUE, DE = 'use-0088', 'use-0090', 'use-0089'


class WorkshopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(MIGRATIONS[0].read_text())
        with closing(sqlite3.connect(':memory:')) as source:
            source.executescript(SOURCE + INFINITIVE)
            source.row_factory = sqlite3.Row
            catalog(self.db, {n: mirror(source, self.db, n) for n in MIRRORS})
        self.uses = load_uses(self.db)
        self.session = Workshop(self.uses)
        self.draft = self.session.current
        self.slots = {'m': self.draft.main, 's': self.draft.condition}

    def test_con_004_order_variants_and_evidence(self):
        use = self.uses[SI]
        self.assertEqual(use.orders, {1: ('m','c','s'), 2: ('c','s','m')})
        self.db.close()  # check_binding is independent of the connection and UI.
        for n in (1,2):
            check = check_binding(use,n,self.slots)
            self.assertEqual(check.status,'compatible')
            self.assertEqual(set(check.slots), {'m','c','s'})
            self.assertTrue(all(x.reason and SI in x.source_ids for x in check.slots.values()))
            self.assertIn('use-0088/1',check.slots['s'].source_ids)
        self.assertEqual(check_binding(use,3,self.slots).status,'needs_change')
        split = replace(use,orders={1: ('c','m','s')})
        self.assertEqual(check_binding(split,1,self.slots).slots['c'].reason,'order')
        self.assertEqual(check_binding(use,2,{'m': self.draft.main}).status,'unknown')
        self.assertEqual(check_binding(use,2,dict(self.slots, s=self.draft.main)).status,'needs_change')

    def test_only_imported_orders_are_available(self):
        self.db.execute("DELETE FROM lm_atlas_slot_order WHERE construction_id='con-004' AND variant=1")
        s = Workshop(load_uses(self.db))
        self.assertFalse(s.swap())
        self.assertEqual(s.current, self.draft)
        self.assertEqual(s.history, [])

    def test_peux_puisse_preview_accept_undo_twice(self):
        s = self.session
        s.start('tu réserveras','je peux partir')
        original = s.current
        self.assertEqual(s.current.sentence(self.uses[SI]),'Si je peux partir, tu réserveras.')
        self.assertTrue(s.swap())
        moved = s.current
        self.assertEqual(moved.sentence(self.uses[SI]),'Tu réserveras si je peux partir.')
        result = moved.check(self.uses[QUE])
        self.assertEqual(result.status,'needs_change')
        self.assertEqual(result.slots['s'].reason,'mood')
        self.assertEqual(result.replacement.surface,'je puisse partir')
        self.assertFalse(s.accept(s.preview(QUE)))
        self.assertFalse(s.accept(s.preview(QUE, 'pourrais')))
        self.assertFalse(s.assisted)
        proposed = s.preview(QUE, reveal=True)
        self.assertTrue(s.assisted)
        self.assertEqual(s.current,moved)
        self.assertTrue(s.accept(proposed))
        self.assertEqual(s.current.sentence(self.uses[QUE]),'Tu réserveras à condition que je puisse partir.')
        self.assertEqual(s.current.check(self.uses[SI]).replacement, original.condition)
        self.assertEqual(s.original,original)
        s.undo()
        self.assertEqual(s.current,moved)
        s.undo()
        self.assertEqual(s.current,original)
        self.assertTrue(s.assisted)

    def test_apostrophes_and_written_forms(self):
        s = self.session
        for condition in ("j'ai assez d'argent", "j’ai assez d’argent"):
            s.start('Tu partiras',condition)
            self.assertTrue(s.accept(s.preview(QUE, 'aie')))
            self.assertEqual(s.current.sentence(self.uses[QUE]), 'À condition que j’aie assez d’argent, tu partiras.')
            self.assertTrue(s.accept(s.preview(SI, 'ai')))
            s.start('je partirai',condition)
            draft = s.preview(DE,'avoir')
            self.assertTrue(s.accept(draft, same_subject=True))
            self.assertEqual(draft.sentence(self.uses[DE]), 'À condition d’avoir assez d’argent, je partirai.')
            self.assertFalse(s.assisted)

    def test_subject_and_type_still_matter_without_a_mood(self):
        s = self.session
        result = s.current.check(self.uses[DE])
        self.assertEqual(result.slots['i'].reason,'type')
        self.assertEqual(result.replacement.surface,'pouvoir partir')
        draft = s.preview(DE, 'pouvoir')
        self.assertFalse(s.accept(draft))
        self.assertTrue(s.accept(draft, same_subject=True))
        self.assertEqual(s.current.sentence(self.uses[DE]),'À condition de pouvoir partir, je réserverai.')
        self.assertFalse(s.accept(s.preview(QUE, 'puisse')))
        s.start('nous réserverons','je peux partir')
        mismatch = s.current.check(self.uses[DE])
        self.assertEqual(mismatch.slots['i'].reason,'subject')
        self.assertIsNone(mismatch.replacement)
        s.start('on verra','je peux partir')
        self.assertEqual(s.current.check(self.uses[DE]).status,'unknown')

    def test_uncertain_advice_and_required_constraints(self):
        use = self.uses[QUE]
        rule, = use.restrictions
        typical = replace(use, restrictions=(replace(rule,force='typical'),))
        self.assertEqual(check_binding(typical,1,self.slots).status, 'advisory')
        self.assertEqual(self.draft.check(replace(use,restrictions=())).status,'unknown')
        self.assertEqual(self.draft.check(replace(use,sense='sen-other')).replacement,None)
        changed = replace(self.draft, main=replace(self.draft.main,tense='past'))
        self.assertEqual(changed.check(use).slots['m'].reason,'future')
        self.assertIsNone(changed.check(use).replacement)
        past = replace(self.draft,main=clause('result','tu réserveras'),condition=replace(self.draft.condition,tense='past'))
        self.assertEqual(past.check(use).slots['s'].reason,'present')
        unknown = replace(self.draft,main=clause('result','On verra'))
        self.assertEqual(unknown.check(use).status,'needs_change')
        self.assertIsNone(unknown.check(use).replacement)

    def test_free_words_are_private_ungraded_and_reversible(self):
        changes = self.db.total_changes
        s = self.session
        s.edit(s.current.main,clause('condition',"il neige demain"))
        self.assertEqual(s.current.sentence(self.uses[SI]),'S’il neige demain, je réserverai.')
        unknown = s.current.check(self.uses[QUE])
        self.assertEqual(unknown.status,'unknown')
        self.assertIsNone(unknown.replacement)
        candidate = s.preview(QUE)
        self.assertFalse(s.accept(candidate))
        self.assertTrue(s.accept(candidate,ungraded=True))
        self.assertEqual(s.current.condition.surface,'il neige demain')
        self.assertEqual(s.current.check(self.uses[QUE]).status,'unknown')
        s.undo()
        s.undo()
        self.assertEqual(s.current,self.draft)
        self.assertEqual(self.db.total_changes,changes)

    def test_pending_and_rejected_records(self):
        self.assertEqual(self.uses[QUE].review,'needs_review')
        self.db.execute("UPDATE lm_resource SET state='rejected' WHERE source_key=?", (QUE,))
        self.db.execute("UPDATE lm_resource SET retired=1 WHERE source_key=?", (DE,))
        self.assertEqual(list(load_uses(self.db)),[SI])
        self.assertFalse(self.db.execute('SELECT * FROM lm_release_eligible').fetchall())

    def window(self, lang='en'):
        configure(None,lang)
        self.addCleanup(configure,None)
        w = ConnectorWorkshop(self.db,Mock())
        self.addCleanup(w.close)
        w.resize(765,420)
        w.show()
        w.activateWindow()
        QTest.qWait(30)
        return w

    def test_keyboard_only_move_try_confirm_listen_and_undo(self):
        w = self.window()
        w.example.setCurrentIndex(2)
        QTest.keyClick(w,Qt.Key_Down,Qt.AltModifier)
        self.assertFalse(w.session.current.first)
        QTest.keyClick(w,Qt.Key_2,Qt.AltModifier)
        self.assertEqual(w.selected,QUE)
        self.assertNotIn('puisse',w.reading.text()+w.feedback.text()+w.board.accessibleName())
        QTest.keyClick(w,Qt.Key_T,Qt.AltModifier)
        self.assertTrue(w.answer.hasFocus())
        QTest.keyClicks(w.answer,'puisse')
        QTest.keyClick(w.answer,Qt.Key_Return)
        self.assertIn('puisse',w.reading.text())
        self.assertFalse(w.session.assisted)
        QTest.keyClick(w,Qt.Key_Return,Qt.ControlModifier)
        self.assertEqual(w.session.current.use_id,QUE)
        QTest.keyClick(w,Qt.Key_L,Qt.ControlModifier)
        w.speak.assert_called_once_with('Tu réserveras à condition que je puisse partir.')
        for expected in (False, True):
            QTest.keyClick(w,Qt.Key_Z,Qt.ControlModifier)
            self.assertEqual(w.session.current.use_id,SI)
            self.assertEqual(w.session.current.first,expected)

    def test_pointer_move_inspect_cancel_and_subject_confirmation(self):
        w = self.window('fr')
        w.example.setCurrentIndex(2)
        board = w.board
        QTest.mousePress(board,Qt.LeftButton,pos=QPoint(50,40))
        QTest.mouseRelease(board,Qt.LeftButton,pos=QPoint(board.width()-40,40))
        before = w.session.current
        self.assertFalse(before.first)
        w.choices[QUE].setFocus(Qt.TabFocusReason)
        self.assertIn('subjonctif', w.choices[QUE].accessibleDescription())
        w.choices[QUE].click()
        w.convert.trigger()
        self.assertIn('puisse',w.reading.text())
        w.cancel.click()
        self.assertEqual(w.session.current,before)
        self.assertTrue(w.session.assisted)
        w.example.setCurrentIndex(0)
        w.choices[DE].click()
        self.assertTrue(w.verify.isEnabled())
        self.assertTrue(w.convert.isEnabled())
        w.convert.trigger()
        self.assertIn('même personne', w.feedback.text())
        self.assertEqual(w.apply.text(), 'Oui, accepter')
        w.apply.click()
        self.assertEqual(w.session.current.use_id, DE)
        self.assertIn('pouvoir partir', w.reading.text())
        with patch('mission_workshop.QMessageBox.information') as show:
            w.why.click()
        self.assertIn('use-0089/1', show.call_args.args[2])

    def test_drag_preview_drop_and_cancel_do_not_change_binding(self):
        from PyQt5.QtCore import QMimeData
        from mission_board import MIME
        w = self.window()
        w.example.setCurrentIndex(2)
        original = w.session.current
        event = Mock()
        event.source.return_value = w.choices[QUE]
        mime = QMimeData()
        mime.setData(MIME, QUE.encode())
        event.mimeData.return_value = mime
        w.board.dragEnterEvent(event)
        self.assertTrue(w.board.mismatch)
        self.assertEqual(w.board.required, 'subjunctive')
        self.assertNotIn('puisse', w.board.accessibleName())
        w.board.dragLeaveEvent(event)
        self.assertFalse(w.board.mismatch)
        w.board.dragEnterEvent(event)
        w.board.dropEvent(event)
        self.assertEqual(w.selected,QUE)
        QTest.keyClick(w,Qt.Key_C,Qt.AltModifier)
        self.assertIn('puisse',w.reading.text())
        QTest.keyClick(w,Qt.Key_Escape)
        self.assertIsNone(w.selected)
        self.assertEqual(w.session.current,original)
        self.assertFalse(w.session.history)

    def test_free_text_never_offers_a_conversion(self):
        w = self.window()
        w.session.edit(self.draft.main,clause('condition','tu flânes'))
        w.choose(QUE)
        self.assertTrue(w.choices[QUE].isEnabled())
        self.assertFalse(w.convert.isVisible())
        self.assertFalse(w.board.condition.error.isVisible())
        self.assertFalse(w.answer.isVisible())
        self.assertFalse(w.hints.isVisible())
        self.assertTrue(w.apply.isVisible())
        w.apply.click()
        self.assertEqual(w.session.current.condition.surface, 'tu flânes')
        self.assertEqual(w.session.current.check(self.uses[QUE]).status, 'unknown')

    def test_editable_error_and_typed_words_follow_the_moving_block(self):
        w = self.window()
        w.example.setCurrentIndex(2)
        original = w.session.current
        w.change.menu().actions()[1].trigger()
        block = w.board.condition
        self.assertTrue(block.error.isVisible())
        self.assertFalse(w.board.result.error.isVisible())
        self.assertTrue(w.answer.hasFocus())
        self.assertEqual(w.answer.selectedText(), 'je peux partir')
        self.assertTrue(w.hints.isVisible())
        self.assertFalse(w.apply.isVisible())
        for control in (block.error, w.answer, w.hints, w.verify):
            self.assertIs(control.parent(), block)
        w.answer.setText('je pourrais partir')
        w.verify.click()
        self.assertTrue(block.error.isVisible())
        self.assertFalse(w.apply.isVisible())
        w.answer.setText('je puisse partir')
        old_x = block.x()
        QTest.mousePress(block.title, Qt.LeftButton)
        end = block.title.mapFrom(w.board, QPoint(w.board.width()-20, 40))
        QTest.mouseRelease(block.title, Qt.LeftButton, pos=end)
        self.assertGreater(block.x(), old_x)
        self.assertEqual(w.answer.text(), 'je puisse partir')
        QTest.keyClick(w.answer, Qt.Key_Return)
        self.assertFalse(block.error.isVisible())
        self.assertFalse(w.answer.isVisible())
        self.assertTrue(w.apply.isVisible())
        self.assertFalse(w.session.assisted)
        self.assertEqual(w.session.current.use_id, SI)
        w.apply.click()
        self.assertEqual(w.reading.text(), 'Tu réserveras à condition que je puisse partir.')
        w.undo.click()
        w.undo.click()
        self.assertEqual(w.session.current, original)

    def test_hint_does_not_reveal_or_replace_the_attempt(self):
        w = self.window('fr')
        w.example.setCurrentIndex(3)
        w.choices[QUE].click()
        w.answer.setText('j’a')
        hint, answer = w.hints.menu().actions()
        hint.trigger()
        self.assertTrue(w.session.assisted)
        self.assertIn('j’____ assez', w.feedback.text())
        self.assertNotIn('aie', w.feedback.text() + w.reading.text())
        self.assertEqual(w.answer.text(), 'j’a')
        self.assertIsNone(w.proposal)
        answer.trigger()
        self.assertIn('j’aie assez', w.reading.text())
        self.assertFalse(w.board.condition.error.isVisible())
        self.assertEqual(w.session.current.use_id, SI)
        w.cancel.click()
        self.assertIn('j’ai assez', w.reading.text())
        self.assertFalse(w.answer.isVisible())

    def test_only_the_verified_error_gets_an_editor_even_after_a_manual_edit(self):
        w = self.window()
        w.session.edit(replace(self.draft.main, surface='je réservais', tense='past'),
                       self.draft.condition)
        w.refresh()
        self.assertFalse(w.board.condition.error.isVisible())
        self.assertTrue(w.board.result.error.isVisible())
        self.assertEqual(w.result.text(), 'je réservais')
        self.assertFalse(w.convert.isVisible())
        w.result_hints.menu().actions()[0].trigger()
        self.assertIn('future', w.feedback.text())
        w.result.setText('je réserverai')
        w.verify_result.click()
        self.assertTrue(w.apply.isVisible())
        w.apply.click()
        self.assertEqual(w.session.current, self.draft)
        w.undo.click()
        self.assertEqual(w.result.text(), 'je réservais')
        self.assertTrue(w.result.isVisible())

    def test_infinitive_check_and_advice_do_not_give_away_a_completion(self):
        w = self.window()
        w.choose(DE)
        self.assertTrue(w.convert.isEnabled())
        self.assertTrue(w.verify.isEnabled())
        self.assertFalse(w.apply.isEnabled())
        w.hints.menu().actions()[0].trigger()
        self.assertNotIn('pouvoir', w.feedback.text())
        w.answer.setText('pouvoir partir')
        QTest.keyClick(w.answer, Qt.Key_Return)
        self.assertIn('pouvoir partir', w.reading.text())
        self.assertEqual(w.session.current, self.draft)
        self.assertIn('same person', w.feedback.text())
        self.assertTrue(w.apply.isEnabled())
        w.cancel.click()
        self.assertEqual(w.session.current, self.draft)
        use = w.session.uses[QUE]
        rule, = use.restrictions
        w.session.uses[QUE] = replace(use, restrictions=(replace(rule, force='typical'),))
        w.choose(QUE)
        self.assertIn('guidance', w.feedback.text())
        self.assertFalse(w.board.condition.error.isVisible())
        self.assertFalse(w.answer.isVisible())

    def test_infinitive_typing_both_examples_and_both_orders(self):
        w = self.window()
        for index, answer in enumerate(('Pouvoir.', 'Avoir assez d’argent !')):
            w.example.setCurrentIndex(index)
            for first in (True, False):
                w.move_condition(first)
                w.choose(DE)
                w.answer.setText(answer)
                w.verify.click()
                self.assertTrue(w.apply.isEnabled())
                self.assertIn('same person', w.feedback.text())
                w.apply.click()
                self.assertEqual(w.session.current.use_id, DE)
                self.assertEqual(w.session.current.first, first)
                self.assertFalse(w.session.assisted)
                w.undo.click()

    def test_dictated_sentence_must_keep_the_result_and_connector(self):
        w = self.window()
        w.choose(DE)
        for incorrect in ('à condition de pouvoir partir je partirai',
                          'si je peux partir je réserverai'):
            w.answer.setText(incorrect)
            w.verify.click()
            self.assertIsNone(w.proposal)
        w.answer.setText('À condition de pouvoir partir   je réserverai.')
        w.verify.click()
        self.assertEqual(w.proposal.condition.surface, 'pouvoir partir')
        self.assertFalse(w.session.assisted)
        self.assertEqual(w.session.current, self.draft)

    def test_distinct_subjects_still_block_the_infinitive(self):
        w = self.window()
        w.session.start('nous réserverons', 'je peux partir')
        w.choose(DE)
        self.assertIn('Different subjects', w.feedback.text())
        self.assertFalse(w.convert.isVisible())
        w.answer.setText('pouvoir partir')
        w.verify.click()
        self.assertFalse(w.apply.isEnabled())
        self.assertEqual(w.session.current.use_id, SI)
        self.assertFalse(w.record.isVisible())

    def test_spoken_attempt_keeps_completion_hidden_and_leaves_editor_untouched(self):
        w = self.window()
        changes = self.db.total_changes
        w.choose(DE)
        w.answer.setText('pou')
        QTest.keyClick(w.answer, Qt.Key_R, Qt.AltModifier)
        d = w.recorder
        self.assertIsNotNone(d)
        self.assertEqual(d.phrase.text(), 'À condition de …, je réserverai.')
        self.assertIsNone(d.mic)
        d.close()
        self.assertFalse(w.session.assisted)
        self.assertIsNone(w.recorder)
        w.record.click()
        w.recorder.model.click()
        w.speak.assert_called_once_with('À condition de pouvoir partir, je réserverai.')
        w.recorder.close()
        self.assertTrue(w.session.assisted)
        self.assertEqual(w.answer.text(), 'pou')
        self.assertIsNone(w.proposal)
        self.assertEqual(w.session.current, self.draft)
        self.assertEqual(self.db.total_changes, changes)

    def test_spoken_model_uses_pending_word_order_and_elision(self):
        w = self.window('fr')
        w.example.setCurrentIndex(1)
        w.swap.click()
        w.choose(DE)
        w.answer.setText('avoir')
        w.verify.click()
        w.record.click()
        sentence = 'Je partirai à condition d’avoir assez d’argent.'
        self.assertEqual(w.recorder.phrase.text(), sentence)
        w.recorder.model.click()
        w.speak.assert_called_once_with(sentence)
        w.recorder.close()
        self.assertFalse(w.session.assisted)
        self.assertEqual(w.session.current.use_id, SI)
        self.assertTrue(w.apply.isEnabled())

    def test_audible_contrast_only_after_reveal_and_independent_exercises(self):
        w = self.window()
        w.example.setCurrentIndex(2)
        original = w.session.current
        w.choose(QUE)
        self.assertFalse(w.compare.isVisible())
        w.convert.trigger()
        self.assertTrue(w.compare.isVisible())
        w.compare.click()
        w.speak.assert_called_once_with('peux', then='puisse')
        w.apply.click()
        w.example.setCurrentIndex(3)
        self.assertFalse(w.session.assisted)
        w.choose(QUE)
        w.convert.trigger()
        w.compare.click()
        w.speak.assert_called_with('ai', then='aie')
        w.example.setCurrentIndex(2)
        self.assertEqual(w.session.current.use_id,QUE)
        w.undo.click()
        self.assertEqual(w.session.current,original)

    def test_same_subject_blocks_only_the_paired_form_in_both_orders(self):
        s = self.session
        for first in (True,False):
            self.assertEqual(s.current.first,first)
            check = s.current.check(self.uses[QUE])
            self.assertEqual(check.status,'blocked')
            self.assertEqual(check.alternative,'à condition de')
            self.assertIsNone(check.replacement)
            self.assertIsNone(s.try_phrases(QUE,condition='je puisse partir'))
            self.assertFalse(s.accept(s.preview(QUE,reveal=True),ungraded=True))
            self.assertEqual(s.current.check(self.uses[DE]).replacement.surface,'pouvoir partir')
            s.swap()
        for main, other in [('Je rentre','J’ai fini'),('Tu viens','tu as le temps'),
                            ('Nous restons','nous pouvons entrer'),('Vous allez sortir',"vous avez l'heure")]:
            s.start(main,other)
            self.assertEqual(s.current.check(self.uses[QUE]).status,'blocked')
            self.assertEqual(s.current.check(self.uses[SI]).status,'unknown')
        s.start('elle attend','elle vient')
        self.assertEqual(s.current.check(self.uses[QUE]).status,'unknown')

    def test_blocked_choice_explains_without_replacing_the_draft(self):
        w = self.window()
        btn = w.choices[QUE]
        self.assertFalse(btn.isEnabled())
        self.assertFalse(btn.command.isEnabled())
        self.assertIn('à condition de',btn.toolTip())
        self.assertIn('Same subject',btn.command.text())
        btn.inspect.emit(QUE)
        self.assertIn('same subject',w.feedback.text())
        self.assertFalse(w.board.condition.error.isVisible())
        btn.click()
        w.choose(QUE)
        QTest.keyClick(w,Qt.Key_2,Qt.AltModifier)
        self.assertIsNone(w.selected)
        self.assertEqual(w.session.current,self.draft)
        w.example.setCurrentIndex(2)
        self.assertTrue(btn.isEnabled() and btn.command.isEnabled())
        btn.click()
        w.convert.trigger()
        w.apply.click()
        before = w.session.current
        self.assertEqual(before.use_id,QUE)
        w.session.edit(self.draft.main, self.draft.condition)
        w.dismiss()
        self.assertEqual(w.session.current.use_id,SI)
        self.assertFalse(btn.isEnabled())
        w.undo.click()
        self.assertEqual(w.session.current,before)
        self.assertTrue(btn.isEnabled())
