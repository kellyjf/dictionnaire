"""Build the illustrated reader and the detailed reference. Run build_voyelles_guide.py for the ZIP."""
from html import escape
from io import BytesIO
from pathlib import Path
import os
import re

from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table

from voyelles.manual import CHAPTERS, PAGE, TOPICS

W, H, LEFT, RIGHT = 612, 792, 46, 566
WIDTH = RIGHT - LEFT
INK, BODY, MUTED = '#102F43', '#243E50', '#496477'
TEAL, PAPER = '#00685F', '#FAF6EE'
ACCENTS = [('#006960','#E1F3EE'), ('#205999','#E8F0FB'), ('#923F55','#FBEAEC'),
           ('#594D95','#EFEDFB'), ('#755021','#FAEFDC')]
INDEX = len(PAGE) + 3


def fonts():
    mac = Path('/System/Library/Fonts/Supplemental')
    linux = Path('/usr/share/fonts/truetype')
    for family, apple, fallback in [('Text', 'Arial', 'dejavu/DejaVuSans'),
                                     ('Book', 'Georgia', 'dejavu/DejaVuSerif')]:
        for variant, suffix in [('', ''), ('B', 'Bold'), ('I', 'Italic'), ('BI', 'Bold Italic')]:
            file = mac / ((apple+' '+suffix).strip()+'.ttf')
            if not file.exists():
                face = suffix.replace(' ', '')
                if family == 'Text':
                    face = face.replace('Italic', 'Oblique')
                file = linux / (fallback + ('-'+face if face else '')+'.ttf')
                if not file.exists():
                    file = linux / (fallback+'.ttf')
            pdfmetrics.registerFont(TTFont(family+variant, str(file)))
        pdfmetrics.registerFontFamily(family, normal=family, bold=family+'B',
                                      italic=family+'I', boldItalic=family+'BI')


