"""Linked Nuances booklets, imposed for single-sided cut-and-stack printing."""
from dataclasses import dataclass, field
from html import escape
from math import ceil
from io import BytesIO
from PIL import Image
import unicodedata

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from nuance_format import summary_runs

INK = HexColor('#20334A')
TEAL = HexColor('#14675F')
BLUE = HexColor('#386FA2')
GOLD = HexColor('#BD692F')
RULE = HexColor('#BED4CF')
PAPER = HexColor('#FAF6EB')
MARGIN = 21
PAPERS = {'Letter': letter, 'A4': A4}


def order(group):
    return unicodedata.normalize('NFKD', group.title.casefold().replace('œ','oe')).encode('ascii','ignore')


def sheets(count, up):
    """Read each slot from top to bottom of the stack before the next slot."""
    depth = ceil(count / up)
    for i in range(depth):
        yield [n if n < count else None for n in range(i, depth * up, depth)]


def paragraph(text, font='Helvetica', size=9.5, color=INK):
    value = escape(text.replace('\u202f', ' ').replace('\xa0', ' ')).replace('\n','<br/>')
    return Paragraph(value, ParagraphStyle('body', fontName=font, fontSize=size,
                                           leading=size*1.2, textColor=color, allowOrphans=1))


@dataclass
class Page:
    heading: str
    blocks: list = field(default_factory=list)
    used: float = 0


def photo(path):
    # Encode only the print copy at a practical resolution for small pages.
    with Image.open(path) as original:
        original.thumbnail((1550, 1000))
        image = original.convert('RGBA')
        matte = Image.new('RGB', image.size, 'white')
        matte.paste(image, mask=image.getchannel('A'))
        stream = BytesIO()
        matte.save(stream, format='JPEG', quality=91)
    stream.seek(0)
    return ImageReader(stream)


def definition_table(group, width, size, padding):
    rows = [['Mot', 'Nuance', 'Exemple en contexte']]
    terms = group.terms()
    longest = max((stringWidth(word, 'Helvetica-Bold', size)
                   for term in terms for word in term.split()), default=0)
    first = min(width*.30, max(width*.20, longest + 2*padding + 1))
    rest = width - first
    for term in terms:
        nuance, example = group.contrasts.get(term, ('', ''))
        label = [paragraph(term, 'Helvetica-Bold', size, TEAL)]
        if term in group.cecr:
            label.append(paragraph(' · '.join(group.cecr[term]) or '—', size=size*.82, color=HexColor('#53697a')))
        rows.append([label,
                     paragraph(nuance, size=size), paragraph(example, size=size)])
    return Table(rows, colWidths=[first, rest*.475, rest*.525],
                 repeatRows=1, splitInRow=1, style=TableStyle([
        ('GRID', (0, 0), (-1, -1), .45, HexColor('#dce7e5')),
        ('BACKGROUND', (0, 0), (-1, 0), HexColor('#e4efed')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [HexColor('#ffffff'), HexColor('#f3f8f7')]),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONT', (0, 0), (-1, 0), 'Helvetica-Bold', size, size*1.2),
        ('TEXTCOLOR', (0, 0), (-1, 0), HexColor('#244e50')),
        *[(side+'PADDING', (0, 0), (-1, -1), padding)
          for side in ('LEFT', 'RIGHT', 'TOP', 'BOTTOM')],
    ]))


def summary_paragraphs(group, size, english):
    style = ParagraphStyle('summary', fontName='Helvetica-Oblique' if english else 'Helvetica',
                           fontSize=size, leading=size*1.27, textColor=BLUE if english else INK,
                           allowOrphans=1)
    color = '#315f8b' if english else '#14675f'
    listed = ParagraphStyle('member', parent=style, leftIndent=12, bulletIndent=2,
                            bulletFontSize=size, bulletColor=BLUE if english else TEAL)
    for bullet, runs in summary_runs(group.english if english else group.explanation, group.terms(), english):
        chunks = []
        for kind, word in runs:
            value = escape(word.replace('\u202f', ' '))
            if kind == 'term':
                value = f'<font color="{color}"><b>{value}</b></font>'
            elif kind == 'quote':
                font = 'Helvetica-Oblique'
                value = f'<font name="{font}" color="{color if english else "#465e72"}">{value}</font>'
            chunks.append(value)
        yield Paragraph(''.join(chunks), listed if bullet else style, bulletText='•' if bullet else None)


