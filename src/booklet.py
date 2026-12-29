"""Linked Nuances booklets, imposed for single-sided cut-and-stack printing."""
from dataclasses import dataclass, field
from html import escape
from math import ceil
from io import BytesIO
from PIL import Image
import unicodedata

from reportlab import rl_config
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from booklet_material import group_material
from nuance_chapters import CHAPTERS
from nuance_format import summary_runs

# PDF accepts binary JPEG streams directly. ASCII85 adds about 25% to their size.
rl_config.useA85 = False

# Maximum pixel dimensions and JPEG quality. Only the embedded copies change.
IMAGE_PRESETS = {
    'smallest': (432, 288, 60),
    'subcompact': (576, 384, 70),
    'compact': (768, 512, 74),
    'standard': (1024, 683, 82),
    'high': (1550, 1000, 91),
}

INK = HexColor('#20334A')
TEAL = HexColor('#14675F')
BLUE = HexColor('#386FA2')
GOLD = HexColor('#BD692F')
RULE = HexColor('#BED4CF')
PAPER = HexColor('#FAF6EB')
# Indexed by stable chapter ID, independent of the groups selected for export.
CHAPTER_TINTS = tuple(map(HexColor, (
    '#F0F1F2', '#FCE7EC', '#E1F2EA', '#E6EBFC', '#FFF0D8',
    '#EFE5FA', '#DDF3F4', '#FFE6D9', '#EAF3D9', '#DFEDFA',
    '#F9E5F4', '#FFF6CE', '#E3E8F0',
)))
MARGIN = 21
PAPERS = {'Letter': letter, 'A4': A4}


def order(group):
    return sort_key(group.title)


def sort_key(text):
    return unicodedata.normalize('NFKD', text.casefold().replace('œ','oe')).encode('ascii','ignore')


def sheets(count, up, cut_stack=True):
    """Read across the sheet for readers or down each pile for cut-and-stack."""
    depth = ceil(count / up)
    for i in range(depth):
        slots = range(i, depth * up, depth) if cut_stack else range(i * up, (i + 1) * up)
        yield [n if n < count else None for n in slots]


def reader_sheets(count, up, starts, *, cover=True):
    """Keep section breaks physical. Empty slots never consume logical page numbers."""
    if cover and up in (1,2,4):
        try:
            from folio_press.layout import Settings, sides
        except ModuleNotFoundError:
            pass  # Portable dictionary installations can still work independently.
        else:
            yield from sides(count, Settings(up=up), starts)
            return
    boundaries = sorted({0, *starts, count} | ({1} if cover else set()))
    for start, end in zip(boundaries, boundaries[1:]):
        for offset in range(start, end, up):
            yield range(offset, min(offset + up, end))


def paragraph(text, font='Helvetica', size=9.5, color=INK):
    value = escape(text.replace('\u202f', ' ').replace('\xa0', ' ')).replace('\n','<br/>')
    return Paragraph(value, ParagraphStyle('body', fontName=font, fontSize=size,
                                           leading=size*1.2, textColor=color, allowOrphans=1))


@dataclass
class Page:
    heading: str
    blocks: list = field(default_factory=list)
    used: float = 0
    chapter_page: int = 0
    chapter: int | None = None


def photo(path, quality):
    width, height, jpeg_quality = IMAGE_PRESETS[quality]
    with Image.open(path) as original:
        original.thumbnail((width, height), Image.Resampling.LANCZOS)
        image = original.convert('RGBA')
        matte = Image.new('RGB', image.size, 'white')
        matte.paste(image, mask=image.getchannel('A'))
        stream = BytesIO()
        matte.save(stream, format='JPEG', quality=jpeg_quality, optimize=True)
    stream.seek(0)
    return ImageReader(stream)


