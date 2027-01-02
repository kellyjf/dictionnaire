"""Render an edited visual reader, keeping links in physical sheet coordinates."""
from collections import defaultdict
from functools import lru_cache
from io import BytesIO
from itertools import permutations
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from booklet import IMAGE_PRESETS, PAPERS, reader_sheets, sheets, sort_key
from visual_book import ROOT, Scene
from visual_guides import CHAPTERS, cell_box

PORTRAIT = PAPERS['Letter']
INK,TEAL,BLUE,GRAY,WHITE = '#193647','#096C61','#426E98','#526978','#FFFFFF'
SCENES = ROOT/'exports/visuals/scenes'


@lru_cache(maxsize=1)
def fonts():
    folder = Path('/System/Library/Fonts/Supplemental')
    for tag,mac,linux in [('VR','Arial','DejaVuSans'),('VB','Arial Bold','DejaVuSans-Bold'),
                          ('VI','Arial Italic','DejaVuSans-Oblique')]:
        path = folder/(mac+'.ttf')
        if not path.exists():
            path = next(Path('/usr/share/fonts').rglob(linux+'.ttf'),None)
            if not path:
                path = next(Path('/usr/share/fonts').rglob('DejaVuSans.ttf'))
        pdfmetrics.registerFont(TTFont(tag,str(path)))


@lru_cache(maxsize=3)
def sheet(path, modified):
    with Image.open(path) as im:
        return ImageOps.exif_transpose(im).convert('RGB')


def artwork(path, box=None):
    im = sheet(path, path.stat().st_mtime_ns)
    if box:
        x,y,r,b = box
        return im.crop((round(x*im.width),round(y*im.height),round(r*im.width),round(b*im.height)))
    return im.copy()


