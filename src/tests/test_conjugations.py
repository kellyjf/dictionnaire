"""Conjugations on disposable libraries. The download tests never contact a service."""
import json
import os
import sqlite3
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import QPoint, Qt, QUrl
from PyQt5.QtGui import QTextDocument
from PyQt5.QtTest import QTest

import conjugations as verbs
from gui import QApplication, Dictionary
from interface_language import configure
from storage import initialize_schema


def sample(verb, present, past, aux='avoir'):
    return verbs.Table(verb, 1, aux, {
        'Indicatif': {'Présent': {'je': present, 'il': present},
                      'Passé composé': {'je': 'ai ' + past, 'ils': 'ont ' + past}},
        'Subjonctif': {'Présent': {'je': present, 'il': present}},
        'Impératif': {'Présent': {'tu': present}},
        'Participe': {'Passé': {'masculin singulier': past, 'masculin pluriel': past + 's'}},
        'Infinitif': {'Présent': {'': verb}, 'Passé': {'': 'avoir ' + past}},
        'Tournure de phrase': {'Futur proche': {'je': 'vais ' + verb}},
    })


APPELER = sample('appeler', 'appelle', 'appelé')
ETRE = verbs.Table('être', 3, 'avoir', {
    'Indicatif': {'Présent': {'je': 'suis', 'ils': 'sont'}},
    'Infinitif': {'Présent': {'': 'être'}},
})


