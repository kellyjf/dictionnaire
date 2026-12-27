"""Paginate an audience-specific meeting packet, then impose it with the booklet planners."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from math import ceil

from PIL import Image, ImageDraw
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

from booklet import (CHAPTER_TINTS, IMAGE_PRESETS, INK, PAPERS, RULE, TEAL,
                     photo, reader_sheets, sheets, sort_key)
from mission_lessons import projection

ROLES = {'speaker': 'Prise de parole', 'partner': 'Partenaire', 'teacher': 'Animation'}
CUES = {
    'speaker': 'Commence avec un seul mot. Développe ton idée, puis retourne la fiche et parle librement. Tu peux inventer les détails.',
    'partner': 'Garde ta fiche pour toi. Pose une question, reformule le projet et demande confirmation. Attends la réponse avant de proposer un changement.',
    'teacher': 'Distribuer les fiches séparément. Former des binômes. Distinguer la réussite de la mission et la production sans aide. Garder les observations anonymes.',
}
LABELS = {'prompt':'Point de départ', 'partner':'Réservé au partenaire',
          'key':'Repère de correction', 'reference':'Référence', 'facilitator':'Animation'}
W,H = 306,396
M = 21
WIDTH = W-2*M


@dataclass
class Page:
    heading: str
    chapter: int
    blocks: list = field(default_factory=list)
    used: int = 0
    toc: int = 1


@dataclass
class Layout:
    pages: list
    sheets: list
    bookmarks: list
    up: int
    cut: bool
    packet: dict


def lines(text, width, font, size):
    # Split even a single very long word. Keep French ligatures and accents.
    for section in text.splitlines():
        line = ''
        words = []
        for word in section.split():
            if words and (word in ('?', '!', '»', '%', ':', '·') or words[-1].endswith('«')):
                words[-1] += ' '+word
            else:
                words.append(word)
        for word in words:
            trial = (line+' '+word).strip()
            if stringWidth(trial,font,size) <= width:
                line = trial
                continue
            if line:
                yield line
            line = ''
            for char in word:
                if stringWidth(line+char,font,size)>width:
                    yield line
                    line = ''
                line += char
        if line:
            yield line


def plan(packet, audience, up=1, cut=False, english=False):
    if up not in (1,2,4) or (cut and up==1) or not packet['steps']:
        raise ValueError('Choisissez une activité et un format valide.')
    doc = projection(packet,audience)
    pages = [Page('Missions',0),Page('Sommaire',0)]
    bookmarks = [('Missions',0,0),('Sommaire',1,0)]
    # Fourteen rows leave space for an index link on each contents page.
    for i in range(1,ceil((len(doc['steps'])+1)/14)):
        pages.append(Page('Sommaire',0))
    starts = {1,len(pages)}
    entries = []
    index = []
    page = None

    def continuation():
        nonlocal page
        heading = page.heading
        if page.chapter and not heading.endswith('suite'):
            heading += '    /    suite'
        page = Page(heading,page.chapter,toc=page.toc)
        pages.append(page)

    def add(text, font='Helvetica', size=12, color=INK, gap=7, target=None):
        nonlocal page
        for line in lines(text,WIDTH,font,size):
            if page.used + size*1.25 > H-95:
                continuation()
            page.used += size*1.25
            page.blocks.append((line,font,size,color,page.used,target))
        page.used += gap

    page = Page('Mode d’emploi',0)
    pages.append(page)
    bookmarks.append((page.heading,len(pages)-1,0))
    entries.append((page.heading,len(pages)-1,0,''))
    add(ROLES[audience],'Times-Bold',21,TEAL)
    add(CUES[audience],size=13,gap=15)
    add('À la fin de l’échange','Helvetica-Bold',12,TEAL)
    add('Quel est le projet ? Quelle est la première étape ? À quelle condition la décision pourrait-elle changer ?')
    add('Chacun peut choisir ses propres mots ou demander de l’aide.',size=11)
    if cut:
        add('Imprimer au recto. Couper sans inverser les feuilles. Empiler les piles de gauche à droite, rangée du haut puis du bas.', 'Helvetica-Bold',10,TEAL)

    elapsed = 0
    for n,s in enumerate(doc['steps'],1):
        start = len(pages)
        if n in (1,4,6):
            starts.add(start)
        chapter = 1 if n<4 else 2 if n<6 else 3
        title = s['title']
        entries.append((title,start,chapter,f'{elapsed:02d}–{elapsed+s["minutes"]:02d}'))
        elapsed += s['minutes']
        index.append((title,start))
        page = Page(f'{n:02d}    /    {s["minutes"]} min',chapter,toc=1+n//14)
        pages.append(page)
        bookmarks.append((title,start,0 if n in (1,4,6) else 1))
        dense = len(s['items'])>=4 or (english and len(s['items'])>=2)
        add(title,'Times-Bold',18 if dense else 21,TEAL)
        add(s['prompt'],size=11 if dense else 13)
        if english and s['support']:
            add(s['support'],'Helvetica-Oblique',10,HexColor('#475d75'))
        for x in s['items']:
            size = 10.5 if dense else 12
            needed = 22 + len(list(lines(x['fr'],WIDTH,'Helvetica',size)))*size*1.25
            if english and x['en']:
                needed += 7 + len(list(lines(x['en'],WIDTH,'Helvetica-Oblique',10)))*12.5
            if page.used + min(needed, H-115) > H-95 and page.used:
                continuation()
            if x['role'] in ('prompt','reference'):
                labels = x['fr'].split(' · ')
                if len(labels)==2:
                    labels = labels[:1]
                for label in labels:
                    index.append((label,len(pages)-1))
            add(LABELS[x['role']].upper(),'Helvetica-Bold',9,TEAL,3)
            add(x['fr'],size=size,gap=4 if dense else 7)
            if english and x['en']:
                add(x['en'],'Helvetica-Oblique',10,HexColor('#475d75'))

    first_index = len(pages)
    starts.add(first_index)
    page = Page('Index',0)
    pages.append(page)
    bookmarks.append(('Index',first_index,0))
    add('Index des activités et des mots','Times-Bold',16,TEAL,7)
    for label,number in sorted(set(index), key=lambda item:(sort_key(item[0]),item[1])):
        add(f'{number+1:02d}    {label}',size=9.5,color=TEAL,gap=1,target=number)
    for i,(label,num,chapter,when) in enumerate(entries):
        pages[1+i//14].blocks.append((label,num,chapter,when))
    for contents in pages[1:1+ceil(len(entries)/14)]:
        contents.blocks.append(('Index',first_index,0,''))
    imposed = sheets(len(pages),up) if cut else reader_sheets(len(pages),up,starts)
    return Layout(pages,[list(s) for s in imposed],bookmarks,up,cut,doc)


def postcard(quality):
    """Original travel illustration. Only the embedded copy is resampled."""
    image = Image.new('RGB',(1560,900),'#CDE8EA')
    pen = ImageDraw.Draw(image)
    pen.ellipse((1040,85,1330,375),fill='#F9B74B')
    for color,points in [
        ('#84B7B7',[(0,280),(200,100),(600,500),(900,240),(1100,440),(1560,210)]),
        ('#337A80',[(0,340),(200,415),(450,270),(780,600),(1240,345),(1560,470)]),
        ('#155362',[(0,480),(380,650),(750,585),(1130,750),(1560,460)])]:
        pen.polygon(points+[(1560,900),(0,900)],fill=color)
    pen.rectangle((0,535,1560,582),fill='#FCF4DA')
    for x in range(-20,1600,220):
        pen.rectangle((x,570,x+25,900),fill='#FCF4DA')
        pen.arc((x,556,x+245,840),180,360,fill='#FCF4DA',width=25)
    for x in (300,525,750):
        pen.rounded_rectangle((x,449,x+218,534),radius=12,fill='#E87041')
        for i in range(5):
            pen.rounded_rectangle((x+12+i*41,463,x+40+i*41,494),radius=4,fill='#FFF5DA')
    pen.polygon([(954,449),(1010,449),(1095,534),(950,534)],fill='#E87041')
    pen.rectangle((0,849,1560,900),fill='#104658')
    stream = BytesIO()
    image.save(stream,format='PNG')
    stream.seek(0)
    return photo(stream,quality)


def link(canvas, dest, box):
    canvas.linkRect('',f'p{dest}',box,relative=1,thickness=0)


def draw(c, layout, n, w, h, quality):
    info = layout.packet
    role = ROLES[info['audience']]
    if not n:
        c.setFillColor(HexColor('#113a48'))
        c.rect(0,0,w,h,fill=1,stroke=0)
        c.setFillColor(HexColor('#FFFFFF'))
        c.setFont('Helvetica-Bold',min(w*.037,h*.045))
        c.drawString(.08*w,h*.90,'MISSIONS     /     CONVERSATION')
        c.setFont('Times-Bold',min(w*.086,h*.103))
        c.drawString(.08*w,h*.76,'L’année prochaine')
        c.setFont('Helvetica',min(w*.048,h*.06))
        c.drawString(.08*w,h*.67,role)
        c.drawImage(postcard(quality),0,h*.13,w,h*.465,preserveAspectRatio=True,anchor='c')
        c.setFont('Helvetica-Bold',min(w*.033,h*.045))
        c.drawString(.08*w,h*.059,f'{info["minutes"]} min     /     Édition {info["number"]}')
        c.drawRightString(.92*w,h*.059,'Sommaire  >')
        link(c,1,(0,0,w,h))
        return
    page = layout.pages[n]
    scale = min(w/W,h/H)
    c.translate((w-W*scale)/2,(h-H*scale)/2)
    c.scale(scale,scale)
    c.setFillColor(CHAPTER_TINTS[page.chapter+1])
    c.rect(0,H-40,W,40,stroke=0,fill=1)
    c.setFillColor(TEAL)
    c.setFont('Helvetica-Bold',10)
    c.drawString(M,H-25,page.heading.upper())
    c.drawRightString(W-M,H-25,'Sommaire' if page.heading!='Sommaire' else 'Couverture')
    link(c,page.toc if page.heading!='Sommaire' else 0,(0,H-40,W,H))
    if page.heading=='Sommaire':
        for i,(label,num,chapter,when) in enumerate(page.blocks):
            y = H-68-i*19
            c.setFillColor(CHAPTER_TINTS[chapter+1])
            c.rect(M-4,y-5,WIDTH+8,17,fill=1,stroke=0)
            c.setFillColor(INK)
            c.setFont('Helvetica',9)
            c.drawString(M,y,when)
            c.setFont('Helvetica-Bold',10)
            if stringWidth(label,'Helvetica-Bold',10)>WIDTH-70:
                label = next(lines(label,WIDTH-80,'Helvetica-Bold',10))+'…'
            c.drawString(M+47,y,label)
            c.drawRightString(W-M,y,str(num+1))
            link(c,num,(M-4,y-5,W-M+4,y+12))
    else:
        for label,font,size,color,offset,dest in page.blocks:
            y = H-54-offset
            c.setFillColor(color)
            c.setFont(font,size)
            c.drawString(M,y,label)
            if dest is not None:
                link(c,dest,(M,y-3,W-M,y+size))
        if page.chapter and page.used<225:
            c.setStrokeColor(RULE)
            c.setLineWidth(.5)
            for y in range(54,int(H-69-page.used),21):
                c.line(M,y,W-M,y)
    c.setFillColor(TEAL)
    c.setFont('Helvetica-Bold',9)
    c.drawString(M,18,role)
    c.drawRightString(W-M,18,f'{n+1}  /  {len(layout.pages)}')


def render(layout, paper='Letter', quality='standard'):
    if quality not in IMAGE_PRESETS:
        raise ValueError(quality)
    sw,sh = PAPERS[paper]
    if layout.up==2:
        sw,sh = sh,sw
    cols = min(2,layout.up)
    width,height = sw/cols, sh/(layout.up//cols)
    output = BytesIO()
    c = Canvas(output,pagesize=(sw,sh),pageCompression=1,invariant=1)
    c.setTitle('Missions · '+ROLES[layout.packet['audience']])
    for sheet in layout.sheets:
        for slot,n in enumerate(sheet):
            if n is None:
                continue
            x,top = slot%cols*width,sh-(slot//cols)*height
            w,h = (sw,sh) if n==0 and not layout.cut else (width,height)
            c.bookmarkPage(f'p{n}',fit='XYZ',left=x,top=top,zoom=0)
            c.saveState()
            c.translate(x,top-h)
            draw(c,layout,n,w,h,quality)
            c.restoreState()
        if layout.cut:
            c.setDash(2,3)
            c.setLineWidth(.3)
            c.setStrokeColor(HexColor('#9DAAAF'))
            c.line(sw/2,0,sw/2,sh)
            if layout.up==4:
                c.line(0,sh/2,sw,sh/2)
        c.showPage()
    for label,num,level in layout.bookmarks:
        c.addOutlineEntry(label,f'p{num}',level=level)
    c.save()
    return output.getvalue()


def export(path, data):
    path = Path(path)
    with NamedTemporaryFile(dir=path.parent,delete=False) as temp:
        try:
            temp.write(data)
            temp.close()
            Path(temp.name).replace(path)
        finally:
            Path(temp.name).unlink(missing_ok=True)
