"""Paginate an audience-specific meeting packet, then impose it with the booklet planners."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from math import ceil
import re

from PIL import Image, ImageDraw
from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

from booklet import (CHAPTER_TINTS, IMAGE_PRESETS, INK, PAPERS, RULE, TEAL,
                     photo, reader_sheets, sheets)
from mission_lessons import projection
from mission_planning import FREE
from mission_pilot import PRINT_CUES, PRINT_DIRECTIONS, PRINT_TITLES, classroom_text

ROLES = {'participant': 'Fiche participant', 'animator': 'Dossier d’animation'}
CUES = {
    'participant': 'Tout le monde utilise cette fiche. À deux, commencez par votre idée, puis posez une question. Inversez les rôles et reprenez la conversation sans lire.',
    'animator': 'Gardez ce dossier pour vous. Envoyez la fiche participant à tout le groupe. Présentez les informations réservées au moment indiqué. Gardez les observations anonymes.',
}
LABELS = {'prompt':'Point de départ', 'partner':'À révéler en séance',
          'key':'Repère de correction', 'reference':'Référence', 'facilitator':'Animation'}
ROLES_EN = {'participant':'Participant handout', 'animator':'Animator packet'}
CUES_EN = {
    'participant': 'Everyone uses this handout. In pairs, share an idea and ask a follow-up question. Swap roles, then try again without reading.',
    'animator': 'Keep this packet private. Send the participant handout to everyone. Introduce live cues at the indicated moment. Keep observations anonymous.',
}
LABELS_EN = {'prompt':'Starting point', 'partner':'Introduce during the activity', 'key':'Answer key',
             'reference':'Reference', 'facilitator':'Teaching tip'}
LABELS.update(difficulty='Difficulté',nuance='Nuance',rule='Grammaire',expression='Expression')
LABELS_EN.update(difficulty='Difficulty',nuance='Nuance',rule='Grammar',expression='Expression')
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
    contents: bool = False


@dataclass
class Layout:
    pages: list
    sheets: list
    bookmarks: list
    up: int
    cut: bool
    packet: dict
    english: bool = False
    duplex: bool = False

    @property
    def role(self):
        return (ROLES_EN if self.english else ROLES)[self.packet['audience']]


def duplex_sheets(count, up):
    """Cut stacks of leaves. Turning a sheet around its vertical axis swaps columns."""
    for leaves in sheets(ceil(count / 2), up):
        front = [2*n if n is not None else None for n in leaves]
        back = [n+1 if n is not None and n+1 < count else None for n in front]
        yield front
        yield [back[i+1] if i % 2 == 0 else back[i-1] for i in range(up)]


def print_instructions(up, duplex, english):
    if english:
        mode = 'Print one-sided.'
        if duplex:
            mode = 'Print two-sided. Flip on the ' + ('long' if up == 4 else 'short') + ' edge.'
        return mode + ' Keep the cover face up on top. Cut and stack left to right, top row first.'
    mode = 'Imprimer au recto.'
    if duplex:
        mode = 'Imprimer recto verso. Retourner sur le ' + ('bord long.' if up == 4 else 'bord court.')
    return mode + ' Garder la couverture visible sur le dessus. Couper et empiler de gauche à droite, rangée du haut en premier.'


def directions(fr, en):
    """Use authored directions, including the quoted French in older travel editions."""
    return classroom_text(PRINT_DIRECTIONS.get((fr, en), en if en and en.strip() else fr))


def item_text(item, english):
    fr, en = item['fr'], item['en']
    if english:
        if item['role'] == 'facilitator':
            return classroom_text(PRINT_CUES.get(fr, en or fr))
        if item['role'] in ('handout','partner') or item['kind']=='mission':
            return directions(fr, en)
    # A word, a connector or a model sentence is the French material to practise.
    return classroom_text(fr) if item['role']=='facilitator' else fr


def lines(text, width, font, size):
    # Split even a single very long word. Keep French ligatures and accents.
    for section in text.splitlines():
        line = ''
        words = []
        # Keep short expressions such as « Si je peux… » together across line breaks.
        tokens = re.findall(r'«[^«»]+»\S*|\S+', section)
        for word in tokens:
            if word.startswith('«') and stringWidth(word,font,size)>width:
                words.extend(word.split())
                continue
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


def plan(packet, audience, up=1, cut=False, english=False, *, duplex=False, meeting=None, first_activity=1):
    if up not in (1,2,4) or (up==1 and (cut or duplex)) or not packet['steps']:
        raise ValueError('Choisissez une activité et un format valide.')
    doc = projection(packet,audience,handout=True)
    if meeting:
        doc['meeting'] = meeting
    planned = any(s.get('title_en') for s in doc['steps'])
    contents = 'Contents' if english else 'Sommaire'
    labels = LABELS_EN if english else LABELS
    pages = [Page('Missions',0),Page(contents,0,contents=True)]
    bookmarks = [('Missions',0,0),(contents,1,0)]
    # One row for instructions, followed by the activities in teaching order.
    for i in range(1,ceil((len(doc['steps'])+1)/14)):
        pages.append(Page(contents,0,contents=True))
    starts = {1,len(pages)}
    entries = []
    page = None

    def continuation():
        nonlocal page
        heading = page.heading
        suffix = '    /    continued' if english else '    /    suite'
        if page.chapter and not heading.endswith(suffix):
            heading += suffix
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

    page = Page('How to use this packet' if english else 'Mode d’emploi',0)
    pages.append(page)
    bookmarks.append((page.heading,len(pages)-1,0))
    entries.append((page.heading,len(pages)-1,0,''))
    add((ROLES_EN if english else ROLES)[doc['audience']],'Times-Bold',21,TEAL)
    add((CUES_EN if english else CUES)[doc['audience']],size=13,gap=15)
    add('After the conversation' if english else 'À la fin de l’échange','Helvetica-Bold',12,TEAL)
    if planned:
        add('What did you understand? Which expression would you use again?' if english else
            'Qu’as-tu compris ? Quelle expression aimerais-tu réutiliser ?')
    else:
        add('What is the plan? What comes first? What might change the decision?' if english else
            'Quel est le projet ? Quelle est la première étape ? À quelle condition la décision pourrait-elle changer ?')
    add('Use your own words or ask for help.' if english else
        'Chacun peut choisir ses propres mots ou demander de l’aide.',size=11)
    if cut:
        add(print_instructions(up, duplex, english), 'Helvetica-Bold',10,TEAL)

    elapsed = 0
    for n,s in enumerate(doc['steps'],1):
        position = first_activity+n-1
        start = len(pages)
        if n in (1,4,6):
            starts.add(start)
        chapter = 1 if position<4 else 2 if position<6 else 3
        title = (s.get('title_en') or PRINT_TITLES.get(s['title'], s['title'])) if english else s['title']
        entries.append((title,start,chapter,f'{elapsed:02d}–{elapsed+s["minutes"]:02d}'))
        elapsed += s['minutes']
        page = Page(f'{position:02d}    /    {s["minutes"]} min',chapter,toc=1+n//14)
        pages.append(page)
        bookmarks.append((title,start,0 if n in (1,4,6) else 1))
        dense = len(s['items'])>=4 or (english and len(s['items'])>=2)
        add(title,'Times-Bold',18 if dense else 21,TEAL)
        prompt = directions(s['prompt'],s['support']) if english else s['prompt']
        if packet['steps'][n-1].get('activity')==FREE:
            for line in prompt.splitlines():
                if not line.strip():
                    continue
                level,separator,question = line.partition('·')
                if separator and level.strip() in ('A2','B1','B2'):
                    add(level.strip(),'Helvetica-Bold',10,TEAL,2)
                    add(question.strip(),size=10.5)
                else:
                    add(line,size=11)
        else:
            add(prompt,size=11 if dense else 13)
        for x in s['items']:
            size = 10.5 if dense else 12
            text = item_text(x, english)
            needed = 22 + len(list(lines(text,WIDTH,'Helvetica',size)))*size*1.25
            if page.used + min(needed, H-115) > H-95 and page.used:
                continuation()
            label = x['kind'] if x['role']=='handout' else x['role']
            add(labels[label].upper(),'Helvetica-Bold',9,TEAL,3)
            add(text,size=size,gap=4 if dense else 7)

    for i,(label,num,chapter,when) in enumerate(entries):
        pages[1+i//14].blocks.append((label,num,chapter,when))
    if cut:
        imposed = (duplex_sheets if duplex else sheets)(len(pages),up)
    else:
        imposed = reader_sheets(len(pages),up,starts)
    return Layout(pages,[list(s) for s in imposed],bookmarks,up,cut,doc,english,duplex)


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


def draw(c, layout, n, w, h, quality, *, preview_start=None):
    info = layout.packet
    role = layout.role
    contents = 'Contents' if layout.english else 'Sommaire'
    if not n:
        c.setFillColor(HexColor('#113a48'))
        c.rect(0,0,w,h,fill=1,stroke=0)
        c.setFillColor(HexColor('#FFFFFF'))
        c.setFont('Helvetica-Bold',min(w*.037,h*.045))
        c.drawString(.08*w,h*.90,'MISSIONS     /     CONVERSATION')
        c.setFont('Times-Bold',min(w*.086,h*.103))
        if any(s.get('title_en') for s in info['steps']):
            c.drawString(.08*w,h*.76,'Speaking practice' if layout.english else 'Pratique orale')
        else:
            c.drawString(.08*w,h*.76,'Next year' if layout.english else 'L’année prochaine')
        c.setFont('Helvetica',min(w*.048,h*.06))
        c.drawString(.08*w,h*.67,role)
        meeting = info.get('meeting')
        if meeting:
            c.setFont('Helvetica-Bold',min(w*.039,h*.046))
            c.drawString(.08*w,h*.59,meeting.stamp+f'   ·   {meeting.minutes} min')
            size = min(w*.037,h*.041)
            place = ('Location · ' if layout.english else 'Lieu · ')+meeting.place(layout.english)
            location = list(lines(place,w*.84,'Helvetica',size))
            y = h*.525
            c.setFont('Helvetica',size)
            for line in location:
                c.drawString(.08*w,y,line)
                y -= size*1.2
            c.drawImage(postcard(quality),0,h*.13,w,max(h*.10,y-h*.13),preserveAspectRatio=True,anchor='c')
        else:
            c.drawImage(postcard(quality),0,h*.13,w,h*.465,preserveAspectRatio=True,anchor='c')
        c.setFont('Helvetica-Bold',min(w*.033,h*.045))
        edition = 'Edition' if layout.english else 'Édition'
        agenda = ('Agenda · ' if layout.english else 'Activités · ') if meeting else ''
        c.drawString(.08*w,h*.059,agenda+f'{info["minutes"]} min     /     {edition} {info["number"]}')
        c.drawRightString(.92*w,h*.059,contents+'  >')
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
    cover = 'Cover' if layout.english else 'Couverture'
    if preview_start is None:
        c.drawRightString(W-M,H-25,cover if page.contents else contents)
        link(c,0 if page.contents else page.toc,(0,H-40,W,H))
    else:
        c.drawRightString(W-M,H-25,'DRAFT' if layout.english else 'BROUILLON')
    if page.contents:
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
    offset = preview_start or 0
    c.drawRightString(W-M,18,f'{n+1-offset}  /  {len(layout.pages)-offset}')


def activity_preview(step, position, audience, english):
    """Render only this activity and its continuation pages. Keep the private draft in memory."""
    packet = dict(number=0,minutes=step['minutes'],steps=[step])
    layout = plan(packet,audience,english=english,first_activity=position)
    start = layout.bookmarks[-1][1]
    output = BytesIO()
    c = Canvas(output,pagesize=(W,H),invariant=1)
    for n in range(start,len(layout.pages)):
        draw(c,layout,n,W,H,'standard',preview_start=start)
        c.showPage()
    c.save()
    return output.getvalue(),len(layout.pages)-start


def render(layout, paper='Letter', quality='standard'):
    if quality not in IMAGE_PRESETS:
        raise ValueError(quality)
    sw,sh = PAPERS[paper]
    if layout.up==2:
        sw,sh = sh,sw
    cols = min(2,layout.up)
    width,height = sw/cols, sh/(layout.up//cols)
    output = BytesIO()
    c = Canvas(output,pagesize=(sw,sh),pageCompression=1,invariant=1,pdfVersion=(1,7))
    c.setTitle('Missions · '+layout.role)
    if layout.up>1:
        flip = 'DuplexFlipLongEdge' if layout.up==4 else 'DuplexFlipShortEdge'
        c.setViewerPreference('Duplex', flip if layout.duplex else 'Simplex')
    if layout.cut:
        c.setViewerPreference('PrintScaling', 'None')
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
