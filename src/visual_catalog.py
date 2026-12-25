"""Index the combined visual reader in the local dictionary after a rebuild."""
from functools import lru_cache
from pathlib import Path
import re
import sqlite3
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / 'exports/Visuel - La vie quotidienne.pdf'


def label(term):
    return re.sub(r' [mf]\.(?: ou f\.| pl\.)?$', '', term)


def key(term):
    return label(term).strip().casefold().replace("’", "'")


def populate(db, groups, doc):
    from visual_guides import CYCLING, artwork_sheet, plate_starts
    with db:
        db.execute('DELETE FROM categories_visuelles')
        starts = list(plate_starts(groups))
        for category, (sheets, title, sections) in enumerate(groups, 1):
            db.execute('INSERT INTO categories_visuelles VALUES(?,?,?)', (category,*title))
            for j, (heading, items) in enumerate(sections):
                page = starts[category-1] + j + 1
                lines = doc[page-1].get_text().splitlines()
                if sheets == [CYCLING]:
                    # A callout or glossary row has one term, unlike a three-term picture.
                    source = ('cycling/bike.png' if j < 3 else
                              'cycling/winter.png' if j == 5 else
                              'cycling/gear.png' if j < 7 else
                              'visuals/0009.png' if j < 10 else PDF.name)
                    for k,(fr,en,example,ipa) in enumerate(items):
                        if fr not in lines or f'/{ipa}/' not in lines:
                            raise ValueError(f'Rebuild cycling page {page}: {fr}')
                        cell = j*100+k
                        image = CYCLING*10000+cell
                        db.execute('INSERT INTO images_visuelles VALUES(?,?,?,?,?,?,?,?)',
                                   (image,category,f'exports/{source}',cell,heading[0],page,example,ipa))
                        db.execute('INSERT INTO mots_visuels VALUES(?,?,?,?,?)',
                                   (image,0,fr,en,key(fr)))
                    continue
                for k, (fr,en,example,a,b,c,d,ipa) in enumerate(items):
                    if any(s not in lines for s in (fr,a,c,f'/{ipa}/')):
                        raise ValueError(f'Rebuild reader before indexing page {page}: {fr}')
                    cell = (j%3)*6+k
                    sheet = artwork_sheet(sheets[j//3],cell)
                    if sheet == 53:
                        cell %= 3
                    image = sheet*100+cell
                    db.execute('INSERT INTO images_visuelles VALUES(?,?,?,?,?,?,?,?)',
                               (image,category,f'exports/visuals/{sheet:04}.png',cell,
                                heading[0],page,example,ipa))
                    for pos,(term,gloss) in enumerate(((fr,en),(a,b),(c,d))):
                        db.execute('INSERT INTO mots_visuels VALUES(?,?,?,?,?)',
                                   (image,pos,term,gloss,key(term)))


@lru_cache(maxsize=1)
def _legacy_pages(path, modified):
    """Legacy catalogs numbered the plates consecutively starting at page 2."""
    import pymupdf
    with pymupdf.open(path) as doc:
        return {n: page for n, page in enumerate(
            (page for level, _, page in doc.get_toc() if level == 3), 2)}


def page_mapping(first_page):
    if first_page == 2:
        try:
            return _legacy_pages(PDF, PDF.stat().st_mtime_ns)
        except (OSError, RuntimeError, ValueError):
            pass
    return {}


def matches(db, *terms):
    keys = {key(t) for t in terms if t}
    for term in list(keys):
        keys.update(key(row[0]) for row in db.execute(
            'SELECT forme FROM formes_flechies f JOIN lexemes l ON l.id=f.lexeme_id WHERE l.lemme=?',
            (term,)))
        if len(term)>3:
            keys.add(term[:-1] if term.endswith('s') else term+'s')
    hits = set()
    for token in keys:
        if not token:
            continue
        # Include compound headwords such as lunettes de natation.
        prefix = token+' ' if len(token)>2 and token not in {'les','des','une','sur','aux','par','ses','son'} else None
        hits.update(tuple(row) for row in db.execute("""
            SELECT i.page_pdf, c.titre, i.rubrique, m.mot FROM mots_visuels m
            JOIN images_visuelles i ON i.id=m.image_id
            JOIN categories_visuelles c ON c.id=i.categorie_id
            WHERE m.cle=? OR (m.cle>=? AND m.cle<?)""",
            (token,prefix,token+'!')))
    pages = {r[0] for r in hits}
    categories = db.execute("""SELECT c.titre,min(i.page_pdf)
            FROM categories_visuelles c JOIN images_visuelles i ON c.id=i.categorie_id
            GROUP BY c.id""").fetchall()
    for category,page in categories:
        if page not in pages and keys.intersection(key(category).split()):
            if not any(r[1]==category for r in hits) and any(len(k)>3 for k in keys.intersection(key(category).split())):
                hits.add((page,category,category,category))
    if hits:
        mapping = page_mapping(min((page for _, page in categories), default=None))
        hits = {(mapping.get(page, page), *rest) for page, *rest in hits}
    return sorted(hits)


if __name__ == '__main__':
    import pymupdf
    from visual_guides import read_groups
    from storage import initialize_schema
    db_path = ROOT/'data/dictionnaire.db'
    with pymupdf.open(PDF) as doc, closing(sqlite3.connect(db_path.as_uri()+'?mode=rw',uri=True)) as db:
        initialize_schema(db)
        populate(db,read_groups(),doc)
        print(db.execute('SELECT count(*) FROM mots_visuels').fetchone()[0], 'terms indexed')
