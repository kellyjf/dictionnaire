"""Build bilingual visual guides from local illustration sheets and visuals.txt."""
from pathlib import Path
import unicodedata
from reportlab import rl_config
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas
import cycling_reference as v
from cycling_reference import OUT, W, H, INK, TEAL, MUTED, text, line, jump

ART = OUT / 'visuals'
# Gutters in 240 x 360 sheet coordinates. Each column may have different breaks.
CUTS = {
    54: ([82,159],[63,122,182,242,300]),
    55: ([84,156],[70,128,185,244,302]),
    56: ([74,164],[60,120,179,243,302]),
    57: ([80,160],[63,121,181,241,301]),
    50: ([80,158],[62,126,188,254,314]),
    51: ([80,158],[74,151,220,292]),
    52: ([80,159],[66,130,185,241,306]),
    48: ([82,161],[62,124,185,252,300]),
    49: ([83,156],[60,125,187,247,301]),
    46: ([80,155],[60,121,179,242,304]),
    47: ([84,156],[62,123,180,244,306]),
    42: ([83,160],[64,124,183,245,303]),
    43: ([86,158],[70,129,192,246,300]),
    44: ([80,159],[67,127,181,232,293]),
    45: ([81,159],[65,117,178,244,306],[65,117,178,241,306],[65,117,174,249,306]),
    40: ([82,158],[68,123,177,242,300]),
    41: ([81,158],[61,125,182,245,306]),
    33: ([80,160],[69,131,191,246,307]),
    34: ([80,160],[66,132,190,256,312]),
    35: ([80,160],[74,135,181,250,308]),
    36: ([79,161],[70,124,183,242,298]),
    37: ([81,161],[59,119,180,240,299]),
    38: ([80,160],[61,123,181,249,299],[61,123,181,247,299],[61,123,181,246,299]),
    27: ([80,159],[61,118,181,240,299]),
    28: ([80,160],[59,126,188,255,306]),
    29: ([80,160],[59,129,192,260,311],[59,129,192,260,307],[59,129,192,258,311]),
    30: ([80,159],[61,121,179,234,300]),
    31: ([80,160],[64,122,179,245,298]),
    32: ([79,159],[71,136,194,250,312],[68,136,194,250,309],[68,136,192,250,309]),
    21: ([80,160], [61,126,188,256,301], [59,124,188,256,309], [61,121,190,252,312]),
    22: ([80,160], [60,122,180,256,319],[60,122,178,256,316],[59,122,180,256,313]),
    23: ([78,158], [60,128,188,247,305]),
    24: ([79,160], [59,121,180,236,303]),
    25: ([81,159], [65,127,185,246,307],[65,127,190,246,307],[65,127,185,246,307]),
    26: ([82,158], [61,121,177,236,297]),
    18: ([82,158], [61,122,181,240,302]),
    19: ([79,160], [60,124,188,246,305]),
    20: ([79,160], [60,121,179,240,299]),
    1: ([82,158], [63,128,208,263,318], [63,128,205,267,311], [63,128,208,264,310]),
    2: ([80,160], [60,120,186,249,308]),
    3: ([81,160], [57,120,191,241,305]),
    4: ([81,157], [65,119,179,238,297]),
    5: ([80,158], [61,126,187,249,300]),
    6: ([82,161], [68,133,190,239,296]),
    7: ([87,159], [63,138,191,244,302]),
    8: ([81,159], [62,121,183,240,292]),
    10: ([80,155], [61,124,180,240,301]),
    11: ([81,161], [67,138,194,250,305]),
    13: ([81,159], [62,126,190,252,305]),
    14: ([80,161], [65,132,191,252,301]),
    15: ([80,161], [64,124,180,239,301]),
    16: ([80,159], [62,121,180,242,298]),
    17: ([83,152], [60,117,178,242,302]),
    12: ([80,159], [63,126,185,239,300]),
}


CYCLING = 9

def plate_count(sheets):
    if sheets == [CYCLING]:
        return len(v.titles)-1
    return sum(1 if sheet == 39 else 3 for sheet in sheets)