def definition_table(group, width, size, padding):
    rows = [['Mot', 'Nuance', 'Exemple en contexte']]
    terms = group.terms()
    widths = {term: stringWidth(term, 'Helvetica-Bold', size) for term in terms}
    inset = 2*padding + 1
    first = min(width*.32, max(width*.20, max(widths.values()) + inset))
    rest = width - first
    for term in terms:
        nuance, example = group.contrasts.get(term, ('', ''))
        label_size = size * max(.88, (first-inset)/max(first-inset, widths[term]))
        label = [paragraph(term, 'Helvetica-Bold', label_size, TEAL)]
        if term in group.cecr:
            label.append(paragraph(group.level_label(term), size=size*.82, color=HexColor('#53697a')))
        rows.append([label,
                     paragraph(nuance, size=size), paragraph(example, size=size)])
    return comparison_table(rows, [first, rest*.475, rest*.525], size, padding)


def expression_table(entries, width, size, padding):
    rows = [['Expressions', 'Sens', 'Exemple']]
    for (phrase, meaning, example), members in entries.items():
        label = [paragraph(phrase, 'Helvetica-Bold', size, TEAL),
                 paragraph(' · '.join(members), size=size*.85, color=HexColor('#53697a'))]
        rows.append([label, paragraph(meaning or '—', size=size),
                     paragraph(example or '—', 'Helvetica-Oblique', size)])
    return comparison_table(rows, [width*.30, width*.33, width*.37], size, padding)