class Tables(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)

    def test_same_base_for_both_spellings_but_keep_accents(self):
        self.assertIsNone(verbs.cached(self.db, 'appeler'))
        verbs.store(self.db, [APPELER, sample('pécher', 'pèche', 'péché')])
        before = self.db.total_changes
        verbs.store(self.db, [APPELER])
        self.assertEqual(self.db.total_changes, before)
        self.assertEqual(verbs.cached(self.db, "S'appeler"), APPELER)
        self.assertIsNone(verbs.cached(self.db, 'pêcher'))
        self.assertEqual(verbs.base('s’en prendre'), 'prendre')
        self.assertEqual(verbs.base('s’enfuir'), 'enfuir')
        self.assertEqual(verbs.slug('écœurer'), 'ecoeurer')
        self.db.execute("UPDATE conjugaisons SET formes=x'00' WHERE lemme='appeler'")
        self.assertIsNone(verbs.cached(self.db, 'appeler'))

    def test_bulk_save_rolls_back_partial_changes(self):
        verbs.store(self.db, [ETRE])
        with self.assertRaises(TypeError):
            verbs.store(self.db, [APPELER, object()])
        self.assertEqual(verbs.cached(self.db, 'être'), ETRE)
        self.assertIsNone(verbs.cached(self.db, 'appeler'))
        self.assertFalse(self.db.in_transaction)

    def test_preload_keeps_the_whole_catalog_and_fills_gaps(self):
        initialize_schema(self.db)
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('drifter','test',0);
            INSERT INTO lexemes VALUES (1,'drifter','drifter','verbe',NULL);
            INSERT INTO frequencies VALUES(1,'drifter',1,0,1);
        """)
        with patch('builtins.print') as log:
            verbs.preload(self.db, {'parler': sample('parler', 'parle', 'parlé'), 'être': ETRE})
        self.assertIn('Top: 1/1', log.call_args.args[0])
        self.assertEqual(verbs.cached(self.db, 'être'), ETRE)
        self.assertEqual(verbs.cached(self.db, 'drifter').model, 'parler')
        self.assertEqual(self.db.execute('SELECT count(*) FROM lexemes').fetchone(), (1,))

    def test_validates_source_before_caching_and_checks_spelling(self):
        def form(tense, person, text):
            return {'nom': tense, 'formes': [{'pronom': person, 'valeur': text, 'texte': text}]}
        record = {'verbe': 'pécher', 'licence': 'CC0-1.0', 'groupe': 1, 'impersonnel': False,
                  'modes': [{'mode': 'Infinitif', 'temps': [form('Présent', None, 'pécher')]}]}
        payload = dict(lettre='p', licence='CC0-1.0', version='test', nombre_verbes=1, verbes=[record])
        entry, = verbs.read_letter(json.dumps(payload), 'p')
        self.assertEqual(entry.verb, 'pécher')
        self.assertEqual(entry.version, 'test')
        with patch('conjugations.download', return_value=json.dumps(record)):
            self.assertIsNone(verbs.fetch('pêcher'))
        with self.assertRaises(ValueError):
            verbs.read_letter(json.dumps(payload), 't')
        record['modes'][0]['temps'][0]['formes'][0]['valeur'] = 'pêcher'
        with self.assertRaises(ValueError):
            verbs.parse(record)

    def test_labeled_fallback_with_stem_changes(self):
        tables = {'céder': sample('céder', 'cède', 'cédé'), 'parler': sample('parler', 'parle', 'parlé'),
                  'finir': sample('finir', 'finis', 'fini')}
        for verb, group, expect, pp in [('drifter', '1er', 'drifte', 'drifté'),
                                        ('jouir', '2e', 'jouis', 'joui'),
                                        ('sécréter', '1er', 'sécrète', 'sécrété'),
                                        ('déféquer', '1er', 'défèque', 'déféqué')]:
            entry = verbs.resolve(verb, group, tables.get)
            self.assertTrue(entry.model)
            self.assertEqual(entry.get('Indicatif', 'Présent')['je'], expect)
            self.assertEqual(entry.get('Indicatif', 'Passé composé')['je'], 'ai ' + pp)
        self.assertIsNone(verbs.resolve('aller', '3e', tables.get))
        self.assertIsNone(verbs.resolve('partir', '', tables.get))

    def test_pronominal_clitics_auxiliary_and_partial_forms(self):
        plain = verbs.conjugate(APPELER, 'appeler')
        self.assertEqual(plain['Indicatif']['Présent']['je'], 'j’appelle')
        self.assertEqual(plain['Subjonctif']['Présent']['il'], 'qu’il appelle')
        forms = verbs.conjugate(APPELER, 's’appeler', ETRE)
        self.assertEqual(forms['Indicatif']['Présent']['je'], 'je m’appelle')
        self.assertEqual(forms['Indicatif']['Passé composé']['ils'], 'ils se sont appelés')
        self.assertEqual(forms['Impératif']['Présent']['tu'], 'appelle-toi')
        self.assertEqual(forms['Infinitif']['Passé'][''], 's’être appelé')
        self.assertEqual(forms['Tournure de phrase']['Futur proche']['je'], 'je vais m’appeler')
        self.assertEqual(verbs.conjugate(APPELER, 'appeler'), plain)
        forms = verbs.conjugate(sample('prendre', 'prends', 'pris'), 's’en prendre', ETRE)
        self.assertEqual(forms['Indicatif']['Présent']['je'], 'je m’en prends')
        self.assertEqual(forms['Impératif']['Présent']['tu'], 'prends-t’en')
        forms = verbs.conjugate(sample('parler', 'parle', 'parlé'), 'se parler', ETRE)
        self.assertEqual(forms['Indicatif']['Passé composé']['ils'], 'ils se sont parlé')
        forms = verbs.conjugate(sample('agir', 'agit', 'agi'), 's’agir', ETRE)
        self.assertEqual(forms['Indicatif']['Présent'], {'il': 'il s’agit'})
        self.assertNotIn('Impératif', forms)

    def test_subject_already_in_the_source(self):
        self.assertEqual(verbs.subject('il', 'on s’entraide', 'Indicatif', False), 'on s’entraide')
        self.assertEqual(verbs.subject('il', 'on s’entraide', 'Subjonctif', False), 'qu’on s’entraide')
        self.assertEqual(verbs.subject('il', 'ça barde', 'Indicatif', False), 'ça barde')
        self.assertEqual(verbs.subject('je', 'œuvre', 'Indicatif', False), 'j’œuvre')


class ConjugationWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.addCleanup(configure, None)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        initialize_schema(self.db)
        self.db.executescript("""
            INSERT INTO entries(word,model,cost_usd) VALUES ('appeler','test',0), ('appel','test',0);
            INSERT INTO lexemes VALUES (1,'appeler','appeler','verbe',NULL),(2,'appel','appel','nom',NULL);
            INSERT INTO sens VALUES (11,1,1,'Téléphoner.','Il appelle.','courant'),
                (12,1,2,'Avoir pour nom.','Elle s’appelle Léa.','courant');
            INSERT INTO details_sens(sens_id,pronominal) VALUES (11,0),(12,1);
        """)

    def window(self, language):
        with patch('practice.voices', return_value={}):
            window = Dictionary(self.db, language=language)
        self.addCleanup(window.close)
        window.resize(800, 560)
        window.show()
        window.open_entry(1)
        self.app.processEvents()
        return window

    def wait_for_table(self, view):
        for _ in range(100):
            QTest.qWait(10)
            if view.tabs.isVisible() or view.retry.isVisible():
                return
        self.fail('No response from the lookup worker')

    def test_cached_table_shortcut_speaker_card_and_navigation(self):
        verbs.store(self.db, [ETRE, APPELER])
        w = self.window('en')
        self.assertEqual(w.conjugate_button.text(), 'Conjugate')
        self.assertTrue(w.conjugation_action.isEnabled())
        self.assertTrue(w.conjugate_button.isVisible())
        before = self.db.total_changes
        QTest.keyClick(w.table, Qt.Key_J, Qt.ControlModifier)
        view = w.conjugation_view
        self.assertIn('j’appelle', view.text.toPlainText())
        view.close()
        w.sense_tabs.setCurrentIndex(1)
        w.conjugate_button.click()
        view.resize(680, 465)
        self.app.processEvents()
        self.assertIn('je m’appelle', view.text.toPlainText())
        self.assertIn('je me suis appelé', view.text.toPlainText())
        self.assertEqual(view.text.horizontalScrollBar().maximum(), 0)
        self.assertIsNotNone(view.text.document().resource(QTextDocument.ImageResource, QUrl('icon:sound')))
        cursor = view.text.document().find('\ufffc')
        with patch.object(w, 'speak') as speak:
            QTest.mouseClick(view.text.viewport(), Qt.LeftButton,
                             pos=view.text.cursorRect(cursor).center()-QPoint(8,0))
            speak.assert_called_once_with('je m’appelle')
        view.tabs.setCurrentIndex(1)
        self.assertIn('que je m’appelle', view.text.toPlainText())
        w.open_entry(2)
        self.assertFalse(w.conjugate_button.isVisible())
        self.assertFalse(w.conjugation_action.isEnabled())
        with patch.object(w, 'edit_card') as edit:
            w.capture(view.text, 'que je m’appelle', '', -1)
            self.assertEqual(edit.call_args.args[1], [('lexeme', '1', 's’appeler')])
        w.follow('absent')
        self.assertFalse(w.conjugation_action.isEnabled())
        self.assertEqual(before, self.db.total_changes)

    def test_load_only_on_request_retry_and_reuse(self):
        with patch('conjugations.fetch', side_effect=[OSError('offline'), APPELER, ETRE]) as fetch:
            w = self.window('fr')
            self.assertEqual(w.conjugate_button.text(), 'Conjuguer')
            w.sense_tabs.setCurrentIndex(1)
            fetch.assert_not_called()
            w.conjugation_action.trigger()
            view = w.conjugation_view
            self.wait_for_table(view)
            self.assertTrue(view.retry.isVisible())
            self.assertIsNone(verbs.cached(self.db, 'appeler'))
            view.retry.click()
            self.wait_for_table(view)
            self.assertIn('je m’appelle', view.text.toPlainText())
            self.assertEqual(verbs.cached(self.db, 'appeler'), APPELER)
            self.assertEqual(verbs.cached(self.db, 'être'), ETRE)
            self.assertFalse(self.db.in_transaction)
            view.close()
            w.conjugate_button.click()
            view.received(view.request - 1, {}, 'stale')
            self.assertEqual(fetch.call_count, 3)
            self.assertFalse(view.retry.isVisible())
            self.assertIn('je me suis appelé', view.text.toPlainText())

    def test_change_auxiliary_and_keep_tense(self):
        verbs.store(self.db, [sample('monter', 'monte', 'monté'), ETRE, APPELER])
        w = self.window('fr')
        w.show_conjugations()
        view = w.conjugation_view
        view.open_verb('monter', '1er groupe', 'transitif direct')
        self.assertTrue(view.auxiliary.isVisible())
        self.assertIn('j’ai monté', view.text.toPlainText())
        view.auxiliary.setCurrentText('être')
        self.assertIn('je suis monté', view.text.toPlainText())
        self.assertIn('ils sont montés', view.text.toPlainText())
