"""Export a narrow, offline teaching catalog without copying the library or user history."""
from contextlib import closing
from pathlib import Path
import argparse

from dictionary_expressions import entries, personal


def material(db):
    from suite_data import Item, identity
    words = dict(db.execute('SELECT id,lemme FROM lexemes'))
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for e in entries(db, personal(db)):
        labels = ', '.join(words[i] for i in e.words)
        record = ('personal', e.id) if e.personal and e.original_id is None else ('original', e.original_id or e.id)
        # Source notes can contain private URLs and names. Only the headwords are exported.
        yield Item('expression', identity(*record), e.phrase, e.definition or '', e.example or '', reference=labels)
    for sid, lemma, pos, gloss, example, level, english in db.execute("""
            SELECT s.id,l.lemme,l.categorie,s.definition,s.exemple,d.niveau_cecr,
                   (SELECT group_concat(anglais,' · ') FROM traductions WHERE sens_id=s.id)
            FROM sens s JOIN lexemes l ON l.id=s.lexeme_id
            LEFT JOIN details_sens d ON d.sens_id=s.id"""):
        yield Item('vocabulary',identity(lemma,pos,sid),lemma,gloss or '',example or '',english or '',
                   ' · '.join(filter(None,(pos,level))))
    if {'groupes','explications'} <= tables:
        hidden = {row[0] for row in db.execute('SELECT groupe_id FROM nuances_masquees')} if 'nuances_masquees' in tables else set()
        for gid,title,body in db.execute("""SELECT g.id,g.titre,e.texte FROM groupes g
                JOIN explications e ON e.groupe_id=g.id WHERE trim(g.titre)<>''"""):
            if gid not in hidden:
                yield Item('nuance',identity(title,gid),title,body,reference='Nuances')
    if 'rules' in tables:
        for rid, statement, body in db.execute("""SELECT id,statement,explanation FROM rules
                WHERE lang='fr' AND trim(statement)<>''"""):
            yield Item('rule',identity('grammar',rid),statement,body or '',reference='Grammaire')
    if 'outline' in tables:
        for book, entry, title, page, section in db.execute("""SELECT DISTINCT book,entry,title,page,section
                FROM outline WHERE trim(title)<>''"""):
            # Preserve page references without redistributing scanned pages or raw OCR.
            yield Item('difficulty',identity(book,entry,section,page,title),title,
                       reference=f'{book} · p. {page}')


def export_dictionary(db, destination):
    from suite_data import export
    return export('dictionary', material(db), destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    try:
        from suite_data import readonly
    except ModuleNotFoundError:
        parser.error('Install suite-data from ../french-suite/packages/suite_data first.')
    with closing(readonly(args.source)) as db:
        db.execute('BEGIN')
        print(export_dictionary(db,args.output))


if __name__=='__main__':
    main()