def comparison_table(rows, widths, size, padding):
    return Table(rows, colWidths=widths,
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


def comparison(group, width, height, pictures, compact=False, english=True, material=None,
               *, small_picture=False):
    """Lay out each group independently. Split long paragraphs on line boundaries."""
    pages = [Page('NUANCES')]
    def para(text, font='Helvetica', size=9.5, color=INK):
        return paragraph(text, font, size * (.9 if compact else 1), color)
    capacity = height - 67

    def advance():
        pages.append(Page('SUITE    /    ' + group.title[:32]))

    def add(blocks, *, flow=False):
        total = sum(p.wrap(width, height)[1] + gap for p, gap in blocks)
        if not flow and pages[-1].used and total <= capacity and pages[-1].used + total > capacity:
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
        fraction = .13 if small_picture else (.235 if compact else .31)
        scale = min(width/iw, height*fraction/ih)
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
    if material:
        entries, lists = group_material(group, material)
        if entries:
            pages[-1].used += 4
            grid = expression_table(entries, width, size, 3 if compact else 4.5)
            add([(grid, 6)], flow=True)
        if lists:
            pages[-1].used += 4
            heading = [(para('Collocations', 'Helvetica-Bold', 10, TEAL), 4)]
            for term, phrases in lists:
                text = f'<font color="#14675f"><b>{escape(term)}</b></font>  ·  {escape(phrases)}'
                block = Paragraph(text, ParagraphStyle('collocations', fontName='Helvetica',
                                  fontSize=size, leading=size*1.25, textColor=INK))
                if heading and capacity - pages[-1].used < 5*size:
                    advance()
                add(heading + [(block, 5)])
                heading = []
    if len(pages) > 1 and not compact:
        smaller = comparison(group, width, height, pictures, compact=True, english=english,
                             material=material)
        if len(smaller) < len(pages):
            return smaller
    return pages


def rule(c, x, y, end):
    c.setStrokeColor(RULE)
    c.setLineWidth(.45)
    c.line(x, y, end, y)


def cover_details(groups, collections, pictures):
    """Only consider memberships and artwork of groups in this export."""
    labels = {name for g in groups for name in collections.get(g.id, ())}
    names = sorted(labels, key=sort_key)
    if collections and not names:
        names = ['Sans étiquette']
    picture = next((g for g in groups if pictures and (not labels or collections.get(g.id))
                    and g.picture.is_file()), None)
    return names, picture


def draw_page(c, page, number, width, height, total, groups, cover, quality, reader):
    m = MARGIN
    right = width - m
    if number == 0 and cover is not None:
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
        names, picture = cover
        top = height - 152
        if names:
            c.setFillColor(TEAL)
            c.setFont('Helvetica-Bold', 8)
            c.drawString(m, top-8, 'COLLECTIONS' if len(names) > 1 else 'COLLECTION')
            top -= 14
            for size in (13, 11, 9, 8):
                label = paragraph('   ·   '.join(names), 'Helvetica-Bold', size, INK)
                label.wrap(width-2*m, height)
                if label.height <= (top-85)*.45:
                    break
            if label.height > top-120:
                raise ValueError('Trop de noms de collections pour la couverture.')
            top -= label.height
            label.drawOn(c, m, top)
            top -= 12
        available = top-70
        if picture:
            c.drawImage(photo(str(picture.picture), quality), m, 70, width-2*m, available,
                        preserveAspectRatio=True, anchor='c', mask='auto')
        else:
            radius = min(43, available*.4)
            for i, color in enumerate((INK, TEAL, GOLD)):
                c.setStrokeColor(color)
                c.setLineWidth(1.5)
                c.circle(width/2+(i-1)*radius*.77, 70+available/2, radius, stroke=1)
        rule(c, m, 55, right)
        c.setFillColor(TEAL)
        c.setFont('Helvetica-Bold', 9)
        c.drawString(m, 36, f'{len(groups)} groupe' + ('s' if len(groups)>1 else ''))
        c.drawRightString(right, 36, 'Sommaire  >')
        c.linkRect('', 'p1', (right-90, 24, right, 51), relative=1, thickness=0)
        return
    if page.chapter is not None:
        c.setFillColor(CHAPTER_TINTS[page.chapter])
        c.rect(m-5, height-27, right-m+10, 19, stroke=0, fill=1)
    c.setFillColor(TEAL)
    c.setFont('Helvetica-Bold', 8)
    c.drawString(m, height-21, page.heading)
    if reader and page.chapter_page:
        end = min(right, m + stringWidth(page.heading, 'Helvetica-Bold', 8) + 5)
        c.linkRect('', f'p{page.chapter_page}', (m-3, height-26, end, height-9),
                   relative=1, thickness=0)
    rule(c, m, height-27, right)
    for offset, block in page.blocks:
        top = height-36-offset
        if isinstance(block, (Paragraph, Table)):
            block.drawOn(c, m, top-block.wrap(width-2*m, height)[1])
        elif isinstance(block, DirectoryEntry):
            left = m + block.x
            end = left + block.width
            title, target = block.label, block.target
            if block.chapter is not None:
                c.setFillColor(CHAPTER_TINTS[block.chapter])
                c.rect(left-5, top-title.height-2, block.width+10, title.height+5, stroke=0, fill=1)
            title.drawOn(c, left, top-title.height)
            c.setFillColor(TEAL)
            c.setFont('Helvetica-Bold', 7.8 if block.dense else 9)
            c.drawRightString(end, top-title.style.fontSize, str(target+1))
            if not block.dense and title.style.fontName == 'Helvetica-Bold':
                rule(c, left, top-title.height-2, end)
            c.linkRect('', f'p{target}', (left, top-title.height-1, end, top), relative=1, thickness=0)
        else:
            path, w, h = block
            c.drawImage(photo(path, quality), (width-w)/2, top-h, w, h, mask='auto')
    rule(c, m, 25, right)
    c.setFillColor(TEAL)
    c.setFont('Helvetica', 8)
    if cover is not None:
        c.drawString(m, 13, 'Sommaire' if number != 1 else 'Couverture')
        c.linkRect('', 'p1' if number != 1 else 'p0', (m, 6, m+70, 24), relative=1, thickness=0)
    if page.chapter_page:
        c.drawCentredString(width/2, 13, 'Dans le sommaire')
        c.linkRect('', f'p{page.chapter_page}', (width/2-38, 6, width/2+38, 24), relative=1, thickness=0)
    if total > 1:
        c.drawRightString(right, 13, f'{number+1}  /  {total}')


@dataclass
class DirectoryEntry:
    label: Paragraph
    destination: tuple
    x: float
    width: float
    target: int = 0
    dense: bool = False
    chapter: int | None = None


def contents_pages(sections, chapters, titles, inner, height, thematic):
    """Flow chapter headings and indented groups together, keeping headings with the first row."""
    pages = [Page('SOMMAIRE')]
    locations = {}
    inset = 16 if thematic else 0

    def add(label, destination, indent=0, gap=4, chapter=None):
        page = pages[-1]
        page.blocks.append((page.used, DirectoryEntry(label, destination, indent, inner-indent, chapter=chapter)))
        page.used += label.height + gap

    def new_page():
        pages.append(Page('SOMMAIRE    /    SUITE'))

    for n in sections:
        for i, group in enumerate(chapters[n]):
            terms = [escape(t) for t in group.terms()]
            text = f'<b>{terms[0]}</b>'
            if len(terms) > 1:
                text += '   <font color="#53697A">·  ' + '  ·  '.join(terms[1:]) + '</font>'
            row = Paragraph(text, ParagraphStyle('terms', fontName='Helvetica', fontSize=10, leading=12))
            row.wrap(inner-inset-32, height)
            if thematic and (not i or pages[-1].used + row.height > height-67):
                title = titles[n] + ('   /   suite' if i else '')
                heading = paragraph(title, 'Helvetica-Bold', 11, TEAL)
                heading.wrap(inner-32, height)
                if pages[-1].used + 9 + heading.height + 6 + row.height > height-67:
                    new_page()
                if pages[-1].used:
                    pages[-1].used += 9
                add(heading, ('group', group.id), gap=6, chapter=n)
            elif pages[-1].used + row.height > height-67:
                new_page()
            if pages[-1].used + row.height > height-67:
                raise ValueError('Groupe trop long pour le sommaire.')
            locations[group.id] = len(pages)  # Cover is page zero.
            add(row, ('group', group.id), inset)
    index = paragraph('Index des mots', 'Helvetica-Bold', 11, TEAL)
    index.wrap(inner-32, height)
    if pages[-1].used + 9 + index.height > height-67:
        new_page()
    if pages[-1].used:
        pages[-1].used += 9
    add(index, ('index',))
    return pages, locations


def word_index(groups, inner, height):
    """One compact link per word and group, ordered down each column."""
    words = [(term, g) for g in groups for term in g.terms()]
    words.sort(key=lambda pair: (sort_key(pair[0]), order(pair[1])))
    pages = [Page('INDEX DES MOTS')]
    columns = max(2, int(inner // 114))
    width = (inner - 12 * (columns - 1)) / columns
    col = 0
    for term, group in words:
        label = paragraph(term, 'Helvetica', 8.3)
        label.wrap(width-21, height)
        if label.height > height-67:
            raise ValueError('Terme trop long pour l’index.')
        if pages[-1].used + label.height > height-67:
            col += 1
            if col == columns:
                pages.append(Page('INDEX DES MOTS    /    SUITE'))
                col = 0
            pages[-1].used = 0
        entry = DirectoryEntry(label, ('group', group.id), col*(width+12), width, dense=True)
        pages[-1].blocks.append((pages[-1].used, entry))
        pages[-1].used += label.height + 1.5
    return pages


def plan_booklet(groups, inner, height, pictures, compact, english, thematic, *,
                 full_booklet=True, material=None):
    pages = []
    bookmarks = []
    targets = {}
    chapters = {}
    for group in groups:
        chapters.setdefault(group.chapter if thematic else 0, []).append(group)
    sections = sorted(chapters, key=lambda n: n or len(CHAPTERS))
    titles = {n: (f'{n:02d}   ' if n else '') + CHAPTERS[n] for n in sections}
    locations = {}
    if full_booklet:
        pages.append(Page('Nuances'))
        bookmarks.extend([('Nuances', 0, 0), ('Sommaire', 1, 0)])
        toc, locations = contents_pages(sections, chapters, titles, inner, height, thematic)
        pages.extend(toc)
    for n in sections:
        members = chapters[n]
        if thematic:
            bookmarks.append((titles[n], len(pages), 0))
        for group in members:
            targets['group', group.id] = len(pages)
            bookmarks.append((group.title, len(pages), int(thematic)))
            body = comparison(group, inner, height, pictures, compact=compact, english=english,
                              material=material)
            # A handout can often fit on one page with a smaller illustration.
            # Only keep that version if it avoids a continuation page.
            if not full_booklet and not compact and len(body) > 1 and pictures and group.picture.is_file():
                fitted = comparison(group, inner, height, pictures, compact=True, english=english,
                                    material=material, small_picture=True)
                if len(fitted) == 1:
                    body = fitted
            if thematic:
                for page in body:
                    if page.heading == 'NUANCES':
                        page.heading = titles[n].upper()
                    page.chapter_page = locations.get(group.id, 0)
                    page.chapter = n
            pages.extend(body)
    if full_booklet:
        targets['index',] = len(pages)
        bookmarks.append(('Index des mots', len(pages), 0))
        pages.extend(word_index(groups, inner, height))
    for page in pages:
        for _, block in page.blocks:
            if isinstance(block, DirectoryEntry):
                block.target = targets[block.destination]
    return pages, bookmarks


def export_booklet(path, groups, paper='Letter', up=1, pictures=True, english=True, thematic=False,
                   collections=None, cut_stack=True, quality='standard', *, full_booklet=True,
                   material=None):
    if quality not in IMAGE_PRESETS:
        raise ValueError('Qualité d’image inconnue.')
    groups = sorted(groups, key=order)
    if not groups or up not in (1, 2, 4):
        raise ValueError('Sélection ou format invalide.')
    cut_stack = up > 1 and cut_stack
    sw, sh = PAPERS[paper]
    if up == 2:
        sw, sh = sh, sw
    cols, rows = (2 if up > 1 else 1), (2 if up == 4 else 1)
    scale = 1.15 if full_booklet and up == 1 else 1
    w, h = sw / cols / scale, sh / rows / scale
    inner = w - 2*MARGIN
    pages, bookmarks = plan_booklet(groups, inner, h, pictures, up == 4, english, thematic,
                                    full_booklet=full_booklet, material=material)
    cover = cover_details(groups, collections or {}, pictures) if full_booklet else None
    c = Canvas(str(path), pagesize=(sw, sh), pageCompression=1)
    c.setTitle('Nuances · Les mots en contexte')
    body = bookmarks[2:-1] if full_booklet else bookmarks
    chapter_starts = {n for _, n, level in body if level == 0} if thematic else set()
    if cut_stack:
        layout = sheets(len(pages), up)
    else:
        starts = chapter_starts | {body[0][1]}
        if full_booklet:
            starts.add(bookmarks[-1][1])
        layout = reader_sheets(len(pages), up, starts, cover=full_booklet)
    for sheet in layout:
        for slot, n in enumerate(sheet):
            if n is None:
                continue
            if full_booklet and n == 0 and not cut_stack and up > 1:
                c.bookmarkPage('p0', fit='XYZ', left=0, top=sh, zoom=0)
                draw_page(c, pages[0], 0, sw, sh, len(pages), groups, cover, quality, reader=True)
                continue
            x = (slot % cols) * sw / cols
            y = sh - (1 + slot // cols)*sh/rows
            c.bookmarkPage(f'p{n}', fit='XYZ', left=x, top=y+sh/rows, zoom=0)
            # ReportLab keys outline titles by destination, even for nested entries.
            if thematic and n in chapter_starts:
                c.bookmarkPage(f'chapter{n}', fit='XYZ', left=x, top=y+sh/rows, zoom=0)
            c.saveState()
            c.translate(x, y)
            c.scale(scale, scale)
            draw_page(c, pages[n], n, w, h, len(pages), groups, cover, quality, reader=not cut_stack)
            c.restoreState()
        if cut_stack:
            c.setDash(2, 3)
            c.setLineWidth(.3)
            c.setStrokeColor(HexColor('#A0AAA8'))
            c.line(sw/2, 0, sw/2, sh)
            if up == 4:
                c.line(0, sh/2, sw, sh/2)
        c.showPage()
    for title, n, level in bookmarks:
        destination = f'chapter{n}' if thematic and n in chapter_starts and level == 0 else f'p{n}'
        c.addOutlineEntry(title, destination, level=level)
    c.save()
    return len(pages)
