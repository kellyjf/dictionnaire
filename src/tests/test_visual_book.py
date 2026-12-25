import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf

from storage import initialize_schema
from visual_book import Scene, Term, Topic, load_topics
from visual_pdf import export, page_terms, plan, topic_pages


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
                            self.assertNotIn('ongle',page.get_text())
                            self.assertFalse(page.get_images())
                            self.assertTrue(page.get_links())
                            for link in page.get_links():
                                self.assertIn(link['page'],range(count))
                                self.assertTrue(page.rect.contains(link['from']))