def comparison(group, width, height, pictures, compact=False, english=True):
    """Lay out each group independently. Split long paragraphs on line boundaries."""
    pages = [Page('NUANCES')]
    def para(text, font='Helvetica', size=9.5, color=INK):
        return paragraph(text, font, size * (.9 if compact else 1), color)
    capacity = height - 67

    def advance():
        pages.append(Page('SUITE    /    ' + group.title[:32]))

    def add(blocks):
        total = sum(p.wrap(width, height)[1] + gap for p, gap in blocks)
        if pages[-1].used and total <= capacity and pages[-1].used + total > capacity:
            advance()
        for p, gap in blocks:
            while True:
                page = pages[-1]
                h = p.wrap(width, height)[1]
                remaining = capacity - page.used
                if h <= remaining:
                    page.blocks.append((page.used, p))
                    page.used += h + gap
                    break
                parts = p.split(width, remaining) if remaining > 0 else []
                if len(parts) == 2:
                    parts[0].wrap(width, height)
                    page.blocks.append((page.used, parts[0]))
                    p = parts[1]
                elif not page.used:
                    raise ValueError('Paragraphe trop long pour le format choisi.')
                advance()

    size = 8.5 if compact else 9.5
    add([(para(group.title, 'Helvetica-Bold', 16), 5)])
    grid = definition_table(group, width, size, 3 if compact else 4.5)
    add([(grid, 8)])
    if pictures and group.picture.is_file():
        with Image.open(group.picture) as image:
            iw, ih = image.size
        scale = min(width/iw, (height*(.235 if compact else .31))/ih)
        w, h = iw*scale, ih*scale
        if pages[-1].used + h > capacity:
            advance()
        pages[-1].blocks.append((pages[-1].used, (str(group.picture), w, h)))
        pages[-1].used += h + (5 if compact else 9)
    heading = [(para('À retenir', 'Helvetica-Bold', 10, TEAL), 4)]
    for translated in ([False, True] if english else [False]):
        for index, line in enumerate(summary_paragraphs(group, size, translated)):
            if translated and not index and not heading:
                pages[-1].used += 7
            add(heading + [(line, 3 if compact else 5)])
            heading = []
    if len(pages) > 1 and not compact:
        smaller = comparison(group, width, height, pictures, compact=True, english=english)
        if len(smaller) < len(pages):
            return smaller
    return pages


def rule(c, x, y, end):
    c.setStrokeColor(RULE)
    c.setLineWidth(.45)
    c.line(x, y, end, y)


