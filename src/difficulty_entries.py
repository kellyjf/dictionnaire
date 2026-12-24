"""Read dictionary-sized entries from the existing difficulties outline."""
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from pathlib import Path
import re
import sqlite3
import unicodedata

import pymupdf as pdf

import difficulty_index

ROOT = Path(__file__).resolve().parents[1]


def key(text):
    # Retain accents (a and à are distinct), but tolerate OCR splits such as Fai re.
    text = unicodedata.normalize('NFC', text.casefold()).replace('’', "'").replace('œ', 'oe')
    return ''.join(text.split()).strip('[]')


@dataclass(frozen=True)
class Heading:
    book: str
    title: str
    page: int
    mark: tuple
    end: tuple | None
    next_title: str


def page_table(db):
    # Grammar owns the original "pages" name in a merged database.
    return 'pages_difficultes' if db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='library_files'").fetchone() else 'pages'


def connect(index):
    return sqlite3.connect(index.resolve().as_uri() + '?mode=ro', uri=True, timeout=0.1)


@lru_cache(maxsize=2)
def headings(index, stamp):
    result = {}
    with closing(connect(index)) as db:
        rows = db.execute(
            'SELECT book,title,page,x,y,w,h FROM outline WHERE section=0 ORDER BY book,entry'
        ).fetchall()
    for i, (book, title, page, *mark) in enumerate(rows):
        if not title or Path(book).name != book:
            continue
        following = rows[i+1] if i+1 < len(rows) and rows[i+1][0] == book else None
        item = Heading(book, title, page, tuple(mark), following[2:5] if following else None,
                       following[1] if following else '')
        for name in set(re.split(r'\s*[,;/]\s*', title)):
            if name:
                result.setdefault(key(name), []).append(item)
    return result


def matches(index, word):
    try:
        return headings(index, index.stat().st_mtime_ns).get(key(word), ())
    except (OSError, sqlite3.Error):
        return ()


def source(directory, book):
    path = directory / book
    return path if path.is_file() else directory.parent / book


def excerpt(doc, item, edition):
    """Clip from this heading up to the next, in book reading order."""
    columns = 2 if edition == 'Larousse' else 1
    last = {'Larousse': 161, 'Hanse': 1031}.get(edition, len(doc))
    stop, end_x, end_y = item.end or (min(last, len(doc)), 999, 9999)
    for number in range(item.page, min(stop, len(doc)) + 1):
        page = doc[number-1]
        # Larousse has mirrored inner margins on recto and verso pages.
        split = (175 if number % 2 else 163) if columns == 2 else page.rect.width
        edges = (0, split, page.rect.width) if columns == 2 else (0, split)
        for col in range(columns):
            start_col = int(item.mark[0] >= split)
            end_col = min(columns-1, int(end_x >= split))
            if number == item.page and col < start_col or number == stop and col > end_col:
                continue
            top = 30 if columns == 2 else 24
            bottom = 478 if columns == 2 else page.rect.height
            if number == item.page and col == start_col:
                top = item.mark[1] - 1
            if number == stop and col == end_col:
                bottom = min(bottom, end_y)
            if top >= bottom:
                continue
            clip = pdf.Rect(edges[col], top, edges[col+1], bottom)
            text = page.get_text('text', clip=clip, sort=True)
            if text.strip():
                yield number, text


def stored_text(index, item):
    """Use the page index when a searchable copy is unavailable."""
    end = item.end[0] if item.end else item.page
    with closing(connect(index)) as db:
        for number, body in db.execute(
                f'SELECT page,body FROM {page_table(db)} WHERE book=? AND page BETWEEN ? AND ? ORDER BY page',
                (item.book, item.page, end)):
            if number == item.page:
                start = body.casefold().find(item.title.casefold())
                if start >= 0:
                    body = body[start:]
            if number == end and item.next_title:
                pos = body.casefold().find(item.next_title.casefold(), 1)
                if pos >= 0:
                    body = body[:pos]
            if body.strip():
                yield number, body


def render(index, directory, items):
    from interface_language import ui
    parts = []
    jumps = []
    for i, item in enumerate(items):
        path = source(directory, item.book)
        copy = ROOT / 'exports' / (path.stem + ' - OCR.pdf')
        edition = None
        pages = []
        try:
            with pdf.open(copy if copy.is_file() else path) as doc:
                edition = difficulty_index.edition(path, len(doc))
                pages = list(excerpt(doc, item, edition))
        except (OSError, RuntimeError, ValueError):
            pass
        if not pages:
            try:
                pages = list(stored_text(index, item))
            except (OSError, sqlite3.Error):
                pass
        label = escape(edition or path.stem)
        jumps.append(f'<a href="entry:{i}">{label} · p. {item.page}</a>')
        parts.append(f'<h3><a name="entry{i}">{label}</a> · {escape(item.title)}</h3>')
        previous = None
        for number, text in pages or [(item.page, 'Texte indisponible.')]:
            if number != previous:
                previous = number
                parts.append(f'<a href="difficulty:{i}/{number}" style="color:#14675f">'
                             + ui('Ouvrir dans Difficultés · PDF {} ↗').format(number) + '</a>')
            text = re.sub(r'\xad\s*', '', text)
            text = re.sub(r'(?<=\w)-\s*\n\s*(?=[a-zà-ÿ])', '', text)
            for paragraph in re.split(r'\n\s*(?=\d{1,2}\s*\.\s|[©@]\s)|\n\s*\n', text):
                if paragraph.strip():
                    parts.append('<p>' + escape(' '.join(paragraph.split())) + '</p>')
    if len(jumps) > 1:
        parts.insert(0, ' &nbsp;·&nbsp; '.join(jumps))
    return ''.join(parts)
