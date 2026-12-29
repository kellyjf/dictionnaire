import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pymupdf as pdf
from booklet import export_booklet, sheets
from booklet_material import MemberMaterial
from nuance_view import Group


class BookletTests(unittest.TestCase):
    def test_group_only_no_cover_links_or_index(self):
        group = Group(1, 'appeler', 'Résumé.', '', words=['téléphoner'], chapter=4)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'handout.pdf'
            for thematic in (False, True):
                count = export_booklet(path, [group], full_booklet=False, thematic=thematic, pictures=False)
                self.assertEqual(count, 1)
                with pdf.open(path) as doc:
                    self.assertEqual(len(doc), 1)
                    text = doc[0].get_text()
                    self.assertIn('téléphoner', text)
                    self.assertIn('Résumé.', text)
                    self.assertNotIn('Sommaire', text)
                    self.assertNotIn('Index des mots', text)
                    self.assertFalse(doc[0].get_links())
                    self.assertEqual(doc.get_toc()[-1][1:], ['appeler', 1])

    def test_handout_sheets_use_first_slot_and_keep_bookmarks(self):
        groups = [Group(i, f'mot{i}', '', '', chapter=1) for i in range(5)]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'handout.pdf'
            for up in (2,4):
                for cut in (False,True):
                    count = export_booklet(path, groups, up=up, cut_stack=cut, thematic=True,
                                           full_booklet=False, pictures=False)
                    self.assertEqual(count, len(groups))
                    with pdf.open(path) as doc:
                        depth = (count + up - 1)//up
                        self.assertEqual(len(doc), depth)
                        self.assertEqual(len(doc.get_toc()), count+1)
                        for i, (_, title, page) in enumerate(doc.get_toc()[1:]):
                            self.assertEqual(page-1, i % depth if cut else i//up)
                            self.assertIn(title, doc[page-1].get_text())
                            self.assertFalse(doc[page-1].get_links())

    def test_expression_pages_keep_headings_and_full_examples(self):
        group = Group(1, 'tenir', '', '', words=['bon'], chapter=3)
        rows = tuple((f'tenir bon {i:02}', 'Persévérer.', f'Nous tenons bon {i:02}.') for i in range(32))
        material = {'tenir': MemberMaterial(rows, ('tenir debout', 'tenir parole')),
                    'bon': MemberMaterial((rows[0],), ('bon choix', 'bon repas'))}
        with TemporaryDirectory() as folder:
            path = Path(folder)/'expressions.pdf'
            for full in (True,False):
                export_booklet(path, [group], paper='A4', up=4, pictures=False, cut_stack=False,
                               english=False, thematic=True, full_booklet=full, material=material)
                with pdf.open(path) as doc:
                    text = ' '.join(' '.join(p.get_text() for p in doc).split())
                    self.assertGreater(text.count('Expressions'), 1)
                    self.assertEqual(text.count('Persévérer.'), len(rows))
                    self.assertEqual(text.count('tenir bon 00'), 1)
                    self.assertIn('tenir · bon', text)
                    self.assertIn('Nous tenons bon 31.', text)
                    self.assertIn('tenir · tenir debout, tenir parole', text)
                    self.assertIn('bon · bon choix, bon repas', text)
                    self.assertEqual('Index des mots' in text, full)
                    self.assertEqual(bool(doc[0].get_links()), full)
                    self.assertTrue(all(0 <= link['page'] < len(doc) for p in doc for link in p.get_links()))

    def test_stack_order_and_padding(self):
        for up in (1, 2, 4):
            for n in range(1, 27):
                stacks = zip(*sheets(n, up))
                self.assertEqual([x for pile in stacks for x in pile if x is not None], list(range(n)))

    def test_multi_page_reader_order_and_header_links(self):
        groups = [Group(i, f'mot{i}', '', '', chapter=1+i//3) for i in range(6)]
        with TemporaryDirectory() as folder:
            for up in (2, 4):
                self.assertEqual(list(sheets(5, up, False))[-1], [4] + [None]*(up-1))
                path = Path(folder)/'reader.pdf'
                n = export_booklet(path, groups, up=up, cut_stack=False, thematic=True, pictures=False)
                with pdf.open(path) as doc:
                    depth = (3+up-1)//up
                    self.assertEqual(n, 9)
                    self.assertEqual(len(doc), 3+2*depth)
                    self.assertEqual([t[2] for t in doc.get_toc() if t[0] == 1],
                                     [1, 2, 3, 3+depth, len(doc)])
                    self.assertAlmostEqual(doc[0].get_drawings()[0]['rect'].width, doc[0].rect.width)
                    self.assertAlmostEqual(doc[0].get_drawings()[0]['rect'].height, doc[0].rect.height)
                    self.assertEqual(doc[0].get_links()[0]['page'], 1)
                    self.assertIn('SOMMAIRE', doc[1].get_text())
                    for sheet in doc:
                        self.assertFalse(any((d['dashes'] or '').startswith('[ 2 3') for d in sheet.get_drawings()))
                    for i in range(6):
                        page = doc[2 + (i//3)*depth + (i%3)//up]
                        slot = (i%3)%up
                        title = max(page.search_for(f'mot{i}'), key=lambda rect: rect.height)
                        self.assertEqual(int(title.x0 >= page.rect.width/2), slot%2)
                        y = slot//2 * page.rect.height/2
                        self.assertTrue(y < title.y0 < y+70)
                        link = next(link for link in page.get_links()
                                    if link['from'].contains(pdf.Point(title.x0+3, y+20)))
                        self.assertEqual(link['page'], 1)
                        self.assertAlmostEqual(link['to'].x, 0)

    def test_all_layouts_have_working_links_and_text(self):
        groups = [Group(i, title, 'Texte français.', '', english='English note.')
                  for i, title in enumerate(('zèbre', 'âne', 'bœuf', 'chat', 'loup'))]
        with TemporaryDirectory() as folder:
            for up in (1, 2, 4):
                path = Path(folder)/f'{up}.pdf'
                n = export_booklet(path, groups, up=up, pictures=False)
                self.assertEqual(n, 8)
                with pdf.open(path) as doc:
                    depth = len(doc)
                    self.assertEqual(depth, (n + up - 1)//up)
                    self.assertEqual(doc.get_toc()[2][1], 'âne')
                    text = ''.join(page.get_text() for page in doc)
                    self.assertEqual(text.count('English note.'), len(groups))
                    self.assertIn('bœuf', text)
                    links = [link for page in doc for link in page.get_links()]
                    self.assertEqual(len(links), n + 2*len(groups) + 1)
                    self.assertTrue(all(link['kind'] == pdf.LINK_GOTO for link in links))
                    page = doc[1]
                    for i, link in enumerate(page.get_links()[:len(groups)], start=2):
                        self.assertEqual(link['page'], i % depth)
                        slot = i // depth
                        self.assertAlmostEqual(link['to'].x, slot % 2 * page.rect.width / 2)
                        self.assertAlmostEqual(link['to'].y, slot // 2 * page.rect.height / 2)

    def test_chapter_navigation_and_repeated_members(self):
        groups = [Group(1, 'zèle', '', '', words=['ardeur'], chapter=2),
                  Group(2, 'amour', '', '', words=['ardeur'], chapter=1),
                  Group(3, 'joie', '', '', chapter=1),
                  Group(4, 'autre', '', '')]
        with TemporaryDirectory() as folder:
            for up in (1, 2, 4):
                path = Path(folder)/'chapters.pdf'
                n = export_booklet(path, groups, up=up, pictures=False, thematic=True)
                with pdf.open(path) as doc:
                    toc = doc.get_toc()
                    self.assertEqual([t[1] for t in toc if t[0] == 2], ['amour','joie','zèle','autre'])
                    self.assertIn('Émotions et sentiments', toc[2][1])
                    self.assertEqual(toc[-1][1], 'Index des mots')
                    self.assertEqual(len(doc), (n+up-1)//up)
                    links = [link for page in doc for link in page.get_links()]
                    self.assertTrue(all(link['kind'] == pdf.LINK_GOTO for link in links))
                    if up == 1:
                        self.assertEqual([l['page'] for l in doc[1].get_links()[:-1]], [2,2,3,4,4,5,5,6])
                        self.assertEqual(doc[3].get_links()[-1]['page'], 1)
                        self.assertEqual(doc[1].get_text().count('ardeur'), 2)
                        self.assertGreater(doc[1].search_for('amour')[0].x0, doc[1].search_for('01')[0].x0)
                        self.assertEqual([l['page'] for l in doc[-1].get_links()[:3]], [2,2,4])

    def test_chapter_tints_match_contents_and_continuations(self):
        from booklet import CHAPTER_TINTS
        from nuance_chapters import CHAPTERS
        self.assertEqual(len(set(CHAPTER_TINTS)), len(CHAPTERS))
        groups = [Group(i, f'mot{i}', 'Phrase. '*1400 if i == 1 else '', '', chapter=i)
                  for i in range(1, len(CHAPTERS))]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'tints.pdf'
            export_booklet(path, groups, thematic=True, pictures=False)
            with pdf.open(path) as doc:
                starts = [page-1 for level, _, page in doc.get_toc() if level == 1][2:]
                self.assertGreater(starts[1]-starts[0], 1)
                def fills(page):
                    return {tuple(round(v*255) for v in d['fill'])
                            for d in page.get_drawings() if d['fill']}
                contents = fills(doc[1])
                for n, (first, stop) in enumerate(zip(starts, starts[1:]), 1):
                    tint = tuple(round(v*255) for v in CHAPTER_TINTS[n].rgb())
                    self.assertIn(tint, contents)
                    for i in range(first, stop):
                        self.assertIn(tint, fills(doc[i]))

    def test_reader_header_returns_to_specific_contents_page(self):
        groups = [Group(i, f'mot {i:02d}', '', '', chapter=1) for i in range(45)]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'headers.pdf'
            export_booklet(path, groups, thematic=True, pictures=False)
            with pdf.open(path) as doc:
                entries = [entry for entry in doc.get_toc() if entry[0] == 2]
                for entry, expected in ((entries[0], 1), (entries[-1], 2)):
                    page = doc[entry[2]-1]
                    heading = page.search_for('ÉMOTIONS ET SENTIMENTS')[0]
                    links = [link for link in page.get_links() if link['from'].contains(heading)]
                    self.assertEqual([link['page'] for link in links], [expected])
                    self.assertTrue(any(link['page'] == page.number for link in doc[expected].get_links()))

    def test_cover_uses_exported_collection_artwork(self):
        from unittest.mock import patch
        from PIL import Image
        groups = [Group(1, 'a', '', ''), Group(2, 'b', '', ''), Group(3, 'c', '', '')]
        collections = {1: [], 2: ['Voyage', 'Santé'], 3: ['Voyage'], 4: ['Autre']}
        with TemporaryDirectory() as folder, patch('nuance_view.PICTURES', Path(folder)):
            Image.new('RGB', (60, 30), 'red').save(groups[0].picture)
            Image.new('RGB', (60, 30), 'blue').save(groups[1].picture)
            for up in (1, 2, 4):
                path = Path(folder)/'cover.pdf'
                export_booklet(path, groups, up=up, collections=collections)
                with pdf.open(path) as doc:
                    page = doc[0]
                    rect = pdf.Rect(0, 0, page.rect.width/(2 if up > 1 else 1),
                                    page.rect.height/(2 if up == 4 else 1))
                    text = page.get_text(clip=rect)
                    self.assertIn('Santé', text)
                    self.assertEqual(text.count('Voyage'), 1)
                    self.assertNotIn('Autre', text)
                    img = next(i for i in page.get_image_info(xrefs=True) if rect.contains(pdf.Rect(i['bbox'])))
                    self.assertGreater(pdf.Pixmap(doc, img['xref']).pixel(0, 0)[2], 240)
            export_booklet(path, [groups[2]], collections=collections)
            with pdf.open(path) as doc:
                self.assertIn('Voyage', doc[0].get_text())
                self.assertFalse(doc[0].get_images())

    def test_narrow_word_cells_fit_long_terms(self):
        from booklet import definition_table
        group = Group(1, 'applaudissements', '', '', words=['grâce (de bonne)', 'bravo'])
        grid = definition_table(group, 255, 8.5, 3)
        grid.wrap(255, 400)
        for label, _, _ in grid._cellvalues[1:]:
            self.assertEqual(len(label[0].blPara.lines), 1)
        self.assertEqual(grid._cellvalues[-1][0][0].style.fontSize, 8.5)

    def test_image_presets_keep_original_and_use_binary_jpeg(self):
        from unittest.mock import patch
        from PIL import Image
        from booklet import IMAGE_PRESETS
        group = Group(1, 'mot', '', '')
        with TemporaryDirectory() as folder, patch('nuance_view.PICTURES', Path(folder)):
            Image.new('RGB', (1600, 800), 'orange').save(group.picture)
            original = group.picture.read_bytes()
            path = Path(folder)/'quality.pdf'
            sizes = {}
            for key, (width, _, _) in IMAGE_PRESETS.items():
                export_booklet(path, [group], quality=key)
                sizes[key] = path.stat().st_size
                with pdf.open(path) as doc:
                    image = doc[0].get_images()[0]
                    self.assertEqual(image[2], width)
                    self.assertEqual(image[8], 'DCTDecode')
                    self.assertEqual(image[0], doc[2].get_images()[0][0])
                self.assertEqual(group.picture.read_bytes(), original)
            self.assertLess(sizes['smallest'], sizes['subcompact'])

    def test_long_group(self):
        group = Group(1, 'grand', 'Un long passage. '*400 + 'Dernière ligne.', '')
        with TemporaryDirectory() as folder:
            path = Path(folder)/'large.pdf'
            self.assertGreater(export_booklet(path, [group], 'A4', 4, False), 4)
            with pdf.open(path) as doc:
                self.assertIn('Dernière ligne.', ''.join(page.get_text() for page in doc))

    def test_french_only(self):
        group = Group(1, 'ici', 'Résumé français.', '', english='English note.')
        with TemporaryDirectory() as folder:
            path = Path(folder)/'fr.pdf'
            export_booklet(path, [group], pictures=False, english=False)
            with pdf.open(path) as doc:
                text = ''.join(page.get_text() for page in doc)
                self.assertIn('Résumé français.', text)
                self.assertNotIn('English note.', text)

    def test_browser_columns_repeat_and_summary_follows(self):
        terms = [f'mot{i}' for i in range(42)]
        group = Group(0, terms[0], 'Mot0 est bref. Mot1 est rare.', '',
                      words=terms, english='Mot0 is short.',
                      contrasts={term: ('Distinction', 'Exemple '+term) for term in terms})
        with TemporaryDirectory() as folder:
            path = Path(folder)/'table.pdf'
            export_booklet(path, [group], pictures=False)
            with pdf.open(path) as doc:
                pages = [page.get_text() for page in doc if page.number >= 2]
                tables = [text for text in pages if 'Distinction' in text]
                self.assertGreater(len(tables), 1)
                for text in tables:
                    self.assertIn('Exemple en contexte', text)
                text = ''.join(pages)
                self.assertLess(text.index('Exemple mot41'), text.index('À retenir'))
                self.assertLess(text.index('Mot1 est rare.'), text.index('Mot0 is short.'))