def draw_page(c, page, number, width, height, total, groups, cover):
    m = MARGIN
    right = width - m
    if number == 0:
        c.setFillColor(PAPER)
        c.rect(0, 0, width, height, fill=1, stroke=0)
        c.setFillColor(TEAL)
        c.rect(m, height-38, 36, 3, fill=1, stroke=0)
        c.setFont('Helvetica-Bold', 8)
        c.drawString(m, height-56, 'DICTIONNAIRE    /    FRANÇAIS')
        c.setFillColor(INK)
        c.setFont('Times-Bold', 43)
        c.drawString(m, height-110, 'Nuances')
        c.setFont('Times-Italic', 15)
        c.drawString(m, height-132, 'Les mots en contexte')
        if cover:
            c.drawImage(photo(cover), m, 79, width-2*m, height-231,
                        preserveAspectRatio=True, anchor='c', mask='auto')
        else:
            for i, color in enumerate((INK, TEAL, GOLD)):
                c.setStrokeColor(color)
                c.setLineWidth(1.5)
                c.circle(width/2+(i-1)*33, height*.415, 43, stroke=1)
        rule(c, m, 55, right)
        c.setFillColor(TEAL)
        c.setFont('Helvetica-Bold', 9)
        c.drawString(m, 36, f'{len(groups)} groupe' + ('s' if len(groups)>1 else ''))
        c.drawRightString(right, 36, 'Sommaire  >')
        c.linkRect('', 'p1', (right-90, 24, right, 51), relative=1, thickness=0)
        return
    c.setFillColor(TEAL)
    c.setFont('Helvetica-Bold', 8)
    c.drawString(m, height-21, page.heading)
    rule(c, m, height-27, right)
    for offset, block in page.blocks:
        top = height-36-offset
        if isinstance(block, (Paragraph, Table)):
            block.drawOn(c, m, top-block.wrap(width-2*m, height)[1])
        elif isinstance(block[0], str):
            path, w, h = block
            c.drawImage(photo(path), (width-w)/2, top-h, w, h, mask='auto')
        else:
            title, target = block
            title.drawOn(c, m, top-title.height)
            c.setFillColor(TEAL)
            c.setFont('Helvetica-Bold', 9)
            c.drawRightString(right, top-10, str(target+1))
            rule(c, m, top-title.height-4, right)
            c.linkRect('', f'p{target}', (m, top-title.height-5, right, top+3), relative=1, thickness=0)
    rule(c, m, 25, right)
    c.setFillColor(TEAL)
    c.setFont('Helvetica', 8)
    c.drawString(m, 13, 'Sommaire' if number != 1 else 'Couverture')
    c.linkRect('', 'p1' if number != 1 else 'p0', (m, 6, m+70, 24), relative=1, thickness=0)
    c.drawRightString(right, 13, f'{number+1}  /  {total}')


def export_booklet(path, groups, paper='Letter', up=1, pictures=True, english=True):
    groups = sorted(groups, key=order)
    if not groups or up not in (1, 2, 4):
        raise ValueError('Sélection ou format invalide.')
    sw, sh = PAPERS[paper]
    if up == 2:
        sw, sh = sh, sw
    cols, rows = (2 if up > 1 else 1), (2 if up == 4 else 1)
    scale = 1.15 if up == 1 else 1
    w, h = sw / cols / scale, sh / rows / scale
    inner = w - 2*MARGIN
    toc = [Page('SOMMAIRE')]
    entries = []
    for group in groups:
        p = paragraph(group.title, 'Times-Bold', 11.5)
        size = p.wrap(inner-35, h)[1] + 10
        if size > h-67:
            raise ValueError('Titre trop long pour le sommaire.')
        if toc[-1].used + size > h-67:
            toc.append(Page('SOMMAIRE    /    SUITE'))
        entries.append((toc[-1], toc[-1].used, p))
        toc[-1].used += size
    pages = [Page('Nuances'), *toc]
    bookmarks = [('Nuances', 0), ('Sommaire', 1)]
    for group, (section, offset, p) in zip(groups, entries):
        section.blocks.append((offset, (p, len(pages))))
        bookmarks.append((group.title, len(pages)))
        pages.extend(comparison(group, inner, h, pictures, compact=up == 4, english=english))
    cover = next((str(g.picture) for g in groups if pictures and g.picture.is_file()), None)
    c = Canvas(str(path), pagesize=(sw, sh), pageCompression=1)
    c.setTitle('Nuances · Les mots en contexte')
    for sheet in sheets(len(pages), up):
        for slot, n in enumerate(sheet):
            if n is None:
                continue
            x = (slot % cols) * sw / cols
            y = sh - (1 + slot // cols)*sh/rows
            c.bookmarkPage(f'p{n}', fit='XYZ', left=x, top=y+sh/rows, zoom=0)
            c.saveState()
            c.translate(x, y)
            c.scale(scale, scale)
            draw_page(c, pages[n], n, w, h, len(pages), groups, cover)
            c.restoreState()
        if up > 1:
            c.setDash(2, 3)
            c.setLineWidth(.3)
            c.setStrokeColor(HexColor('#A0AAA8'))
            c.line(sw/2, 0, sw/2, sh)
            if up == 4:
                c.line(0, sh/2, sw, sh/2)
        c.showPage()
    for title, n in bookmarks:
        c.addOutlineEntry(title, f'p{n}')
    c.save()
    return len(pages)
