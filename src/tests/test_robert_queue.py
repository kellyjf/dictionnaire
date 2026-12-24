import unittest
from collections import Counter

from robert_queue import supported


class QueueTests(unittest.TestCase):
    def test_only_supported_pairs(self):
        row = [42, 16, 'accord', 'dot', 'conclure. signer', '',
               [('conclure', ''), ('signer', '')], 'scan']
        counts = Counter({('verb','conclure'): 3, ('verb','signer'): 5})
        def accepted(construction='VERBE + accord', confidence=91, present=()):
            return supported(row, construction, confidence, counts, present)
        self.assertTrue(accepted())
        self.assertFalse(accepted('accord + ADJECTIF'))
        self.assertFalse(accepted('Remarque'))
        self.assertFalse(accepted(confidence=62))
        self.assertFalse(accepted(present={('accord', 'VERBE + accord', 'signer')}))
        row[3] = 'square'
        self.assertFalse(accepted())
        row[3] = 'dot'
        row[-1] = ''
        self.assertFalse(accepted())

    def test_broad_requires_scan_and_support(self):
        row = [42, 16, 'accord', 'square', 'conclure signer', '',
               [('conclure', ''), ('signer', '')], 'scan']
        counts = Counter({('verb','conclure'): 3, ('verb','signer'): 5})
        def accepted():
            return supported(row, 'VERBE + accord', 90, counts, (), broad=True)
        self.assertTrue(accepted())
        row[3] = 'dot'
        self.assertTrue(accepted())
        row[-1] = ''
        self.assertFalse(accepted())
        row[-1] = 'scan'
        counts['verb','conclure'] = 2
        self.assertFalse(accepted())

    def test_rare_pairs_need_independent_support_and_exclude_broad_pairs(self):
        row = [42, 16, 'accord', 'square', 'conclure signer', '',
               [('conclure', ''), ('signer', '')], 'scan']
        for n in range(5):
            counts = Counter({('verb','conclure'): n, ('verb','signer'): 5})
            self.assertEqual(supported(row, 'VERBE + accord', 90, counts, (), rare=True),
                             n in (1, 2))
