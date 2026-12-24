import unittest

from robert_sentences import reason


class SentenceTests(unittest.TestCase):
    def test_pronouns(self):
        for text in ['« Elle arrive »', "j'ai oublié", 'C’est vrai', 'nous étions partis']:
            self.assertEqual(reason(text), 'pronoun')

    def test_long_phrases_only(self):
        self.assertEqual(reason('les étudiants ont quitté la salle'), 'long noun phrase')
        for text in ['les uns', 'illuminer', 'elle-même', 'lancer un appel', 'la vie privée']:
            self.assertIsNone(reason(text))

    def test_embedded_examples_are_separate(self):
        text = 'bon +. il a un bon accent en italien'
        self.assertIsNone(reason(text))
        self.assertEqual(reason(text, embedded=True), 'embedded pronoun')
        for phrase in ['chez nous', 'il a un bon accent en italien', 'le bout / la fin du tunnel']:
            self.assertIsNone(reason(phrase, embedded=True))

    def test_auxiliary_forms_are_whole_words(self):
        for text in ["plein. c'est un jour de fête", "ces résultats ont changé la donne"]:
            self.assertEqual(reason(text, auxiliaries=True), 'être or avoir')
        for text in ['tout est possible', 'prendre le temps de tester un produit']:
            self.assertIsNone(reason(text, auxiliaries=True))