def illustrations():
    """Render the app's own controls with a blank profile and example values, without audio."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('QT_SCALE_FACTOR', '2')
    from PyQt5.QtCore import QBuffer, QIODevice
    from PyQt5.QtWidgets import QApplication
    from voyelles.articulation import Articulation
    from voyelles.devices import LevelMeter
    from voyelles.lab import Lab
    app = QApplication.instance() or QApplication([])
    figures = {}

    def capture(key, widget, w, h):
        widget.resize(w, h)
        widget.show()
        app.processEvents()
        data = QBuffer()
        data.open(QIODevice.WriteOnly)
        widget.grab().save(data, 'PNG')
        figures[key] = ImageReader(BytesIO(bytes(data.data())))
        widget.hide()

    lab = Lab(':memory:')
    capture('start', lab, 1000, 631)
    chart = lab.chart
    chart.setParent(None)
    chart.setStyleSheet('background: white')
    chart.selected, chart.scoring = 'y', 'Male'
    chart.point = (316, 790)
    capture('map', chart, 680, 238)
    meter = LevelMeter()
    meter.show_level(.19)
    capture('audio', meter, 590, 45)
    art = Articulation()
    for key in ('i','y','u'):
        art.display(key)
        capture(key, art, 244, 320)
    lab.close()
    return figures


def markup(text):
    text = re.sub(r'`([^`]+)`', r'**\1**', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', escape(text))
    text = re.sub(r'\*(.+?)\*', r'<i>\1</i>', text)
    return re.sub(r'\[(.*?)\]\((https?://[^)]+)\)', r'<a href="\2" color="#00685F"><u>\1</u></a>', text)


def paragraph(text, size=12.6, leading=17.2, width=WIDTH, color=BODY):
    p = Paragraph(markup(text), ParagraphStyle('body', fontName='Text', fontSize=size,
                  leading=leading, textColor=HexColor(color), splitLongWords=False))
    p.wrap(width, H)
    return p


class Reader:
    """Top-down page coordinates, in points. All navigation targets are physical page numbers."""
    def __init__(self, dest, title):
        self.c = Canvas(str(dest), pagesize=(W,H), pageCompression=1)
        self.c.setTitle('Voyelles | '+title)
        self.c.setAuthor('Voyelles')
        self.c.setSubject('French pronunciation practice')
        self.c.setViewerPreference('DisplayDocTitle', 'true')
        self.c.showOutline()
        self.title = title

    def label(self, x, y, s, size=12, font='Text', color=INK, align='left', limit=None):
        width = pdfmetrics.stringWidth(s, font, size)
        if limit and width > limit:
            size *= limit/width
            width = limit
        if align == 'right':
            x -= width
        elif align == 'center':
            x -= width/2
        assert x >= 0 and x+width <= W+.01, s
        self.c.setFont(font, size)
        self.c.setFillColor(HexColor(color))
        self.c.drawString(x, H-y, s)
        return width

    def block(self, x, y, w, h, color, radius=0):
        self.c.setFillColor(HexColor(color))
        self.c.roundRect(x, H-y-h, w, h, radius, fill=1, stroke=0)

    def rule(self, x, y, right, color='#D2E0E1', weight=.75):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(weight)
        self.c.line(x, H-y, right, H-y)

    def link(self, x, y, w, h, page):
        self.c.linkRect('', 'p'+str(page), (x, H-y-h, x+w, H-y), thickness=0)

    def page(self, num, title, level=0, group=None):
        key = 'p'+str(num)
        self.c.bookmarkPage(key, fit='Fit')
        if group:
            self.c.bookmarkPage('chapter'+key, fit='Fit')
            self.c.addOutlineEntry(group, 'chapter'+key, 0)
        self.c.addOutlineEntry(title, key, level)

    def head(self, num, chapter, accent, tint):
        self.block(0, 0, W, 45, tint)
        self.label(LEFT, 28, 'VOYELLES', 10, 'TextB', accent)
        self.label(123, 28, chapter, 10.5, 'TextB', accent)
        self.label(RIGHT, 28, '←   Contents', 11, 'TextB', accent, 'right')
        self.link(0, 0, W, 45, 2)
        self.rule(LEFT, 739, RIGHT)
        self.label(LEFT, 762, 'Voyelles   /   '+self.title, 10.5, 'TextB', MUTED)
        self.label(RIGHT, 763, str(num), 13, 'TextB', accent, 'right')
        self.link(LEFT, 742, 215, 35, 2)

    def entry(self, y, label, page, indent=0, color=TEAL, size=12.5):
        x = LEFT + indent
        n = self.label(x, y, label, size, 'Text', INK)
        self.c.setDash(1, 3)
        self.rule(x+n+8, y-2, RIGHT-31, '#8FA9B2')
        self.c.setDash()
        self.label(RIGHT-5, y, str(page), size, 'TextB', color, 'right')
        self.link(LEFT, y-15, WIDTH, 20, page)

    def cover(self, reference=False):
        self.page(1, self.title)
        self.block(0,0,W,H,PAPER)
        self.block(0,0,W,11,TEAL)
        self.label(50,71,'F R E N C H     P R O N U N C I A T I O N', 10.5, 'TextB', TEAL)
        self.label(46,183,'Voyelles',80,'BookB',INK)
        self.label(50,235,self.title,30,'BookI',TEAL)
        self.rule(50,274,562,'#BCCDC8')
        # A print version of the six strokes in the Voyelles mark.
        for i, h in enumerate((32,62,98,51,78,35)):
            x = 65 + i * 95
            fill = ('#82CEC1','#30A696','#00796F','#095355','#EB7847','#FCB784')[i]
            self.block(x-30,432-h,60,h*2,fill,30)
        self.label(50,608,'A closer look at the exercises' if reference else 'Your first two words',17,'TextB',INK)
        if reference:
            self.label(50,648,'Practice modes, scores and settings',24,'Book',TEAL,limit=490)
        else:
            self.label(50,652,'tu',37,'BookI',TEAL)
            self.label(111,651,'/y/',21,'TextB',MUTED)
            self.label(181,652,'tout',37,'BookI',TEAL)
            self.label(275,651,'/u/',21,'TextB',MUTED)
            self.label(555,649,f'Start the lesson   →   {PAGE["lesson"]}',12.5,'TextB',TEAL,'right')
            self.link(43,612,530,58,PAGE['lesson'])
        self.block(0,708,W,84,INK)
        self.label(50,758,'Open the contents',16,'TextB','#FFFFFF')
        self.label(559,758,'→    2',16,'TextB','#A7EFE0','right')
        self.link(0,708,W,84,2)
        self.c.showPage()

    def contents(self):
        self.page(2,'Contents')
        self.label(LEFT,63,'Contents',32,'BookB')
        self.label(LEFT,91,'Click a title or page number to go there. Click a page header to return.',12.3,'Text',MUTED)
        y = 112
        for (chapter, keys), (accent,tint) in zip(CHAPTERS.items(),ACCENTS):
            self.block(LEFT,y,WIDTH,24,tint,4)
            self.label(LEFT+10,y+16.5,chapter,12,'TextB',accent)
            self.link(LEFT,y,WIDTH,24,PAGE[keys[0]])
            y += 41
            for key in keys:
                self.entry(y, TOPICS[key].title, PAGE[key], 23, accent)
                y += 23
            y += 1
        self.entry(y, 'Alphabetical index', INDEX, 23, ACCENTS[-1][0])
        assert y < 735, y
        self.rule(LEFT,739,RIGHT)
        self.label(LEFT,762,'Voyelles   /   User manual',10.5,'TextB',MUTED)
        self.label(RIGHT,763,'2',13,'TextB',TEAL,'right')
        self.c.showPage()

    def image(self, key, x, y, w):
        img = self.figures[key]
        a,b = img.getSize()
        h = w*b/a
        self.c.drawImage(img, x, H-y-h, w, h, mask='auto')
        return h

    def example(self, key, y, room, accent, tint):
        if key in ('start','map','audio'):
            w, h = self.figures[key].getSize()
            width = min(WIDTH-4, (room-4)*w/h)
            if key == 'audio':
                width = min(width, 455)
            x = (W-width)/2
            if key == 'start':
                self.block(x-1,y-1,width+2,width*h/w+2,'#CDDDE2')
            return self.image(key,x,y,width)
        if key == 'lesson':
            w = min(122, (room-1)*244/320)
            h = w*320/244
            self.block(LEFT,y,WIDTH,h,'#F9F4EC',6)
            for i,sound in enumerate(('i','y','u')):
                self.image(sound,W/2+(i-1)*155-w/2,y,w)
            return h
        if key == 'daily':
            self.label(LEFT,y+13,'A 10-minute routine with two activities',12.5,'TextB',accent)
            self.block(LEFT,y+26,173,9,accent,4)
            self.block(LEFT+176,y+26,344,9,'#319A95',4)
            self.label(LEFT,y+56,'Warm-up   ·   3 min 20 s',11,'TextB')
            self.label(LEFT+176,y+56,'Adaptive minimal pairs   ·   6 min 40 s',11,'TextB',TEAL)
            return 60
        if key == 'rhythm':
            self.label(LEFT,y+14,'Vous avez réservé une chambre ?',19,'BookI',accent)
            for j,(name,color,pts) in enumerate([
                ('Reference','#2D5B9E', [8,0,13,4,10,20,3,-4,7,29]),
                ('My voice','#BD5225', [8,-3,8,4,15,12,3,-1,-7,-4])]):
                self.label(LEFT,y+52+19*j,name,11,'TextB',color)
                self.c.setLineWidth(2.3)
                self.c.setStrokeColor(HexColor(color))
                path = self.c.beginPath()
                baseline = H-y-53
                path.moveTo(LEFT+90, baseline+pts[0])
                for i, v in enumerate(pts[1:], start=1):
                    xx, yy = LEFT+90+i*47, baseline+v
                    path.curveTo(xx-24, baseline+pts[i-1], xx-24, yy, xx, yy)
                self.c.drawPath(path)
            self.label(LEFT,y+94,'Example   ·   The reference rises on the last word. Try lifting your voice there.',11,'Text',MUTED)
            return 97
        rows = {
            'practice': [('Vowel','/y/ alone'),('Word','rue'),('Phrase','Tu as vu la rue ?')],
            'pairs': [('rue','street'),('roue','wheel')],
            'nasal': [('vin','wine'),('vent','wind'),('vont','they go')],
            'live': [('si   /i/','Lips relaxed'),('tu   /y/','Round your lips'),('tout   /u/','Tongue back')],
            'calibrate': [('Take 1','Accept take'),('Take 2','Accept take'),('Take 3','Save average')],
            'consonants': [('rue','At the start'), ('Paris','Between vowels'),('mer','At the end')],
            'links': [('les | enfants','Add the z sound'),('et | elle','Keep the t silent'),('avec | elle','Carry the k across')],
            'progress': [('Target','/y/   in tu'),('Closest misses','/u/ × 3'),('Next drill','/y/ and /u/')],
        }
        if key not in rows:
            return 0
        row = rows[key]
        w = WIDTH/len(row)
        h = min(82, room)
        self.block(LEFT,y,WIDTH,h,tint,7)
        for i, (a,b) in enumerate(row):
            x = LEFT + (i+.5)*w
            if i:
                self.block(x-w/2,y+12,.9,h-24,'#FFFFFF')
            self.label(x,y+h*.44,a,17,'TextB',accent,'center',w-16)
            self.label(x,y+h*.75,b,12.5,'Text',BODY,'center',w-14)
        return h

    def topic(self, key, chapter, first, accent, tint):
        t = TOPICS[key]
        self.page(PAGE[key],t.title,1,chapter if first else None)
        self.head(PAGE[key],chapter,accent,tint)
        self.label(LEFT,80,t.route,11.5,'TextB',accent)
        self.label(LEFT,119,t.title,29,'BookB',limit=WIDTH)
        lead = paragraph(t.intro,14,19.5,color=MUTED)
        lead.drawOn(self.c,LEFT,H-134-lead.height)
        y = 134+lead.height+18
        tip = paragraph(t.tip,12,16.5,WIDTH-60)
        foot = 688-tip.height-25
        if key == 'keys':
            self.block(LEFT,y,WIDTH,31,tint,4)
            self.label(LEFT+14,y+21,'Key',12,'TextB',accent)
            self.label(LEFT+102,y+21,'With Command or Ctrl',12,'TextB',accent)
            y += 31
            spacing = (foot-y-19)/len(t.sections)
            for heading, text in t.sections:
                p = paragraph(text,12.4,16.6,WIDTH-109)
                self.label(LEFT+14,y+spacing/2+5,heading,13.5,'TextB',INK)
                p.drawOn(self.c, LEFT+102, H-y-(spacing+p.height)/2)
                y += spacing
                self.rule(LEFT,y,RIGHT)
        else:
            n = len(t.sections)
            inset = 0 if key in ('fix','settings','progress','daily','consonants') else 34
            # Keep whole activities on a page and reserve the diagram's minimum height.
            minimum = {'start':225,'map':150,'lesson':113,'rhythm':97,'daily':60,'fix':0,'settings':0}.get(key,53)
            for pts in (12.8,12.5,12.2,12,11.8,11.5,11.2,11):
                blocks = [paragraph(s,pts,pts*1.34,WIDTH-inset) for _,s in t.sections]
                space = foot-y-sum(b.height+23 for b in blocks)
                if space >= minimum+(n+1)*10:
                    break
            room = space-(n+1)*10
            assert room >= minimum, (key,room,minimum)
            art = self.example(key,y,room,accent,tint)
            gap = (space-art)/(n+1 if art else n)
            if art:
                y += art+gap
            for i,((heading,_),p) in enumerate(zip(t.sections,blocks)):
                if inset:
                    self.block(LEFT, y-3, 23, 23,tint,12)
                    self.label(LEFT+11.5,y+13,str(i+1),11.6,'TextB',accent,'center')
                self.label(LEFT+inset,y+13,heading,14.5,'TextB',accent,limit=WIDTH-inset)
                y += 23+p.height
                p.drawOn(self.c,LEFT+inset,H-y)
                y += gap
        assert abs(y-foot) < 1 or key=='keys'
        self.block(LEFT,foot,WIDTH,tip.height+25,tint,7)
        self.label(LEFT+12,foot+25,'TIP',10,'TextB',accent)
        tip.drawOn(self.c,LEFT+46,H-foot-12-tip.height)
        self.label(LEFT,718,'See also',10.5,'TextB',MUTED)
        x = LEFT+59
        for related in t.related:
            s = TOPICS[related].title+'   '+str(PAGE[related])
            width = self.label(x,718,s,11.3,'TextB',accent,limit=218)
            self.link(x-3,700,width+6,26,PAGE[related])
            x += width+19
        assert x-19 <= RIGHT+1
        self.c.showPage()

    def index(self):
        entries = {
            'Accept take':'calibrate keys', 'Activities':'live consonants links rhythm', 'Adaptive review':'pairs daily',
            'Answer buttons':'nasal fix keys', 'Aspiration':'consonants', 'Audio check':'audio fix',
            'Backups':'settings', 'Calibration':'calibrate settings', 'Closest misses':'progress',
            'Confusion matrix':'progress', 'Connected speech':'links', 'Consonants':'consonants',
            'Daily routine':'daily progress', 'Daily workout':'daily', 'Drills':'practice progress',
            'Enchaînement':'links', 'First lesson':'lesson', 'First tries':'practice progress',
            'Free practice':'practice', 'French R':'consonants', 'French voice':'audio fix settings',
            'Fricatives':'consonants', 'Git revision':'settings', 'Guides':'map calibrate settings',
            'Headphones':'audio', 'Help':'start keys', 'Identify the word':'pairs nasal',
            'Keyboard shortcuts':'keys', 'Liaison':'links', 'Listen and repeat':'pairs nasal',
            'Listening assessment':'pairs', 'Live targets':'live daily', 'Microphone':'audio fix',
            'Minimal pairs':'pairs daily', 'Mouth position':'lesson map', 'Nasal vowels':'nasal',
            'Orange dot':'map live fix', 'Past attempts':'settings', 'Personal guide':'calibrate',
            'Pitch and rhythm':'rhythm', 'Practice library':'start daily', 'Profile':'fix settings',
            'Progress':'progress', 'Record a phrase':'practice rhythm', 'Record a vowel':'lesson practice',
            'Reductions':'links', 'Replay me':'lesson practice keys', 'Review words':'pairs progress',
            'Save average':'calibrate', 'Scores':'practice pairs nasal progress', 'Settings':'settings',
            'Shadowing':'links rhythm', 'Skip':'practice daily keys', 'Steady vowel':'live',
            'Test voice':'audio fix', 'Troubleshooting':'fix', 'Tu and tout':'lesson map',
            'Vocabulary pack':'pairs fix', 'Voicing':'consonants', 'Vowel clouds':'progress',
            'Vowel map':'map settings', 'WAV recordings':'rhythm settings', 'Weak spots':'daily',
            'Workout':'daily progress',
        }
        self.page(INDEX,'Alphabetical index',1)
        self.head(INDEX,'Quick reference',*ACCENTS[-1])
        self.label(LEFT,93,'Alphabetical index',28,'BookB')
        self.label(LEFT,119,'Click a page number to jump straight to that topic.',12.5,'Text',MUTED)
        rows = (len(entries)+1)//2
        for i,(term,keys) in enumerate(sorted(entries.items(), key=lambda v:v[0].casefold())):
            x, y = LEFT+271*(i//rows), 150+573/rows*(i%rows)
            right = x+248
            targets = keys.split()
            self.label(x,y,term,11.2,'Text',INK,limit=238-22*len(targets))
            for k in reversed(targets):
                self.label(right,y,str(PAGE[k]),11,'TextB',TEAL,'right')
                self.link(right-17,y-13,21,17,PAGE[k])
                right -= 22
            self.rule(x,y+5,x+248,'#DEE7E7',.45)
        self.c.showPage()

    def build(self):
        self.figures = illustrations()
        self.cover()
        self.contents()
        for (chapter,keys), colors in zip(CHAPTERS.items(),ACCENTS):
            for i, key in enumerate(keys):
                self.topic(key,chapter,i==0,*colors)
        self.index()
        self.c.save()


def reference_pages(source):
    """Lay out the longer, existing Markdown notes as a separate reference."""
    source = source[source.index('Allow microphone'):]
    parts = re.split(r'^##(#+)? (.+)\n',source,flags=re.M)
    sections = [(False,'Before you start',parts[0])]
    sections += [(bool(k),h,s) for k,h,s in zip(parts[1::3],parts[2::3],parts[3::3])]
    # Keep the short microphone note with the audio check.
    sections[1] = (False,sections[1][1],sections[0][2]+'\n'+sections[1][2])
    pages = []
    for child, heading, body in sections[1:]:
        content = []
        for block in re.split(r'\n\s*\n|\n(?=- |[123]\. )', body.strip()):
            if not block.strip():
                continue
            if block.startswith('|'):
                rows = [[cell.strip() for cell in row.strip('|').split('|')] for row in block.splitlines() if '---' not in row]
                table = Table(rows,colWidths=[136,128,128,128],rowHeights=21,style=[
                    ('FONTNAME',(0,0),(-1,-1),'Text'),('FONTNAME',(0,0),(-1,0),'TextB'),
                    ('FONTSIZE',(0,0),(-1,-1),11),('TEXTCOLOR',(0,0),(-1,-1),HexColor(INK)),
                    ('ROWBACKGROUNDS',(0,0),(-1,-1),[HexColor('#EAF4F3'),white])])
                table.height=table.wrap(WIDTH,H)[1]
                content.append(table)
            else:
                s = ' '.join(block.split())
                if s.startswith('- '):
                    s = '•  '+s[2:]
                content.append(paragraph(s,12.1,16.6) if len(body)>1750 else paragraph(s,13.4,19.8))
        current = []
        height = 0
        for flow in content:
            if height+flow.height > 595:
                pages.append((child,heading,current))
                heading = heading+' (continued)'
                current = []
                height = 0
            current.append(flow)
            height += flow.height+11
        pages.append((child,heading,current))
    return pages


def reference_pdf(dest, source):
    pages = reference_pages(source)
    doc = Reader(dest,'Practice reference')
    doc.cover(reference=True)
    doc.page(2,'Contents')
    doc.label(LEFT,63,'Contents',32,'BookB')
    doc.label(LEFT,92,'Detailed notes for each activity. Click the header on any topic to return here.',12,'Text',MUTED)
    entries = [(n,c,h) for n,(c,h,_) in enumerate(pages,3) if '(continued)' not in h]
    for i,(n,child,heading) in enumerate(entries):
        y = 129+i*min(28,594/(len(entries)-1))
        if not child:
            doc.block(LEFT,y-16,WIDTH,22,'#E8F5F1',3)
        doc.entry(y,heading,n,26 if child else 9,TEAL,12.2)
    doc.rule(LEFT,739,RIGHT)
    doc.label(LEFT,762,'Voyelles   /   Practice reference',10.5,'TextB',MUTED)
    doc.label(RIGHT,763,'2',13,'TextB',TEAL,'right')
    doc.c.showPage()
    for n,(child,heading,blocks) in enumerate(pages,3):
        doc.page(n,heading,int(child))
        doc.head(n,'Practice reference',*ACCENTS[0])
        doc.label(LEFT,96,heading,24,'BookB',limit=WIDTH)
        y = 120
        for flow in blocks:
            y += flow.height
            assert y < 734, (heading,y)
            flow.drawOn(doc.c,LEFT,H-y)
            y += 11
        doc.c.showPage()
    doc.c.save()


def build_manuals(out, source):
    fonts()
    Reader(out/'voyelles_user_manual.pdf','User manual').build()
    reference_pdf(out/'voyelles_reference.pdf',source)
