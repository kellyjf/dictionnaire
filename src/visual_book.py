"""Editable visual editions. Keep the imported catalog and its PDF destinations intact."""
from collections import defaultdict
from dataclasses import dataclass, field
import json
from pathlib import Path
from visual_catalog import ROOT, key, page_mapping


@dataclass
class Term:
    image: int
    pos: int
    original: str
    fr: str
    en: str
    ipa: str = ''
    example: str = ''
    file: str = ''
    cell: int = 0
    page: int = 0
    heading: str = ''
    included: bool = True
    illustrated: bool = True
    custom: str = ''

    @property
    def uid(self):
        return f'{self.image}/{self.pos}'

    @property
    def has_thumbnail(self):
        return bool(self.custom or (not self.pos and self.file and not self.file.endswith('.pdf')))


@dataclass
class Scene:
    number: int
    title: str
    points: list
    related: dict = field(default_factory=dict)

    def active(self):
        return [p for p in self.points if p[0].included and p[0].illustrated and not p[0].custom]


@dataclass
class Topic:
    id: int
    title: str
    english: str
    terms: list
    scenes: list
    included: bool = True
    diagrams: bool = True

    def add(self, fr, en='', ipa=''):
        image = min([0]+[t.image for t in self.terms])-1
        term = Term(image, 0, '', fr, en, ipa, illustrated=False)
        self.terms.append(term)
        return term

    def save(self, db):
        edits = {t.uid: [t.fr,t.en,t.ipa,t.example,t.included,t.illustrated,t.custom]
                 for t in self.terms}
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS editions_visuelles (
                categorie_id INTEGER PRIMARY KEY, incluse INTEGER, scenes INTEGER, mots TEXT)""")
            db.execute("INSERT OR REPLACE INTO editions_visuelles VALUES(?,?,?,?)",
                       (self.id,self.included,self.diagrams,json.dumps(edits,ensure_ascii=False)))


# Additional scene labels with stable keys, independent of imported sheet IDs.
EXTRA = {
    6: [('lunettes de soleil f. pl.', 'sunglasses', 'lynɛt də sɔlɛj'), ('ceinture f.', 'belt', 'sɛ̃tyʁ')],
    7: [('parfum m.', 'perfume', 'paʁfœ̃')],
    10: [('table de cuisson f.', 'cooktop', 'tabl də kɥisɔ̃')],
    19: [('pare-brise m.', 'windshield', 'paʁbʁiz'), ('phare m.', 'headlight', 'faʁ'),
         ('rétroviseur m.', 'side mirror', 'ʁetʁɔvizœʁ'), ('portière f.', 'car door', 'pɔʁtjɛʁ'),
         ('roue f.', 'wheel', 'ʁu')],
    20: [('lampe f.', 'lamp', 'lɑ̃p')],
}


SCENE_IPA = {
    'omoplate':'ɔmɔplat', "tendon d'achille":'tɑ̃dɔ̃ daʃil', 'petit orteil':'pəti tɔʁtɛj',
    'tête':'tɛt', 'main':'mɛ̃', 'chignon':'ʃiɲɔ̃', 'dos':'do', 'majeur':'maʒœʁ',
    'annulaire':'anylɛʁ', 'auriculaire':'oʁikylɛʁ', 'bouche':'buʃ', 'cou-de-pied':'ku də pje',
    'paume':'pom', 'coude':'kud', 'être assis':'ɛtʁ asi', 'flacon-pompe':'flakɔ̃ pɔ̃p',
    'congélateur':'kɔ̃ʒelatœʁ', 'plan de travail':'plɑ̃ də tʁavaj', 'manche':'mɑ̃ʃ', 'couvercle':'kuvɛʁkl',
}


def load_topics(db):
    topics = {i: Topic(i,fr,en,[],[]) for i,fr,en in db.execute(
        'SELECT id,titre,anglais FROM categories_visuelles ORDER BY id')}
    pages = page_mapping(db.execute("SELECT min(page_pdf) FROM images_visuelles").fetchone()[0])
    for cid,image,pos,fr,en,ipa,example,file,cell,page,heading in db.execute("""
        SELECT i.categorie_id,i.id,m.position,m.mot,m.anglais,i.api,i.exemple,i.fichier,
               i.cellule,i.page_pdf,i.rubrique FROM images_visuelles i
        JOIN mots_visuels m ON i.id=m.image_id ORDER BY i.page_pdf,i.cellule,m.position"""):
        topics[cid].terms.append(Term(image,pos,key(fr),fr,en,ipa if not pos else '',
                                      example if not pos else '',file,cell,pages.get(page,page),heading,
                                      illustrated=not pos and not file.endswith('.pdf')))
    labels = defaultdict(dict)
    for cid,topic in topics.items():
        if not topic.terms:
            continue
        for n,(fr,en,ipa) in enumerate(EXTRA.get(cid, [])):
            topic.terms.append(Term(1000000+n,0,key(fr),fr,en,ipa))
        for t in sorted(topic.terms, key=lambda t:t.pos):
            labels[cid].setdefault(t.original,t)
    lines = Path(__file__).with_name('visual_scenes.txt').read_text(encoding='utf8').splitlines()
    for n,line in enumerate(line for line in lines if line and not line.startswith('#')):
        cid,title,*sides = line.split('|')
        topic = topics.get(int(cid))
        if not topic:
            continue
        points = []
        for side,items in enumerate(sides):
            for item in items.split(';'):
                word,coords = item.split(':')
                term = labels[topic.id].get(key(word))
                if term:
                    x,y = map(int,coords.split(','))
                    term.ipa = term.ipa or SCENE_IPA.get(term.original, "")
                    term.illustrated = True
                    points.append((term,side,x,y))
        if points:
            topic.scenes.append(Scene(n,title,points))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='editions_visuelles'").fetchone():
        for cid,selected,diagrams,raw in db.execute('SELECT * FROM editions_visuelles'):
            if cid not in topics:
                continue
            topic = topics[cid]
            topic.included,topic.diagrams = bool(selected),bool(diagrams)
            by_id = {t.uid:t for t in topic.terms}
            for uid,values in json.loads(raw).items():
                t = by_id.get(uid)
                if not t and uid.startswith('-'):
                    t = Term(int(uid.split('/')[0]),0,'','','')
                    topic.terms.append(t)
                if t:
                    t.fr,t.en,t.ipa,t.example,t.included,t.illustrated,t.custom = values
    return list(topics.values())