# Each guide is identified by its first illustration sheet.
CHAPTERS = (
    ('Corps et santé', 'Body and health', (54, 17, 3, 4), '#DCEFEA'),
    ('Vêtements et achats', 'Clothing and shopping', (1, 2, 42, 26), '#F6E5E4'),
    ('À la maison', 'At home', (7, 6, 5, 15), '#F7EED6'),
    ('Sorties en ville', 'Around town', (8, 13, 12, 18), '#E5EBF8'),
    ('Voyages et transports', 'Travel and transport', (11, 14, 35, 33), '#E1EFF5'),
    ('Loisirs et fêtes', 'Leisure and celebrations', (16, 19, 20, 10, CYCLING), '#EBE6F4'),
)


def read_groups():
    groups = []
    for s in Path(__file__).with_name('visuals.txt').read_text().splitlines():
        if s.startswith('# '):
            ids, fr, en = s[2:].split('|')
            groups.append(([int(n) for n in ids.split(',')], [fr,en], []))
        elif s.startswith('## '):
            groups[-1][2].append((s[3:].split('|'), []))
        elif s:
            groups[-1][2][-1][1].append(s.split('|'))
    for sheets, title, pages in groups:
        if len(pages) != plate_count(sheets) or any(len(items)!=6 for _,items in pages):
            raise ValueError(f'Invalid plate count for {title[0]}')
    groups.append(([CYCLING], v.titles[0], v.reader_pages()))
    by_sheet = {group[0][0]: group for group in groups}
    order = [sheet for _, _, ids, _ in CHAPTERS for sheet in ids]
    if len(groups) != len(set(order)) or len(order) != len(groups) or set(order) != set(by_sheet):
        raise ValueError('Each visual guide must appear in exactly one chapter')
    return [by_sheet[sheet] for sheet in order]


def artwork_sheet(sheet, item):
    # Complementary poses from the two gesture sheets, three of each per plate.
    if sheet == 51 and item >= 15:
        return 53
    return 27 if sheet == 17 and item % 2 else sheet


def illustration(sheet, item, cx, cy, width, height):
    sheet = artwork_sheet(sheet, item)

    if sheet == CYCLING:
        v.c.drawImage(str(v.CYCLING/'bike.png'),cx-width/2,H-cy-height/2,width,height,
                      preserveAspectRatio=True,anchor='c')
        return
    if sheet == 53:
        v.six_cell('0053', item % 3, cx, cy, width, height, [0,76,160,240], [0,80])
        return
    if sheet == 39:
        v.six_cell('0039', item, cx, cy, width, height, [0,79,162,240], [0,81,160])
        return
    a,u,b,w = cell_box(sheet, item)
    scale = min(width/(b-a), height/(w-u))
    x, y = cx-(a+b)*scale/2, cy-(u+w)*scale/2
    v.picture(f'{sheet:04}', x, y, 240*scale, 360*scale,
              (x+a*scale, y+u*scale, x+b*scale, y+w*scale))


def cell_box(sheet, item):
    """Bounds in the original 240 × 360 artwork coordinates."""
    row, col = divmod(item, 3)
    xs, *ys = CUTS[sheet]
    if sheet == 45 and row == 5:
        xs = [81,155]
    if sheet == 37 and row == 3:
        xs = [78,161]
    if sheet == 28 and row == 5:
        xs = [76,157]
    if sheet == 29 and row == 5:
        xs = [80,157]
    if sheet == 31:
        xs = [80,157]
    if sheet == 32 and row == 3:
        xs = [79,156]
    if sheet == 23 and row == 5:
        xs = [75,158]
    if sheet == 26 and row == 2:
        xs = [84,158]
    if sheet == 14:
        xs = [[90,161],[86,161],[80,161],[77,167],[80,161],[80,161]][row]
    if sheet == 16 and row == 5:
        xs = [80,150]
    if sheet == 7:
        xs = [89 if row == 0 else 79 if row == 4 else 84, 159]
    if sheet == 12 and row == 5:
        xs = [80, 156]
    a, b = [0, *xs, 240][col:col+2]
    u, w = [0, *ys[col % len(ys)], 360][row:row+2]
    return a,u,b,w


