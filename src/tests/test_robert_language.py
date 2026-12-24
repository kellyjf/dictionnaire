import unittest
from collections import Counter

from robert_language import heading, suggestions


class LanguageTests(unittest.TestCase):
    def test_heading_requires_entire_lemma(self):
        self.assertTrue(heading("perfection", "à la perfection"))
        self.assertTrue(heading("délai", "dans les délais"))
        self.assertFalse(heading("vol", "en volume"))
        self.assertFalse(heading("rue", "jeter à la rue"))

    def test_suggestions_require_support(self):
        self.assertEqual(list(suggestions("ciore", Counter(clore=3))), ["clore"])
        self.assertEqual(list(suggestions("ciore", Counter(clore=2))), [])

    def test_short_examples_require_three_other_headwords(self):
        from robert_short_examples import candidates
        rows = [(1, 10, 'abandon', 'demander', 'exiger'),
                (2, 10, 'abandon', 'exiger', None),
                (3, 11, 'aide', 'exiger', 'exiger une aide'),
                (4, 12, 'preuve', 'exiger', None),
                (5, 13, 'preuve', 'exiger', None)]
        self.assertEqual(list(candidates(rows)), [])
        rows.append((6, 14, 'réponse', 'exiger', None))
        self.assertEqual(list(candidates(rows)), [(1, 10, 'abandon', 'demander', 'exiger', 3)])

    def test_existing_and_competing_partners_share_scope(self):
        from robert_short_examples import related_ids
        rows = [(1, 10, 'air', 'parler', 'chanter'),
                (2, 10, 'air', 'jouer', 'chanter'),
                (3, 10, 'air', 'chanter', None),
                (4, 10, 'air', 'chanter', None),
                (5, 10, 'air', 'chanter', None)]
        scopes = {1:(1,'a'), 2:(1,'a'), 3:(1,'a'), 4:(2,'a'), 5:(1,'b')}
        pending = [(*row, 4) for row in rows[:2]]
        self.assertEqual(list(related_ids(rows, scopes, pending)), [[2,3], [1,3]])

    def test_preposition_context_stays_in_same_page_and_construction(self):
        from robert_short_examples import preceding_fragments
        rows = [(10, 5, 'budget', 'affecter', None),
                (11, 5, 'budget', 'à', 'consacrer'),
                (12, 6, 'budget', 'dans', 'inclure'),
                (13, 6, 'budget', 'de', 'faire'),
                (15, 6, 'budget', 'sur', 'prendre')]
        scopes = {i: (1, 'a' if i < 13 else 'b') for i, *_ in rows}
        self.assertEqual(dict(preceding_fragments(rows, scopes)), {11: (10, 'affecter')})

    def test_full_single_token_audit_keeps_rare_forms_and_fragments(self):
        from robert_short_examples import candidates
        rows = [(i, 1, 'mot', 'dire', example) for i, example in enumerate(
            ['il', '(re)dire', 'sous-louer', 'iladit', None, '  ', 'il dit'])]
        self.assertFalse(list(candidates(rows)))
        self.assertEqual([r[0] for r in candidates(rows, all_single=True)], [0, 1, 2, 3])
