import sqlite3
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
import pymupdf

from booklet import PAPERS
from storage import initialize_schema
from visual_book import Scene, Term, Topic, load_topics
from visual_pdf import export, page_terms, plan, preview, topic_pages


class VisualEditionTests(unittest.TestCase):
    def setUp(self):
        self.db = db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        initialize_schema(db)
        db.execute("INSERT INTO categories_visuelles VALUES(1,'Corps','Body')")
        db.execute("INSERT INTO images_visuelles VALUES(10,1,'test.png',0,'Main',9,'','pus')")
        db.execute("INSERT INTO mots_visuels VALUES(10,0,'pouce','thumb','pouce')")
        db.execute("INSERT INTO mots_visuels VALUES(10,1,'ongle','nail','ongle')")
        db.commit()
        self.topic, = load_topics(db)

    def assert_portrait(self,page,paper):
        width,height = PAPERS[paper]
        self.assertEqual(page.rotation,0)
        self.assertLess(page.rect.width,page.rect.height)
        self.assertAlmostEqual(page.rect.width,width,places=2)
        self.assertAlmostEqual(page.rect.height,height,places=2)

    def test_portrait_cards_and_panel_preview(self):
        terms = [Term(i,0,'',f'mot{i}','word',file='test.png') for i in range(6)]
        topic = Topic(1,'Corps','Body',terms,[])
        page, = topic_pages(topic,terms)
        with TemporaryDirectory() as folder, patch('visual_pdf.thumbnail',return_value=Image.new('RGB',(80,80),'teal')):
            path = Path(folder)/'cards.pdf'
            export(path,[topic],full_booklet=False)
            with pymupdf.open(path) as doc:
                self.assert_portrait(doc[0],'Letter')
                words = [w for w in doc[0].get_text('words') if w[4].startswith('mot')]
                self.assertEqual([w[4] for w in words],[t.fr for t in terms])
                self.assertEqual(len({w[0] for w in words}),2)
                self.assertEqual(len({w[1] for w in words}),3)
            for up in (1,2,4):
                with Image.open(BytesIO(preview(topic,page,up))) as image:
                    self.assertEqual(image.width>image.height,up==2)

    def test_portrait_scene_labels_surround_picture(self):
        terms = [Term(i,0,'',f'mot{i}','word') for i in range(8)]
        points = [(t,i%2,60+120*(i%4),120+240*(i//4)) for i,t in enumerate(terms)]
        topic = Topic(8,'Commerces','Shops',terms,[Scene(9,'Rue',points)])
        art = Image.new('RGB',(512,512),'teal'),0,0,512
        with TemporaryDirectory() as folder, patch('visual_pdf.scene_art',return_value=art):
            path = Path(folder)/'scene.pdf'
            self.assertEqual(export(path,[topic],paper='A4',full_booklet=False),1)
            with pymupdf.open(path) as doc:
                page = doc[0]
                self.assert_portrait(page,'A4')
                picture, = page.get_image_info()
                rect = pymupdf.Rect(picture['bbox'])
                labels = [w for w in page.get_text('words') if w[4].startswith('mot')]
                self.assertCountEqual([w[4] for w in labels],[t.fr for t in terms])
                self.assertEqual(sum(w[3]<rect.y0 for w in labels),4)
                self.assertEqual(sum(w[1]>rect.y1 for w in labels),4)

    def test_scene_edits(self):
        topic = self.topic
        scene, = topic.scenes
        term = topic.terms[0]
        self.assertIs(scene.active()[0][0],term)
        term.fr = 'le pouce'
        term.illustrated = False
        topic.terms[1].included = False
        topic.add('doigt','finger','dwa')
        topic.save(self.db)
        topic, = load_topics(self.db)
        self.assertFalse(topic.scenes[0].active())
        self.assertEqual(topic.terms[0].fr,'le pouce')
        self.assertEqual(topic.terms[-1].ipa,'dwa')
        self.assertEqual(self.db.execute('SELECT mot FROM mots_visuels WHERE position=0').fetchone()[0],'pouce')
        topic.included = False
        with self.assertRaises(ValueError):
            plan([topic])

    def test_body_scene_includes_related_words_once(self):
        thumb,nail = self.topic.terms
        nail.ipa = 'ɔ̃ɡl'
        pages = topic_pages(self.topic,self.topic.terms)
        self.assertEqual(len(pages),1)
        kind,_,scene = pages[0]
        self.assertEqual(kind,'scene')
        self.assertEqual(page_terms(kind,scene),[thumb,nail])
        self.assertEqual(scene.related[thumb.uid],[nail])
        # The related word still has a destination when the illustration is omitted.
        thumb.included = False
        self.assertEqual(topic_pages(self.topic,[nail]),[('glossary','Main',[nail])])
        thumb.included = True
        self.assertEqual(topic_pages(self.topic,[thumb,nail],scenes=False),
                         [('terms','Main',[[thumb,nail]])])

    def test_keep_shop_context_and_skip_label_only_cards(self):
        shop = Term(2601,0,'pharmacie','pharmacie','pharmacy',file='2601.png')
        extra = Term(2601,1,'ordonnance','ordonnance','prescription')
        sign = Term(2601,2,'croix','croix','cross',ipa='kʁwa')
        street = Scene(9,'Rue',[(shop,0,580,819),(sign,1,760,720)])
        topic = Topic(8,'Commerces','Shops',[shop,extra,sign],[street])
        pages = topic_pages(topic,topic.terms)
        self.assertEqual([page_terms(k,d) for k,_,d in pages],[[shop,sign],[shop,extra]])
        self.assertEqual(len(topic_pages(topic,[shop,sign])),1)

    def test_shared_bike_art_and_text_glossary(self):
        parts = [Term(90000+i,0,'',fr,'',file='bike.png',cell=i)
                 for i,fr in enumerate(('selle','rails','tige de selle'))]
        word = Term(91000,0,'','taille','size',file='book.pdf',illustrated=False)
        bike = Topic(25,'Vélo','Cycling',parts+[word],[])
        pages = topic_pages(bike,bike.terms)
        self.assertEqual(pages,[('bike','',parts),('glossary','Vélo',[word])])

    def test_illustrated_booklet_and_single_page_handout(self):
        self.topic.diagrams = False
        with TemporaryDirectory() as folder, patch('visual_pdf.thumbnail',return_value=Image.new('RGB',(100,100),'teal')):
            path = Path(folder)/'visual.pdf'
            self.assertEqual(export(path,[self.topic]),5)
            with pymupdf.open(path) as doc:
                self.assertIn('Sommaire',doc[1].get_text())
                self.assertIn('Index français',doc[3].get_text())
                self.assertIn('English index',doc[4].get_text())
                self.assertTrue(doc[2].get_links())
                self.assertNotIn(b'/Sound',path.read_bytes())
            self.assertEqual(export(path,[self.topic],full_booklet=False),1)
            with pymupdf.open(path) as doc:
                self.assertEqual(len(doc),1)
                page = doc[0]
                self.assertTrue(page.get_images())
                self.assertFalse(page.annot_xrefs())
                self.assertIn('ongle',page.get_text())
                self.assertNotIn('Sommaire',page.get_text())
                self.assertNotIn('1 / 1',page.get_text())

    def test_handout_glossary_on_multiple_sheets(self):
        terms = [Term(i,0,'',f'mot{i:04}','word',illustrated=False) for i in range(121)]
        topic = Topic(1,'Corps','Body',terms,[])
        with TemporaryDirectory() as folder:
            path = Path(folder)/'handout.pdf'
            for up in (1,2,4):
                for cut in ((False,True) if up>1 else (False,)):
                    with self.subTest(up=up,cut=cut):
                        self.assertEqual(export(path,[topic],up,cut,paper='A4',full_booklet=False),5)
                        with pymupdf.open(path) as doc:
                            self.assertEqual(len(doc),(5+up-1)//up)
                            labels = []
                            for page in doc:
                                self.assert_portrait(page,'A4')
                                self.assertNotIn('Sommaire',page.get_text())
                                labels.extend(w[4] for w in page.get_text('words') if w[4].startswith('mot'))
                                for link in page.get_links():
                                    self.assertIn(link['page'],range(len(doc)))
                            self.assertCountEqual(labels,[t.fr for t in terms])

    def test_reader_and_uneven_piles(self):
        self.topic.terms[0].illustrated = False
        self.topic.terms[1].included = False
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test.pdf'
            for up,cut,count in [(1,False,5),(2,False,5),(4,False,5),(2,True,3),(4,True,2)]:
                with self.subTest(up=up,cut=cut):
                    self.assertEqual(export(path,[self.topic],up,cut),5)
                    with pymupdf.open(path) as doc:
                        self.assertEqual(len(doc),count)
                        self.assertIn('thumb',doc[4 % count].get_text())
                        for page in doc:
                            self.assert_portrait(page,'Letter')
                            self.assertNotIn('ongle',page.get_text())
                            self.assertFalse(page.get_images())
                            self.assertTrue(page.get_links())
                            for link in page.get_links():
                                self.assertIn(link['page'],range(count))
                                self.assertTrue(page.rect.contains(link['from']))
