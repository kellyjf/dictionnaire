"""Add two-way navigation to the three Dictionnaire Visuel volumes."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
TOC = 6
VOLUMES = {'Alimentation et cuisine': 41, 'Arts et architecture': 54, 'Être humain': 44}


def entries(page):
    words = page.get_text('words')
    for left, right, edge in [(23, 193, 36), (203, 375, 216)]:
        column = [w for w in words if left <= w[0] < right]
        numbers = sorted((w for w in column if w[4].isdigit()), key=lambda w: w[1])
        for i, w in enumerate(numbers):
            number = int(w[4])
            heading = w[0] < edge
            text = sorted((v for v in column if abs(v[1]-w[1]) < 2 and v[0] > w[0]), key=lambda v: v[0])
            title = ' '.join(v[4] for v in text)
            if not title:
                raise ValueError(f'Missing label at page {number}')
            bottom = w[1] + (22 if heading and number != 169 else 10)
            if i+1 < len(numbers):
                bottom = min(bottom, numbers[i+1][1]-.5)
            yield number, title, heading, pdf.Rect(left, w[1]-.5, right, bottom)


def link(page, rect, target):
    page.insert_link(dict(kind=pdf.LINK_GOTO, **{'from': rect}, page=target, to=pdf.Point(0, 0)))


def upgrade(source, output, expected):
    with pdf.open(source) as doc:
        rows = list(entries(doc[TOC]))
        if len(rows) != expected:
            raise ValueError(f'Unexpected TOC size: {len(rows)}')
        # In these editions printed page n is at zero-based PDF index n.
        returns = set()
        for n in range(8, len(doc)-1):
            page = doc[n]
            words = page.get_text('words')
            if not words:
                continue
            footer = next((w for w in words if w[4] == str(n) and w[1] > page.rect.height*.85), None)
            if not footer:
                raise ValueError(f'Check pagination on PDF page {n+1}')
            x = footer[2]+7 if footer[0] < 100 else footer[0]-45
            y = footer[3] + 6
            rect = pdf.Rect(x-2, y-9, x+40, y+3)
            if any(rect.intersects(pdf.Rect(w[:4])) for w in words):
                raise ValueError(f'Footer collision on page {n}')
            page.insert_text((x, y), 'Sommaire', fontsize=7, fontname='hebo', color=(.08,.35,.35))
            link(page, rect | pdf.Rect(footer[:4]), TOC)
            returns.add(n)
        outline = [[1, 'Présentation', 5], [1, 'Table des matières', TOC+1]]
        for n, title, heading, rect in rows:
            if n not in returns:
                raise ValueError(f'Invalid destination {n}')
            link(doc[TOC], rect, n)
            outline.append([1 if heading else 2, title, n+1])
        if not doc.get_toc():
            doc.set_toc(outline)
        with TemporaryDirectory(dir=output.parent) as tmp:
            path = Path(tmp)/'linked.pdf'
            doc.save(path, deflate=True)
            with pdf.open(path) as result:
                links = result[TOC].get_links()
                assert len(doc) == len(result) and len(links) == len(rows)
                for n, _, _, rect in rows:
                    hits = [l['page'] for l in links if l['from'].contains((rect.tl+rect.br)*.5)]
                    assert hits == [n], hits
                for n in returns:
                    page = result[n]
                    assert any(l['page'] == TOC and page.get_textbox(l['from']).find('Sommaire') >= 0
                               for l in page.get_links()), n
            path.replace(output)
    print(output.name, len(rows), len(returns), flush=True)


if __name__ == '__main__':
    folder = ROOT/'exports'
    folder.mkdir(exist_ok=True)
    for source in sorted((ROOT/'sources').glob('Le Dictionnaire Visuel*.pdf')):
        name = unicodedata.normalize('NFC', source.stem.split(' - ')[-1])
        if name in VOLUMES:
            upgrade(source, folder/f'Visuel - {name}.pdf', VOLUMES[name])