def header(n, total, title, section, level=0, *, outline=True, contents=0, bookmark=None):
    fr, en = title
    key = f'plate{n}'
    v.c.bookmarkPage(key)
    if outline:
        v.c.addOutlineEntry(bookmark or fr, key, level=level)
    text(34,28,section.upper(),'B',12,TEAL)
    text(1086,28,'FRANÇAIS    /    ENGLISH','B',11,TEAL,'right')
    text(34,65,fr,'B',29)
    text(50+v.pdfmetrics.stringWidth(fr,'B',29),65,'|   '+en,'I',20,MUTED)
    line(34,77,1086,77,INK,1)
    line(34,754,1086,754)
    if n != contents:
        jump(contents,25,10,800,65)
        jump(contents,25,755,120,42)
    elif contents:
        jump(0,25,755,190,42)
    text(34,778,'SOMMAIRE' if n != contents else ('‹   COUVERTURE' if contents else 'PLANCHES ILLUSTRÉES'),'B',13,TEAL)
    if n:
        for k, label in [(-1,'‹   Précédent'),(1,'Suivant   ›')]:
            if n+k < total:
                x = 560+k*78
                text(x,778,label,'B',15,TEAL,'center')
                jump(n+k,x-60,757,120,40)
    text(1086,778,f'{n+1}   /   {total}','B',14,INK,'right')


def index_links(french, english):
    for x, start, label in [(820, french, 'INDEX FR'), (919, english, 'INDEX EN')]:
        text(x,778,label,'B',13,TEAL)
        jump(start,x-9,756,90,40)


def index_key(term):
    value = term.casefold().replace('œ','oe')
    return ''.join(c for c in unicodedata.normalize('NFD',value) if c.isalnum())


