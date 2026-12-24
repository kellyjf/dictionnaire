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

    def test_lost_dot_without_example(self):
        value = "prévoir programmer"
        parts, _ = propose(value, "", (compact(value), {7: "dot"}, []), None)
        self.assertEqual(parts, [("prévoir", ""), ("programmer", "")])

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

    def test_strict_rejects_italic_partner_or_etc(self):
        from robert_review import confident
        parts = [('offrir',''), ('proposer','il propose')]
        offsets = [(0,6),(7,25)]
        words = [(0,5,-0.4),(7,14,-0.6),(16,17,0.2),(18,24,0.2)]
        self.assertTrue(confident(parts, offsets, words))
        self.assertFalse(confident([parts[0], ('etc','')], offsets, words))
        words[1] = (7,14,0.3)
        self.assertFalse(confident(parts, offsets, words))

    def test_apply_preserves_ids_and_rolls_back_stale_changes(self):
        import sqlite3
        from storage import initialize_schema
        from repair_robert import apply
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        with db:
            db.execute("INSERT INTO pages_robert VALUES (16,'texte','test')")
            db.execute("INSERT INTO articles_robert VALUES (1,'accord','accord nom masc.',16)")
            db.execute("""INSERT INTO collocations_robert VALUES
                (42,1,16,'VERBE + accord','obtenir','signer : il signe',90)""")
        with db:
            db.execute("""INSERT INTO collocations_robert VALUES
                (41,1,16,'VERBE + accord','offrir. payer',NULL,90)""")
        apply(db,[(41,16,'accord','dot','offrir. payer','',[('offrir',''),('payer','')],'')])
        self.assertEqual(db.execute("SELECT expression FROM collocations_robert WHERE id=41").fetchone()[0], "offrir")
        with db:
            db.execute('DELETE FROM collocations_robert WHERE id != 42')
        row = (42,16,'accord','dot','obtenir','signer : il signe',
               [('obtenir',''), ('signer','il signe')], '')
        with self.assertRaises(ValueError):
            apply(db, [row, row])
        self.assertEqual(db.execute('SELECT exemple FROM collocations_robert').fetchone()[0], row[5])
        apply(db,[row])
        self.assertEqual(db.execute('SELECT id,article_id,expression,exemple FROM collocations_robert ORDER BY id').fetchall(),
                         [(42,1,'obtenir',None),(43,1,'signer','il signe')])
        self.assertEqual(db.execute("SELECT rowid FROM recherche_robert WHERE recherche_robert MATCH 'signer'").fetchone(), (43,))
