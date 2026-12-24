import unittest
from unittest.mock import Mock
from collections import Counter

from voyelles.reductions import REDUCTIONS, NOTES
from voyelles.lab import QApplication, Lab
from voyelles.connected import ConnectedDialog, PHRASES, KINDS, OPTIONAL


class ConnectedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        self.lab.play_key = Mock()
        self.lab.open_rhythm = Mock()
        self.d = ConnectedDialog(self.lab)
        self.addCleanup(self.d.reject)
        self.d.show()

    def test_guided(self):
        d = self.d
        self.assertEqual(Counter(p.rule for p in PHRASES), {k:8 for k in KINDS})
        self.assertEqual(len({p.text for p in PHRASES}),len(PHRASES))
        for index, rule in enumerate(KINDS, 1):
            d.kind.setCurrentIndex(index)
            self.assertEqual(len(d.items),8)
            for phrase in d.items:
                self.assertEqual(phrase.rule,rule)
                self.assertEqual(phrase.marked.count('|'),1)
                self.assertEqual(bool(phrase.alternate),rule == OPTIONAL)
                self.assertEqual(d.current,phrase)
                self.assertIn(phrase.ipa,d.result.text())
                self.assertIn(phrase.alternate,d.result.text())
                d.listen.click()
                self.lab.play_key.assert_called_with(phrase.text,literal=True)
                d.shadow.click()
                self.lab.open_rhythm.assert_called_with(sentence=phrase.text)
                d.next.click()
            self.assertEqual(d.index,0)
            self.assertFalse(d.previous.isEnabled())

    def test_mixed_quiz(self):
        d = self.d
        d.kind.setCurrentIndex(2)
        d.mode.setCurrentIndex(1)
        self.assertEqual(len(d.items),len(PHRASES))
        self.assertFalse(d.kind.isVisible())
        self.assertFalse(d.shadow.isEnabled())
        self.assertNotIn(d.current.ipa,d.result.text())
        d.listen.click()
        d.listen.click()
        self.assertEqual(d.total,0)
        d.next.click()
        missed = d.current
        d.answers[(KINDS.index(missed.rule)+1)%4].click()
        self.assertTrue(d.shadow.isEnabled())
        self.assertIn(missed.why,d.result.text())
        d.answers[KINDS.index(missed.rule)].click()
        self.assertEqual(d.hits,0)
        d.next.click()
        for _ in range(len(PHRASES)-2):
            d.answers[KINDS.index(d.current.rule)].click()
            d.next.click()
        self.assertTrue(d.finished)
        self.assertEqual((d.hits,d.total,d.skips),(30,31,1))
        d.next.click()
        self.assertEqual(d.items,[missed])
        d.answers[KINDS.index(missed.rule)].click()
        d.next.click()
        self.assertIn('1 correct',d.result.text())
        d.next.click()
        self.assertEqual(len(d.items),32)
        d.mode.setCurrentIndex(0)
        self.assertEqual(len(d.items),8)

    def test_reduction_practice(self):
        d = self.d
        d.topic.setCurrentIndex(1)
        self.assertEqual(len(d.items), 24)
        for kind in NOTES:
            d.kind.setCurrentText(kind)
            self.assertGreaterEqual(len(d.items), 4)
            for phrase in d.items:
                self.assertEqual(d.current.rule, kind)
                for variant in (phrase.ipa, phrase.spoken, phrase.text, phrase.short):
                    self.assertIn(variant, d.result.text())
                for audio, shadow, text in ((d.listen, d.shadow, phrase.text),
                                            (d.short_audio, d.short_shadow, phrase.short)):
                    audio.click()
                    self.lab.play_key.assert_called_with(text, literal=True)
                    shadow.click()
                    self.lab.open_rhythm.assert_called_with(sentence=text)
                d.next.click()

    def test_reduction_quiz_and_return(self):
        d = self.d
        d.topic.setCurrentIndex(1)
        d.mode.setCurrentIndex(1)
        missed = d.current
        for i in range(len(REDUCTIONS)):
            self.assertEqual(d.prompt.text(), f'/{d.current.spoken}/')
            self.assertFalse(d.listen.isEnabled())
            self.assertFalse(d.short_shadow.isEnabled())
            d.short_audio.click()
            options = {button.text():button for button in d.answers}
            self.assertEqual(len(options),4)
            correct = options[d.current.text]
            if i == 0:
                next(b for b in d.answers if b != correct).click()
            else:
                correct.click()
            self.assertTrue(d.short_shadow.isEnabled())
            self.assertIn(d.current.why,d.result.text())
            d.next.click()
        self.assertEqual((d.hits,d.total),(23,24))
        d.next.click()
        self.assertEqual(d.items,[missed])
        d.topic.setCurrentIndex(0)
        self.assertEqual(tuple(b.text() for b in d.answers), KINDS)
        self.assertTrue(d.short_audio.isHidden())
        self.assertTrue(d.listen.isEnabled())
