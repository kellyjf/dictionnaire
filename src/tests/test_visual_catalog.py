import sqlite3
import unittest
from unittest.mock import Mock

from storage import initialize_schema
from visual_catalog import matches, populate
from visual_guides import CYCLING, read_groups, plate_count


class VisualCatalogTests(unittest.TestCase):
    def test_links_and_stale_reader_rollback(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        groups = read_groups()
        from visual_guides import CHAPTERS
        pages = [None, None]  # Cover and contents
        for sheets, title, sections in groups:
            if sheets[0] in {ids[0] for _, _, ids, _ in CHAPTERS}:
                pages.append(None)
            self.assertEqual(len(sections), plate_count(sheets))
            for heading, items in sections:
                if sheets == [CYCLING]:
                    page = Mock()
                    page.get_text.return_value = '\n'.join(
                        f'{fr}\n/{ipa}/' for fr,_,_,ipa in items)
                    pages.append(page)
                    continue
                self.assertEqual(len(items), 6)
                page = Mock()
                lines = []
                for fr, en, example, a, b, c, d, ipa in items:
                    self.assertTrue(ipa)
                    lines.extend([fr, a, c, f'/{ipa}/'])
                page.get_text.return_value = '\n'.join(lines)
                pages.append(page)
        populate(db, groups, pages)
        self.assertEqual(len(matches(db, 'gourde')), 2)
        self.assertTrue(matches(db, 'piscine'))
        self.assertIn('lunettes de natation f. pl.', [r[-1] for r in matches(db,'lunettes')])
        self.assertEqual(matches(db,"s'accroupir"),matches(db,'s’accroupir'))
        models = db.execute("""SELECT fichier,count(*) FROM images_visuelles
            JOIN categories_visuelles ON categorie_id=categories_visuelles.id
            WHERE titre='Les gestes et les postures' GROUP BY fichier""").fetchall()
        self.assertEqual(sorted(n for _,n in models), [9,9])
        for word in ('curcuma', 'porte-vélo de toit', 'boîte à clés', 'aubergine', 'badiane'):
            self.assertTrue(matches(db,word),word)
        self.assertEqual(len(matches(db,'peignoir')),1)
        self.assertEqual(matches(db,'peignoir')[0][3], 'peignoir de bain m.')
        for word in ('ardoise','serveuse','commande','rond de serviette','menu'):
            self.assertTrue(any(r[1]=='Au café et au restaurant' for r in matches(db,word)), word)
        for title, sports, travel in [('Vêtements pour hommes', 'short de course', 'ceinture porte-billets'),
                                       ('Vêtements pour femmes', 'brassière de sport', 'pochette de voyage')]:
            for word in (sports, travel):
                self.assertTrue(any(r[1] == title for r in matches(db,word)),word)
            self.assertEqual(db.execute('''SELECT count(*),count(DISTINCT page_pdf)
                FROM images_visuelles JOIN categories_visuelles ON categorie_id=categories_visuelles.id
                WHERE titre=?''',(title,)).fetchone(),(72,12))
        lodging = 'Hôtel et location de vacances'
        for term in ('climatisation','table basse','décodeur','prise de courant','télévision'):
            self.assertTrue(any(r[1] == lodging for r in matches(db,term)),term)
        remote_hits = {r[3] for r in matches(db,'télécommande') if r[1]==lodging}
        self.assertEqual(remote_hits, {'télécommande f.', 'télécommande de la clim f.'})
        for term in ('visa', 'navette maritime', 'bus touristique', 'bureau de change'):
            self.assertTrue(any(r[1]=='En voyage' for r in matches(db,term)),term)
        self.assertEqual(db.execute('''SELECT count(*),count(DISTINCT page_pdf)
            FROM images_visuelles JOIN categories_visuelles ON categorie_id=categories_visuelles.id
            WHERE titre='En voyage' ''').fetchone(),(72,12))
        beauty = 'Maquillage et accessoires'
        for term in ('fond de teint', 'recourbe-cils', 'créoles', 'chouchou', 'éventail'):
            self.assertTrue(any(r[1] == beauty for r in matches(db, term)), term)
        self.assertEqual(db.execute('''SELECT COUNT(*), COUNT(DISTINCT page_pdf)
            FROM images_visuelles JOIN categories_visuelles ON categorie_id=categories_visuelles.id
            WHERE titre=?''', (beauty,)).fetchone(), (72,12))
        cinema = matches(db,'cinéma')
        self.assertEqual(len(cinema),1)
        self.assertEqual(cinema[0][2], 'Aller au cinéma')
        self.assertTrue(matches(db,'pharmacie'))
        for word in ('VTT', 'VAE', 'dérailleur', 'sous-casque', 'dénivelé positif'):
            self.assertTrue(any(r[1]=='Le vélo' for r in matches(db,word)),word)
        self.assertEqual(len({r[0] for r in matches(db,'chambre à air') if r[1]=='Le vélo'}),2)
        pages[-1].get_text.return_value = ''
        with self.assertRaises(ValueError):
            populate(db, groups, pages)
        self.assertEqual(db.execute('SELECT count(*) FROM mots_visuels').fetchone()[0],sum(len(items)*(1 if sheets==[CYCLING] else 3)
            for sheets,_,sections in groups for _,items in sections))

    def test_combined_reader_page_map(self):
        from visual_guides import CHAPTERS, plate_starts
        groups = read_groups()
        starts = list(plate_starts(groups))
        self.assertEqual(starts[0], 3)
        for i in range(1, len(groups)):
            expected = starts[i-1] + len(groups[i-1][2])
            self.assertEqual(starts[i], expected + int(groups[i][0][0] in {ids[0] for _,_,ids,_ in CHAPTERS}))
        self.assertEqual(list(plate_starts(groups[:1])), [1])

    def test_legacy_catalog_uses_illustrated_bookmarks(self):
        from unittest.mock import patch
        from visual_catalog import _legacy_pages
        with patch('pymupdf.open') as opened:
            opened.return_value.__enter__.return_value.get_toc.return_value = [
                [1, 'Cover', 1], [1, 'Contents', 2], [1, 'Chapter', 3],
                [2, 'Topic', 4], [3, 'First', 4], [3, 'Second', 5],
                [1, 'Next', 6], [2, 'Topic', 7], [3, 'Third', 7]]
            self.assertEqual(_legacy_pages('mock.pdf', 0), {2: 4, 3: 5, 4: 7})

    def test_compact_keeps_text_navigation_and_source(self):
        import pymupdf
        import tempfile
        from pathlib import Path
        from visual_guides import compact_reader
        with tempfile.TemporaryDirectory() as directory:
            full = Path(directory)/'full.pdf'
            compact = Path(directory)/'compact.pdf'
            with pymupdf.open() as doc:
                doc.new_page()
                doc.new_page()
                doc[0].insert_text((50, 50), 'Voyage')
                image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 250, 250), False)
                image.clear_with(210)
                doc[1].insert_image((0, 0, 250, 250), pixmap=image)
                doc[0].insert_link(dict(kind=1, page=1, **{'from':pymupdf.Rect(30,20,100,60)}))
                doc.set_toc([[1,'Voyage',1]])
                doc.save(full)
            original = full.read_bytes()
            compact_reader(full,compact)
            self.assertEqual(original,full.read_bytes())
            with pymupdf.open(compact) as result:
                self.assertEqual(result[0].get_text().strip(),'Voyage')
                self.assertEqual(result[0].get_links()[0]['page'],1)
                self.assertEqual(result.get_toc(),[[1,'Voyage',1]])
                self.assertTrue(result[1].get_images())

    def test_index_keeps_repeated_terms_and_one_bookmark(self):
        from unittest.mock import patch
        import visual_guides as guides
        entries = [('zebra', 4), ('eye', 2), ('eye', 3)] + [('arm', 1)] * 99
        with (patch.object(guides, 'header') as header,
              patch.object(guides, 'text'), patch.object(guides, 'jump') as jump,
              patch.object(guides, 'index_links'), patch.object(guides.v, 'c', create=True),
              patch.object(guides.v.pdfmetrics, 'stringWidth', return_value=60)):
            guides.draw_index(entries, 8, 10, ('English index','Index anglais'), 6, 8)
        self.assertEqual([call.kwargs['outline'] for call in header.call_args_list], [True, False])
        self.assertEqual([call.args[0] for call in jump.call_args_list], [1]*99 + [2, 3, 4])
