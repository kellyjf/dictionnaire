"""Read dictionary-sized entries from the existing difficulties outline."""
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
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
    entry: int = 0
    section: int = 0
    preview: str = ''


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
            'SELECT book,title,page,x,y,w,h,entry FROM outline WHERE section=0 ORDER BY book,entry'
        ).fetchall()
    for i, (book, title, page, *mark, entry) in enumerate(rows):
        if not title or Path(book).name != book:
            continue
        following = rows[i+1] if i+1 < len(rows) and rows[i+1][0] == book else None
        item = Heading(book, title, page, tuple(mark), following[2:5] if following else None,
                       following[1] if following else '', entry)
        for name in set(re.split(r'\s*[,;/]\s*', title)):
            if name:
                result.setdefault(key(name), []).append(item)
    return result


def matches(index, word):
    try:
        return headings(index, index.stat().st_mtime_ns).get(key(word), ())
    except (OSError, sqlite3.Error):
        return ()


def book_name(book):
    name = Path(book).stem
    return next((label for label in ('Hanse', 'Larousse') if label.lower() in name.lower()), name)


def entries(db, book):
    """Yield section starts, preserving the following boundary for reviewed links."""
    if Path(book).name != book:
        return
    # Older custom indexes may contain only the heading and its coordinates.
    fields = {row[1] for row in db.execute('PRAGMA table_info(outline)')}
    preview = 'preview' if 'preview' in fields else "''"
    rows = db.execute(f"""SELECT title,entry,page,x,y,w,h,section,{preview} FROM outline
                          WHERE book=? ORDER BY entry,rowid""", (book,)).fetchall()
    for i,(title,entry,page,x,y,w,h,section,hint) in enumerate(rows):
        following = rows[i+1] if i+1<len(rows) else None
        if not section and following and following[1]==entry and following[7]:
            continue
        yield Heading(book,title,page,(x,y,w,h),following[2:5] if following else None,
                      (following[8] or following[0]) if following else '',entry,section,hint or '')


@lru_cache(maxsize=6)
def book_entries(index, stamp, book):
    with closing(connect(index)) as db:
        grouped = {}
        for item in entries(db,book):
            grouped.setdefault(item.entry,[]).append(item)
        return grouped


def sections(index, heading):
    try:
        grouped = book_entries(index,index.stat().st_mtime_ns,heading.book)
        return [item for item in grouped.get(heading.entry,()) if item.title==heading.title]
    except (OSError,sqlite3.Error):
        return []


def source(directory, book):
    path = directory / book
    return path if path.is_file() else directory.parent / book


def column_split(edition, number, width):
    # Larousse has mirrored inner margins on recto and verso pages.
    return (175 if number % 2 else 163) if edition == 'Larousse' else width


def excerpt(doc, item, edition):
    """Clip from this heading up to the next, in book reading order."""
    columns = 2 if edition == 'Larousse' else 1
    last = {'Larousse': 161, 'Hanse': 1031}.get(edition, len(doc))
    stop, end_x, end_y = item.end or (min(last, len(doc)), 999, 9999)
    for number in range(item.page, min(stop, len(doc)) + 1):
        page = doc[number-1]
        split = column_split(edition, number, page.rect.width)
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


def read_excerpt(directory, item):
    path = source(directory, item.book)
    copy = ROOT / 'exports' / (path.stem + ' - OCR.pdf')
    edition = None
    pages = []
    try:
        use_ocr = copy.is_file() and (not path.is_file() or copy.stat().st_mtime >= path.stat().st_mtime)
        with pdf.open(copy if use_ocr else path) as doc:
            edition = difficulty_index.edition(path, len(doc))
            pages = list(excerpt(doc, item, edition))
    except (OSError, RuntimeError, ValueError):
        pass
    return pages
