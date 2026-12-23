import unittest
from unittest.mock import patch
import numpy as np

from robert_review import compact, markers, propose, slant


class RobertReviewTests(unittest.TestCase):
    def test_colon_is_not_a_bullet(self):
        image = np.full((230, 250), 255, dtype=np.uint8)
        image[160:165, 60:65] = 0
        image[169:174, 60:65] = 0
        image[162:168, 120:126] = 0
        self.assertEqual(dict(markers(image)), {165: [(123, 6, 6)]})

    def test_italic_stems(self):
        for offset in (0, 2):
            image = np.full((25, 50), 255, dtype=np.uint8)
            for y in range(25):
                x = 26 - round(y * offset / 9)
                image[y, x : x + 3] = 0
            self.assertEqual(slant(image) > 0, bool(offset))

    def test_missing_square(self):
        value = "faire"
        ex = "il le fait chercher : elle cherche"
        stream = compact(value + ":" + ex)
        mapping = stream, {stream.index("chercher"): "square"}, []
        parts, _ = propose(value, ex, mapping, None)
        self.assertEqual(parts, [("faire", "il le fait"), ("chercher", "elle cherche")])

    def test_misread_dot(self):
        ex = "proposer : il propose"
        stream = compact("offrir:" + ex)
        parts, _ = propose("offrir", ex, (stream, {6: "dot"}, []), None)
        self.assertEqual(parts, [("offrir", ""), ("proposer", "il propose")])

    def test_typography(self):
        image = np.zeros((20, 30), dtype=np.uint8)
        text = "voir:iciagir:elle"
        spans = [(a, b, 0, 0, 25, 20) for a, b in [(0, 4), (5, 8), (8, 12), (13, 17)]]
        with patch("robert_review.slant", side_effect=[-0.6, 0.3, -0.5, 0.3]):
            parts, _ = propose("voir", "ici agir : elle", (text, {}, spans), image)
            self.assertEqual(parts, [("voir", "ici"), ("agir", "elle")])
        with patch("robert_review.slant", side_effect=[-0.6, 0.3, 0.4, 0.3]):
            parts, _ = propose("voir", "ici agir : elle", (text, {}, spans), image)
            self.assertEqual(parts, [])
