import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pymupdf as pdf
from booklet import export_booklet, sheets
from nuance_view import Group


class BookletTests(unittest.TestCase):
    def test_stack_order_and_padding(self):
        for up in (1, 2, 4):
            for n in range(1, 27):
                stacks = zip(*sheets(n, up))
                self.assertEqual([x for pile in stacks for x in pile if x is not None], list(range(n)))

    def test_all_layouts_have_working_links_and_text(self):
        groups = [Group(i, title, 'Texte français.', '', english='English note.')
                  for i, title in enumerate(('zèbre', 'âne', 'bœuf', 'chat', 'loup'))]
        with TemporaryDirectory() as folder:
            for up in (1, 2, 4):
                path = Path(folder)/f'{up}.pdf'
                n = export_booklet(path, groups, up=up, pictures=False)
                self.assertEqual(n, 7)
                with pdf.open(path) as doc:
                    depth = len(doc)
                    self.assertEqual(depth, (n + up - 1)//up)
                    self.assertEqual(doc.get_toc()[2][1], 'âne')
                    text = ''.join(page.get_text() for page in doc)
                    self.assertEqual(text.count('English note.'), len(groups))
                    self.assertIn('bœuf', text)
                    links = [link for page in doc for link in page.get_links()]
                    self.assertEqual(len(links), n + len(groups))
                    self.assertTrue(all(link['kind'] == pdf.LINK_GOTO for link in links))
                    page = doc[1]
                    for i, link in enumerate(page.get_links()[:len(groups)], start=2):
                        self.assertEqual(link['page'], i % depth)
                        slot = i // depth
                        self.assertAlmostEqual(link['to'].x, slot % 2 * page.rect.width / 2)
                        self.assertAlmostEqual(link['to'].y, slot // 2 * page.rect.height / 2)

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