def draw_index(entries, start, total, title, french, english, contents=0):
    entries.sort(key=lambda pair: index_key(pair[0]))
    for offset in range(0,len(entries),100):
        rows = entries[offset:offset+100]
        header(start+offset//100,total,title,rows[0][0]+'   —   '+rows[-1][0],
               outline=(offset == 0), contents=contents)
        for i,(term,n) in enumerate(rows):
            x,y = 34+266*(i//25),112+25*(i%25)
            size = min(15, 15*208/max(1,v.pdfmetrics.stringWidth(term,'R',15)))
            text(x,y,term,'R',size)
            text(x+238,y,str(n+1),'B',14,TEAL,'right')
            jump(n,x,y-17,248,24)
        index_links(french,english)
        v.c.showPage()


def plate_starts(groups):
    """Zero-based first illustrated page for each topic, shared with the catalog."""
    openings = {ids[0] for _, _, ids, _ in CHAPTERS}
    combined = len(groups) > 1
    page = 2 if combined else 1
    for sheets, _, plates in groups:
        if combined and sheets[0] in openings:
            page += 1
        yield page
        page += len(plates)


def cover():
    v.c.bookmarkPage('plate0')
    v.c.addOutlineEntry('La vie quotidienne', 'plate0')
    v.c.drawImage(str(ART / 'la_vie_quotidienne.png'), 0, 0, W, H)
    ocean = v.HexColor('#10595B')
    rust = v.HexColor('#AD472B')
    text(W/2, 76, 'D I C T I O N N A I R E    V I S U E L', 'B', 17, rust, 'center')
    text(W/2, 163, 'La vie quotidienne', 'Times-Bold', 86, ocean, 'center')
    text(W/2, 216, 'Everyday life', 'Times-Italic', 39, rust, 'center')
    text(W/2, 268, 'Français   ·   English', 'R', 21, ocean, 'center')
    jump(1, 0, 0, W, H)
    v.c.showPage()


def divider(groups, starts, first, chapter, total, french, english):
    fr, en, ids, tint = CHAPTERS[chapter]
    n = starts[first]-1
    header(n, total, ('La vie quotidienne', 'Everyday life'),
           f'Chapitre {chapter+1:02}    /    Chapter {chapter+1:02}', contents=1, bookmark=fr)
    v.c.setFillColor(v.HexColor(tint))
    v.c.rect(0, H-277, W, 199, stroke=0, fill=1)
    text(44, 226, f'{chapter+1:02}', 'B', 136, TEAL)
    text(254, 179, fr, 'B', 56)
    text(256, 229, en, 'I', 31, MUTED)
    for j in range(len(ids)):
        i = first+j
        sheets, topic, pages = groups[i]
        width = 1056/len(ids)
        x = 32+width*(j+.5)
        illustration(sheets[0], 0, x, 419, width-29, 191)
        for title, font, size, y, color in [(topic[0], 'B', 20, 563, INK),
                                            (topic[1], 'I', 17, 623, MUTED)]:
            for k, part in enumerate(simpleSplit(title, font, size, width-19)):
                text(x, y+k*(size+3), part, font, size, color, 'center')
        text(x, 700, f'{starts[i]+1} – {starts[i]+len(pages)}    ›', 'B', 18, TEAL, 'center')
        jump(starts[i], x-width/2+3, 307, width-6, 410)
    index_links(french, english)
    v.c.showPage()


def build(groups, filename):
    v.ART = ART
    v.c = Canvas(str(OUT/filename), pagesize=(W,H), pageCompression=1)
    single = len(groups)==1
    title = groups[0][1] if single else ('La vie quotidienne','Everyday life')
    v.c.setTitle(' · '.join(title))
    starts = list(plate_starts(groups))
    first_index = starts[-1] + len(groups[-1][2])
    count = sum(len(items)*(1 if sheets == [CYCLING] else 3)
                for sheets,_,pages in groups for _,items in pages)
    index_pages = (count+99)//100
    contents = 0 if single else 1
    if not single:
        cover()
    english_start = first_index + index_pages
    total = english_start + index_pages
    header(contents,total,title,'Dictionnaire visuel',contents=contents,
           bookmark=None if single else 'Sommaire')
    text(34,105,'TABLE DES MATIÈRES','B',17,TEAL)
    french, english = [], []
    chapter_starts = {ids[0]: (fr, en, tint) for fr, en, ids, tint in CHAPTERS}
    chapter = -1
    for i,(sheets,topic,pages) in enumerate(groups):
        if single:
            for j,(name,entries) in enumerate(pages):
                if len(pages) in (9,12):
                    columns = len(pages)//3
                    width = 1062 / columns
                    x,y = 29+width*(j%columns+.5), 182+180*(j//columns)
                    illustration(sheets[j//3],6*(j%3),x,y,153,104)
                    text(x,y+78,f'{j+2:02}   '+name[0],'B',18,INK,'center')
                    text(x,y+99,name[1],'I',16,MUTED,'center')
                    jump(j+1,x-width/2+3,y-58,width-6,168)
                    continue
                if len(pages)>3:
                    columns = 2 if len(pages)==4 else 3
                    x = 560 + 355*(j%columns - (columns-1)/2)
                    y = 218 + 248*(j//columns)
                    illustration(sheets[j//3],6*(j%3),x,y,195,145)
                    text(x,y+98,name[0],'B',20,INK,'center')
                    text(x,y+120,name[1],'I',17,MUTED,'center')
                    text(x,y+146,f'{j+2:02}','B',15,TEAL,'center')
                    jump(j+1,x-170,y-81,340,235)
                    continue
                x = 205+355*j
                illustration(sheets[0],6*j,x,316,292,265)
                text(x,510,name[0],'B',22,INK,'center')
                text(x,537,name[1],'I',18,TEAL,'center')
                text(x,590,f'0{j+2}','B',16,MUTED,'center')
                jump(j+1,x-170,140,340,490)
        else:
            if sheets[0] in chapter_starts:
                chapter += 1
                fr, en, tint = chapter_starts[sheets[0]]
                x, top = 34 + 535*(chapter//3), 119 + 180*(chapter%3)
                v.c.setFillColor(v.HexColor(tint))
                v.c.roundRect(x,H-top-29,516,29,6,stroke=0,fill=1)
                text(x+10,top+20,f'{chapter+1:02}', 'B',14,TEAL)
                text(x+44,top+20,fr,'B',17)
                text(x+505,top+20,en,'I',14,MUTED,'right')
                jump(starts[i]-1,x,top,516,29)
                row = 0
            step = 32 if len(CHAPTERS[chapter][2]) > 4 else 36
            y = top+48+row*step
            illustration(sheets[0],0,x+34,y,48,32)
            text(x+70,y-1,topic[0],'B',16)
            text(x+70,y+13,topic[1],'I',13,MUTED)
            text(x+504,y+5,str(starts[i]+1),'B',15,TEAL,'right')
            jump(starts[i],x,y-step/2,516,step)
            row += 1
    for x, start, label in [(34,first_index,'Index français'), (569,english_start,'English index')]:
        text(x+258,686,f'{label}   A–Z    ·    {start+1}','B',19,TEAL,'center')
        jump(start,x,659,516,40)
    text(34,720,'m.  masculin     /     f.  féminin     /     pl.  pluriel','R',15,MUTED)
    text(1086,720,'Illustrations originales générées par IA','I',14,MUTED,'right')
    v.c.showPage()
    for i,(sheets,topic,pages) in enumerate(groups):
        for j,(name,entries) in enumerate(pages):
            n = starts[i]+j
            if not single and not j:
                if sheets[0] in chapter_starts:
                    divider(groups, starts, i, list(chapter_starts).index(sheets[0]), total, first_index, english_start)
                v.c.bookmarkPage(f'group{i}')
                v.c.addOutlineEntry(topic[0],f'group{i}',level=1,closed=True)
            header(n,total,name,topic[0],0 if single else 2,contents=contents)
            if sheets == [CYCLING]:
                v.ART = v.CYCLING
                try:
                    v.reader_body(j+1,entries,starts[i])
                finally:
                    v.ART = ART
                for fr,en,_,_ in entries:
                    french.append((fr,n))
                    english.append((en,n))
                index_links(first_index,english_start)
                v.c.showPage()
                continue
            assert len(entries)==6
            for k,(fr,en,detail,a,b,c,d,ipa) in enumerate(entries):
                x,y = 206+354*(k%3), 88+325*(k//3)
                illustration(sheets[j//3],(j%3)*6+k,x,y+66,255,128)
                text(x,y+151,fr,'B',19,INK,'center')
                text(x,y+172,f'/{ipa}/','IPA',15,MUTED,'center')
                text(x,y+193,en,'I',16,TEAL,'center')
                for z,s in enumerate(simpleSplit(detail,'R',15,286)):
                    text(x,y+216+z*17,s,'R',15,MUTED,'center')
                for offset, (term, gloss) in enumerate(((a,b),(c,d))):
                    yy = y+261+offset*22
                    size = 16
                    while (v.pdfmetrics.stringWidth(term,'B',size)
                           + v.pdfmetrics.stringWidth(gloss,'I',size) > 294):
                        size -= .5
                    text(x-152,yy,term,'B',size)
                    text(x+152,yy,gloss,'I',size,TEAL,'right')
                french.extend([(fr,n),(a,n),(c,n)])
                english.extend([(en,n),(b,n),(d,n)])
            line(34,406,1086,406,v.HexColor('#CFDAD7'))
            index_links(first_index, english_start)
            v.c.showPage()
    draw_index(french, first_index, total, ('Index français','French index'), first_index, english_start, contents)
    draw_index(english, english_start, total, ('English index','Index anglais'), first_index, english_start, contents)
    v.c.save()


def compact_reader(source, destination, quality=82):
    """Recompress embedded pictures without rasterizing text or changing pagination."""
    import pymupdf
    if source.resolve() == destination.resolve():
        raise ValueError('The full and compact readers need separate paths')
    with pymupdf.open(source) as doc:
        doc.rewrite_images(quality=quality)
        doc.save(destination, garbage=3, deflate=True)
    for path in (source, destination):
        print(f'{path.name} · {path.stat().st_size / 1_000_000:.1f} MB', flush=True)


if __name__=='__main__':
    rl_config.useA85 = 0
    v.fonts_init()
    font = Path('/System/Library/Fonts/Supplemental/Arial.ttf')
    if not font.exists():
        font = next(Path('/usr/share/fonts').rglob('DejaVuSans.ttf'))
    v.pdfmetrics.registerFont(v.TTFont('IPA',str(font)))
    groups = read_groups()
    for group in groups:
        if group[0] == [CYCLING]:
            continue  # Standalone cycling reader has its own illustrated contents.
        build([group],f'Visuel - {group[1][0]}.pdf')
    reader = OUT/'Visuel - La vie quotidienne.pdf'
    build(groups,reader.name)
    compact_reader(reader, reader.with_stem(reader.stem+' - Compact'))