def scene_art(scene):
    number,slot = divmod(scene.number,6)
    x,y = slot%2*512,slot//2*512
    if number==0:
        y = (0,496,1024)[slot//2]
    end = 496 if number==0 and slot<2 else (slot//2+1)*512
    return artwork(SCENES/f'{number+1:04}.png',(x/1024,y/1536,(x+512)/1024,end/1536)),x,y,end-y


def grid(cell, xs, ys):
    row,col = divmod(cell,len(xs)-1)
    return xs[col]/xs[-1],ys[row]/ys[-1],xs[col+1]/xs[-1],ys[row+1]/ys[-1]


def thumbnail(t):
    if not t.illustrated or not t.has_thumbnail:
        return None
    if t.custom:
        path = (ROOT/t.custom).resolve()
        if not path.is_relative_to((ROOT/'exports/visuals/custom').resolve()):
            raise ValueError(t.custom)
        return artwork(path)
    path = ROOT/t.file
    cell = t.cell
    if path.parent.name == 'cycling' or t.image >= 90000:
        page,idx = divmod(cell,100)
        if page < 3:
            return artwork(path)
        if page == 5:
            box = grid(idx,[0,1,2,3],[0,1,2])
        elif page < 7:
            box = grid({3:0,4:6,6:12}[page]+idx,[0,180,349,533],[0,134,267,394,544,682,800])
        else:
            box = grid(page-7,[0,1],[0,316,610,900])
    elif path.stem == '0039':
        box = grid(cell,[0,79,162,240],[0,81,160])
    elif path.stem == '0053':
        box = grid(cell,[0,76,160,240],[0,80])
    else:
        a,u,b,w = cell_box(int(path.stem),cell)
        box = a/240,u/360,b/240,w/360
    return artwork(path,box)


def variant_picture(c,t,rect,quality):
    """Clip along the white gutter between tires and handlebars on the source sheet."""
    from cycling_reference import VARIANT_EDGES
    index = t.cell//100-7
    top, bottom = VARIANT_EDGES[index:index+2]
    y1 = min(b for a,b in top)
    y2 = max(b for a,b in bottom)
    x,y,w,h = rect
    scale = min(w/600,h/(y2-y1))
    ox = x+w/2-300*scale
    oy = y+h/2-(y1+y2)*scale/2
    c.saveState()
    path = c.beginPath()
    for i,(a,b) in enumerate(top+bottom[::-1]):
        (path.lineTo if i else path.moveTo)(ox+a*scale,-oy-b*scale)
    path.close()
    c.clipPath(path,stroke=0)
    picture(c,artwork(ROOT/t.file),(ox,oy,600*scale,900*scale),quality,True)
    c.restoreState()
    return ox,oy,scale


def bike_marker(c,t,im,rect,variant=None):
    if t.custom or t.image < 90000 or not t.file:
        return
    from cycling_reference import FRAME, WHEELS, DRIVE, VARIANTS
    page,idx = divmod(t.cell,100)
    if page < 3:
        labels = (FRAME,WHEELS,DRIVE)[page]
        if idx >= len(labels):
            return
        _,_,a,b,*_ = labels[idx]
        x,y,w,h = rect
        scale = min(w/im.width,h/im.height)
        mx = x+w/2+(a/800-.5)*im.width*scale
        my = y+h/2+(b/533.33-.5)*im.height*scale
    elif variant and idx < 6:
        top,bottom,*_ = VARIANTS[page-7]
        a,b,*_ = (top+bottom)[idx]
        ox,oy,scale = variant
        mx,my = ox+a*scale,oy+b*scale
    else:
        return
    c.setFillColor(HexColor('#CE472F'))
    c.setStrokeColor(HexColor(WHITE))
    c.circle(mx,-my,3,fill=1)


def picture(c, im, rect, quality, large=False):
    x,y,w,h = rect
    width,_,q = IMAGE_PRESETS[quality]
    cap = width if large else max(160, int(width*.43))
    im.thumbnail((cap,cap),Image.Resampling.LANCZOS)
    buf = BytesIO()
    im.save(buf,'JPEG',quality=q,optimize=True)
    c.drawImage(ImageReader(buf),x,-y-h,w,h,preserveAspectRatio=True,anchor='c')


def text(c,x,y,s,size=12,color=INK,font='VR',width=None,align='left'):
    if not s:
        return
    s = ' '.join(s.split())
    if width:
        size = min(size,size*width/max(1,pdfmetrics.stringWidth(s,font,size)))
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    {'left':c.drawString,'center':c.drawCentredString,'right':c.drawRightString}[align](x,-y,s)


def box(c,x,y,w,h,color):
    c.setFillColor(HexColor(color))
    c.rect(x,-y-h,w,h,stroke=0,fill=1)


def vocabulary_box(c, x, y, width, height):
    """Enclose one vocabulary group, using the same top-left origin as the labels."""
    c.setFillColor(HexColor('#FFFBE9'))
    c.setStrokeColor(HexColor('#E5DCB7'))
    c.setLineWidth(.55)
    c.roundRect(x, -y-height, width, height, 6, stroke=1, fill=1)


def link(c,n,x,y,w,h):
    c.linkRect('',f'p{n}',(x,-y-h,x+w,-y),relative=1,thickness=0)


def leader(c,x,y,px,py):
    for color,weight in [(WHITE,2.8),(TEAL,1.05)]:
        c.setLineWidth(weight)
        c.setStrokeColor(HexColor(color))
        c.line(x,-y,px,-py)
    c.setFillColor(HexColor(TEAL))
    c.setStrokeColor(HexColor(WHITE))
    c.circle(px,-py,3.6,stroke=1,fill=1)


def scene_rows(c,points,w,h):
    """Use the space above and below a portrait illustration for up to four labels each."""
    points.sort(key=lambda p:p[2])
    half = (len(points)+1)//2
    for row,y in ((points[:half],89),(points[half:],h-113)):
        if not row:
            continue
        step = (w-36)/len(row)
        room = min(192,step-24)
        xs = [18+(j+.5)*step for j in range(len(row))]
        edge = y+52 if y<h/2 else y
        # The shortest assignment avoids crossed leaders even for clustered points.
        def length(order):
            return sum(hypot(x-px,edge-py) for x,(_,px,py) in zip(xs,order))
        for x,(t,px,py) in zip(xs,min(permutations(row),key=length)):
            leader(c,x,edge,px,py)
            vocabulary_box(c,x-room/2-7,y,room+14,52)
            text(c,x,y+16,t.fr,14,INK,'VB',room,'center')
            text(c,x,y+31,t.en,11,BLUE,'VI',room,'center')
            if t.ipa:
                text(c,x,y+45,f'/{t.ipa}/',10,GRAY,'VR',room,'center')


def diagram(c,scene,quality,w,h):
    portrait = w<h
    center = h/2+7
    im,ox,oy,height = scene_art(scene)
    source_width = 512  # Scene coordinates are measured on the original sheet.
    # Keep side labels on the full figures (Saluer and the two Tenue plates)
    # so leaders stay clear of faces. Only trim the blank side gutters.
    figure = scene.number in (3,6,7)
    rows = portrait and not figure and not scene.related and len(scene.points)<=8
    if rows:
        width = 490
    elif portrait:
        width,gap,floor = (278,104,667) if scene.related else (336,100,690)
        if figure:
            trim = round(80*im.width/source_width)
            im = im.crop((trim,0,im.width-trim,im.height))
            ox += 80
            source_width -= 160
    else:
        width,gap,floor = (396,81,497) if scene.related else (446,65,520)
    scale = min(width/source_width,(490 if portrait else width)/height)
    left = (w-source_width*scale)/2
    top = center-height*scale/2
    picture(c,im,(left,top,source_width*scale,height*scale),quality,True)
    if rows:
        points = [(t,left+(x-ox)*scale,top+(y-oy)*scale) for t,_,x,y in scene.points]
        scene_rows(c,points,w,h)
        return
    margin = (w-width)/2-9
    for side in (0,1):
        points = sorted([p for p in scene.points if p[1]==side],key=lambda p:p[-1])
        start = w-margin if side else margin
        tx,align = (start+7,'left') if side else (start-7,'right')
        room = margin-23
        # Stay close to the object while reserving room for the remaining labels.
        next_y = 90
        for j,(t,_,x,y) in enumerate(points):
            px,py = left+(x-ox)*scale,top+(y-oy)*scale
            latest = floor-(len(points)-1-j)*gap
            ideal = py*.72 + .28*(center-13+(j-(len(points)-1)/2)*gap)
            line_y = max(next_y,min(ideal,latest))
            next_y = line_y+gap
            leader(c,start,line_y,px,py)
            related = scene.related.get(t.uid,())
            if scene.related:
                lines = simpleSplit(t.example,'VR',10,room) if portrait else [t.example]
                if len(lines)>2:
                    lines = [lines[0],' '.join(lines[1:])]
                extra = 11 if len(lines)>1 else 0
                bottom = 31+extra if t.example else 17
                if related:
                    bottom = 45+extra+12*(len(related)-1)
            else:
                bottom = 32 if t.ipa else 18
            vocabulary_box(c, start if side else 9, line_y-12, room+14, bottom+19)
            text(c,tx,line_y+3,t.fr,14,INK,'VB',room,align)
            if scene.related:
                # Use the margins for the same example and related words as a card.
                other = tx+room if side else tx-room
                other_align = 'right' if side else 'left'
                sound = f'/{t.ipa}/' if t.ipa else ''
                ipa_width = min(room*.49,pdfmetrics.stringWidth(sound,'VR',10))
                text(c,tx,line_y+17,t.en,11,BLUE,'VI',room-ipa_width-4,align)
                text(c,other,line_y+17,sound,10,GRAY,'VR',ipa_width,other_align)
                for row,line in enumerate(lines):
                    text(c,tx,line_y+31+row*11,line,10,INK,'VR',room,align)
                for row,a in enumerate(related):
                    yy = line_y+45+extra+row*12
                    label = f'{a.fr}  /{a.ipa}/' if a.ipa else a.fr
                    fr_width = pdfmetrics.stringWidth(label,'VB',10)
                    en_width = pdfmetrics.stringWidth(a.en,'VI',10)
                    available = (room-6)*fr_width/max(fr_width+en_width,1)
                    text(c,tx,yy,label,10,TEAL,'VB',available,align)
                    text(c,other,yy,a.en,10,BLUE,'VI',room-6-available,other_align)
            else:
                text(c,tx,line_y+18,t.en,11,BLUE,'VI',room,align)
                if t.ipa:
                    text(c,tx,line_y+32,f'/{t.ipa}/',10,GRAY,'VR',room,align)


def chunks(seq,n):
    return [seq[i:i+n] for i in range(0,len(seq),n)]


def page_terms(kind,data):
    """Keep the preview, selected row and both indexes on the same destination."""
    if kind=='scene':
        return [term for term,*_ in data.points] + [
            term for group in data.related.values() for term in group]
    if kind=='terms':
        return [term for card in data for term in card]
    return data


def topic_pages(topic, terms, scenes=True):
    pages = []
    selected = {term.uid for term in terms}
    labeled = {}
    if scenes and topic.diagrams:
        for source in topic.scenes:
            points = [p for p in source.active() if p[0].uid in selected]
            if points:
                scene = Scene(source.number,source.title,points)
                pages.append(('scene',scene.title,scene))
                for term,*_ in points:
                    labeled[term.uid] = scene

    # Keep related vocabulary with the picture it describes. A pronunciation
    # on its own never needs a separate card.
    groups = defaultdict(list)
    bikes = defaultdict(list)
    for t in terms:
        if t.uid in labeled and not t.example:
            if not t.has_thumbnail or topic.id==25:
                continue
        if scenes and topic.diagrams and t.illustrated and not t.custom and 90000 <= t.image < 91000:
            plate = t.cell//100
            if plate in (0,1,2,7,8,9):
                bikes[plate].append(t)
                continue
        own_card = t.custom or t.example
        groups[t.image,t.pos if own_card else 0].append(t)

    cards,glossary = [],[]
    for group in groups.values():
        main = group[0]
        if main.uid in labeled:
            if topic.id == 1:
                labeled[main.uid].related[main.uid] = group[1:]
                continue
            if len(group)==1 and not main.example:
                continue
        if main.illustrated and main.has_thumbnail:
            cards.append(group)
        else:
            glossary.extend(group)
    for plate,entries in bikes.items():
        if plate < 3:
            pages.append(('bike',entries[0].heading,entries))
    for group in chunks(cards,6):
        title = '   /   '.join(dict.fromkeys(card[0].heading for card in group if card[0].heading))
        pages.append(('terms',title or topic.title,group))
    for plate,entries in bikes.items():
        if plate >= 7:
            pages.append(('bike',entries[0].heading,entries))
    for group in chunks(glossary,30):
        title = '   /   '.join(dict.fromkeys(t.heading for t in group if t.heading))
        pages.append(('glossary',title or topic.title,group))
    return pages


def glossary_page(c,terms,w,h):
    # Text-only entries share a dense bilingual list, with no empty picture area.
    rows,step = (15,44) if w<h else (10,49)
    cols = (len(terms)+rows-1)//rows
    width = (w-48)/cols
    for i,t in enumerate(terms):
        x,y = 24+(i//rows)*width,76+(i%rows)*step
        vocabulary_box(c,x,y,width-5,step-4)
        text(c,x+7,y+13,t.fr,12,INK,'VB',width-18)
        text(c,x+7,y+25,t.en,11,BLUE,'VI',width-18)
        if t.ipa:
            text(c,x+7,y+36,'/'+t.ipa+'/',10,GRAY,'VR',width*.43 if t.example else width-18)
        text(c,x+width-11,y+36,t.example,10,INK,'VR',width*.48 if t.ipa else width-18,'right')


def bike_page(c,terms,quality,w,h):
    """One illustration per original plate, with editable labels at its measured points."""
    from cycling_reference import FRAME, WHEELS, DRIVE, VARIANTS
    portrait = w<h
    first = terms[0]
    plate = first.cell//100
    if plate<3:
        labels = (FRAME,WHEELS,DRIVE)[plate]
        # The drive train is a detail of the road-bike sheet.
        bounds = (96,241,501,515) if plate==2 else (0,0,800,533.33)
        crop = tuple(v/d for v,d in zip(bounds,(800,533.33,800,533.33)))
        im = artwork(ROOT/first.file,crop)
        # Leave a gutter between the wheels and the side labels.
        width,height,center = (394,262,385) if portrait else (496,330,309)
        scale = min(width/(bounds[2]-bounds[0]),height/(bounds[3]-bounds[1]))
        ox = (w-(bounds[0]+bounds[2])*scale)/2
        oy = center-(bounds[1]+bounds[3])*scale/2
        picture(c,im,((w-width)/2,center-height/2,width,height),quality,True)
    else:
        top,bottom,*_ = VARIANTS[plate-7]
        labels = [('T' if i<3 else 'B',0,x,y) for i,(x,y,*_) in enumerate(top+bottom)]
        rect = (28,220,w-56,300) if portrait else (87,143,618,304)
        ox,oy,scale = variant_picture(c,first,rect,quality)
    # The bike name and variant sentence are shared by the whole plate.
    names = []
    next_y = {'L':138,'R':138}
    for t in terms:
        idx = t.cell%100
        if idx>=len(labels):
            names.append(t)
            continue
        side,pos,a,b,*_ = labels[idx]
        if side in ('T','B'):
            if portrait:
                row = [i for i,label in enumerate(labels) if label[0]==side]
                inset = 106 if plate<3 and side=='B' else 18
                step = (w-2*inset)/len(row)
                x = inset+(row.index(idx)+.5)*step
                top_y,bottom_y = (155,590) if plate>=7 else (128,645)
                y = top_y if side=='T' else bottom_y
                room = step-22
            else:
                x = (151,396,641)[idx%3] if plate>=7 else pos*w/1120
                y = 99 if side=='T' else (477 if plate>=7 else 521)
                room = 200 if plate>=7 else 78
            align = 'center'
            lx,ly = x,y+21 if side=='T' else y-23
            box_left = x-room/2-6
        else:
            room = 82 if portrait else 118
            x = 16+room if side=='L' else w-16-room
            if portrait:
                # The rim sits above the tire marker on the narrower wheel plate.
                if plate==1 and idx<2:
                    pos = labels[1-idx][1]
                y = 190+(pos-150)*(.80 if plate==1 else .95)
            else:
                y = max(next_y[side],138+(pos-150)*.74)
                next_y[side] = y+49
            align = 'right' if side=='L' else 'left'
            lx,ly = x+6 if side=='L' else x-6,y
            box_left = lx-room-12 if side=='L' else lx
        leader(c,lx,ly,ox+a*scale,oy+b*scale)
        vocabulary_box(c,box_left,y-23,room+12,44)
        if t.ipa:
            text(c,x,y-11,'/'+t.ipa+'/',9,GRAY,'VR',room,align)
        text(c,x,y+2,t.fr,12,INK,'VB',room,align)
        text(c,x,y+15,t.en,10,BLUE,'VI',room,align)
    label = '     ·     '.join('  '.join(filter(None,(t.fr, '/'+t.ipa+'/' if t.ipa else '',t.en))) for t in names)
    example = '   ·   '.join(dict.fromkeys(t.example for t in terms if t.example))
    if label or example:
        width = min(w-58,max(pdfmetrics.stringWidth(label,'VB',12),pdfmetrics.stringWidth(example,'VR',12)))
        y = h-(104 if plate>=7 else 90) if portrait else (508 if plate>=7 else 546)
        stacked = plate>=7 and label and example
        vocabulary_box(c,(w-width)/2-10,y,width+20,46 if stacked else 22)
        if stacked:
            text(c,w/2,y+17,label,12,TEAL,'VB',width,'center')
            text(c,w/2,y+35,example,12,INK,'VR',width,'center')
        else:
            text(c,w/2,y+15,'   ·   '.join(filter(None,(label,example))),12,TEAL,'VB',width,'center')


def cards_page(c,cards,quality,w,h):
    cols,step = (2,222) if w<h else (3,245)
    width = (w-40)/cols-8
    room = width-18
    for i,card in enumerate(cards):
        x,y = 24+(i%cols)*(width+8),76+(i//cols)*step
        t = card[0]
        vocabulary_box(c,x,y+110,width,step-117)
        im = thumbnail(t)
        if im:
            rect = (x+4,y+1,width-8,105)
            if 90700<=t.image<91000 and not t.custom:
                variant = variant_picture(c,t,rect,quality)
                bike_marker(c,t,im,rect,variant)
            else:
                picture(c,im,rect,quality)
                bike_marker(c,t,im,rect)
        ty = y+126
        text(c,x+9,ty,t.fr,14,INK,'VB',room)
        text(c,x+9,ty+17,t.en,11,BLUE,'VI',room*.60 if t.ipa else room)
        if t.ipa:
            text(c,x+width-9,ty+17,'/'+t.ipa+'/',10,GRAY,'VR',room*.37,'right')
        size = 10
        while size>6 and len(simpleSplit(t.example,'VR',size,room))>3:
            size -= .5
        lines = simpleSplit(t.example,'VR',size,room)
        if len(lines)>3:
            lines = lines[:2]+[' '.join(lines[2:])]
        for j,line in enumerate(lines):
            text(c,x+9,ty+34+j*(size+1),line,size,INK,'VR',room)
        for j,a in enumerate(card[1:]):
            label = f'{a.fr}  /{a.ipa}/' if a.ipa else a.fr
            baseline = y+step-28+14*j
            text(c,x+9,baseline,label,10,TEAL,'VB',room*.51)
            text(c,x+width-9,baseline,a.en,10,BLUE,'VI',room*.46,'right')


def plan(topics, scenes=True, *, full_booklet=True):
    chosen = {t.id:t for t in topics if t.included and any(w.included for w in t.terms)}
    if not chosen:
        raise ValueError('Sélection vide / Empty selection')
    toc = []
    pages = [('cover','',None,None,None),('toc','Sommaire',toc,None,None)] if full_booklet else []
    indexes = [[],[]]
    marks = [('Sommaire',1,0)] if full_booklet else []
    starts = set()
    offset = 1
    for chapter,english,ids,tint in CHAPTERS:
        group = [chosen[i] for i in range(offset, offset+len(ids)) if i in chosen]
        offset += len(ids)
        if not group:
            continue
        starts.add(len(pages))
        marks.append((chapter,len(pages),0))
        toc.append((chapter,english,len(pages),True,tint))
        for topic in group:
            toc.append((topic.title,topic.english,len(pages),False,tint))
            marks.append((topic.title,len(pages),1))
            for kind,title,data in topic_pages(topic,[t for t in topic.terms if t.included],scenes):
                n = len(pages)
                pages.append((kind,title,data,topic,tint))
                if not full_booklet:
                    continue
                terms = page_terms(kind,data)
                for t in terms:
                    for index,word in zip(indexes,(t.fr,t.en)):
                        if word:
                            index.append((word,n))
    for title,index in zip(('Index français','English index'),indexes):
        if not index:
            continue
        starts.add(len(pages))
        marks.append((title,len(pages),0))
        toc.append((title,'',len(pages),True,'#E2EDEE'))
        for group in chunks(sorted(set(index),key=lambda pair:(sort_key(pair[0]),pair[1])),4*34):
            pages.append(('index',title,group,None,'#E2EDEE'))
    return pages,marks,starts


def page_size(up,full=False):
    """Only the two half-sheet panels are wider than they are tall."""
    return PORTRAIT[::-1] if up==2 and not full else PORTRAIT


def cover(c,pages,quality,cut,w,h):
    box(c,0,0,w,h,'#EEF5F3')
    box(c,36,44,w-72,h-89,WHITE)
    rect = (96,192,420,420) if w<h else (395,85,338,409)
    first = next((p[2] for p in pages if p[0]=='scene'),None)
    if first:
        picture(c,scene_art(first)[0],rect,quality,True)
    else:
        term = next((p[2][0] if p[0]=='bike' else p[2][0][0]
                     for p in pages if p[0] in ('bike','terms')),None)
        if term and 90700<=term.image<91000 and not term.custom:
            variant_picture(c,term,rect,quality)
        elif term:
            picture(c,thumbnail(term),rect,quality,True)
    topics = [p for p in pages[1][2] if not p[3]]
    caption = topics[0][0] if len(topics)==1 else f'{len(topics)} thèmes   ·   {len(pages)} pages'
    if w<h:
        text(c,w/2,89,'F R A N Ç A I S    /    E N G L I S H',11,TEAL,'VB',align='center')
        text(c,w/2,139,'Dictionnaire visuel',40,INK,'VB',w-120,'center')
        text(c,w/2,172,caption,17,GRAY,'VR',w-120,'center')
        text(c,w/2,660,'Sommaire   →',15,TEAL,'VB',align='center')
    else:
        text(c,65,114,'F R A N Ç A I S    /    E N G L I S H',11,TEAL,'VB')
        text(c,62,212,'Dictionnaire',45,INK,'VB',325)
        text(c,62,262,'visuel',45,TEAL,'VB')
        text(c,65,307,caption,17,GRAY,'VR',310)
        text(c,65,464,'Sommaire   →',15,TEAL,'VB')
    if cut:
        text(c,w/2,h-86,'Recto simple · Couper puis empiler de gauche à droite, rangée du haut en premier.',
             11,INK,'VR',w-112,'center')
        text(c,w/2,h-68,'Print single-sided. Cut, then stack left to right, top row first.',
             10,BLUE,'VI',w-112,'center')
    link(c,1,0,0,w,h)


def draw(c,n,pages,quality,size,cut,preview_mode=False):
    kind,title,data,topic,tint = pages[n]
    w,h = size
    # Anchor each panel at its top left. Helpers measure down from that origin.
    c.translate(0,h)
    if kind=='cover':
        cover(c,pages,quality,cut,w,h)
        return
    box(c,0,0,w,65,tint or '#DEEFEB')
    text(c,25,23,topic.title if topic else 'D I C T I O N N A I R E    V I S U E L',11,TEAL,'VB',w-168)
    text(c,24,50,title,20,INK,'VB',w-168)
    full_booklet = not preview_mode and pages[0][0]=='cover'
    if full_booklet:
        text(c,w-27,39,'Sommaire',11,TEAL,'VB',95,'right')
        link(c,1,0,0,w,65)
    if kind=='toc':
        rows,step,width = (33,20,w-44) if w<h else (17,28,365)
        for i,(fr,en,num,major,color) in enumerate(data):
            x,y = 22+i//rows*(width+15),79+i%rows*step
            if major:
                box(c,x,y,width,step-2,color)
            baseline = y+step/2+3
            text(c,x+(7 if major else 19),baseline,fr,11,TEAL if major else INK,'VB',width*.48)
            text(c,x+width*.55,baseline,en,10,BLUE,'VI',width*.45-42)
            text(c,x+width-8,baseline,str(num+1),10,TEAL,'VB',28,'right')
            link(c,num,x,y,width,step-2)
    if kind=='scene':
        diagram(c,data,quality,w,h)
    if kind=='glossary':
        glossary_page(c,data,w,h)
    if kind=='bike':
        bike_page(c,data,quality,w,h)
    if kind=='terms':
        cards_page(c,data,quality,w,h)
    if kind=='index':
        rows = 46 if w<h else 34
        for i,(word,num) in enumerate(data):
            x,y = 22+i//rows*189,86+i%rows*14.4
            text(c,x,y,word,9.4,INK,'VR',151)
            text(c,x+177,y,str(num+1),9,TEAL,'VB',22,'right')
            link(c,num,x,y-10,180,14)
    if preview_mode or len(pages)==1:
        return
    box(c,24,h-39,w-48,1,'#D8E3E2')
    for label,x,target in [('‹',24,n-1),('Sommaire',65,1 if full_booklet else -1),('›',w-49,n+1)]:
        if 0 <= target < len(pages):
            text(c,x,h-16,label,16 if len(label)==1 else 10,TEAL,'VB')
            link(c,target,x-5,h-34,70 if len(label)>1 else 26,28)
    toc = pages[1][2] if full_booklet else []
    for i,(label,_,num,_,_) in enumerate([item for item in toc if item[0] in ('Index français','English index')]):
        text(c,180+110*i,h-16,label,10,TEAL,'VB')
        link(c,num,176+110*i,h-34,105,28)
    text(c,w-92,h-16,f'{n+1} / {len(pages)}',11,GRAY,'VR',80,'right')


def export(path, topics, up=1, cut=False, quality='standard', paper='Letter', scenes=True, *,
           full_booklet=True):
    fonts()
    pages,marks,starts = plan(topics,scenes,full_booklet=full_booklet)
    cut = cut and up>1
    sw,sh = PAPERS[paper]
    cols,rows = (2,2) if up==4 else (1,up)
    layout = sheets(len(pages),up) if cut else reader_sheets(len(pages),up,starts,cover=full_booklet)
    path = Path(path)
    with TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp)/'reader.pdf'
        c = Canvas(str(target),pagesize=(sw,sh),pageCompression=1)
        c.setTitle('Dictionnaire visuel')
        for slots in layout:
            for slot,n in enumerate(slots):
                if n is None:
                    continue
                full = full_booklet and not cut and n==0
                w,h = (sw,sh) if full else (sw/cols,sh/rows)
                x,y = (slot%cols)*w, sh-(1+slot//cols)*h
                pw,ph = page_size(up,full)
                scale = min(w/pw,h/ph)
                c.bookmarkPage(f'p{n}',fit='XYZ',left=x,top=y+h,zoom=0)
                if n in starts:
                    c.bookmarkPage(f'chapter{n}',fit='XYZ',left=x,top=y+h,zoom=0)
                c.saveState()
                c.translate(x+(w-pw*scale)/2,y+(h-ph*scale)/2)
                c.scale(scale,scale)
                draw(c,n,pages,quality,(pw,ph),cut)
                c.restoreState()
            if cut:
                c.setStrokeColor(HexColor('#95A4A5'))
                c.setLineWidth(.35)
                c.setDash(3,3)
                c.line(0,sh/2,sw,sh/2)
                if up==4:
                    c.line(sw/2,0,sw/2,sh)
            c.showPage()
        for j,(title,n,level) in enumerate(marks):
            # Distinct keys let chapter and first topic share a page.
            c.addOutlineEntry(title,f'chapter{n}' if level==0 and n in starts else f'p{n}',level=level,closed=level==0)
        c.save()
        target.replace(path)
    return len(pages)


def preview(topic,page,up=1):
    """Render the same logical page without writing a temporary edition."""
    import pymupdf
    fonts()
    buf = BytesIO()
    size = page_size(up)
    canvas = Canvas(buf,pagesize=size)
    canvas.bookmarkPage('p0')
    canvas.bookmarkPage('p1')
    kind,title,data = page
    pages = [None,('toc','',[],None,None),(kind,title,data,topic,'#DEEFEB')]
    draw(canvas,2,pages,'standard',size,False,preview_mode=True)
    canvas.showPage()
    canvas.save()
    with pymupdf.open(stream=buf.getvalue(),filetype='pdf') as doc:
        return doc[0].get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).tobytes('png')
