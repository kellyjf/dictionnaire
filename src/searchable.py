"""Add invisible, positioned French text to a copy of the original scans."""
import argparse
from functools import lru_cache
import gzip
from collections import defaultdict
from statistics import median
import unicodedata

import pymupdf as fitz
from ocr import PDF, ROOT, recognize, scan

OUTPUT = ROOT / 'exports' / (PDF.stem + ' - OCR.pdf')
FONT = fitz.Font('helv')


@lru_cache(maxsize=60000)
def encoded(word):
    # Standard Helvetica uses WinAnsi, including French accents and œ.
    raw = unicodedata.normalize('NFC', word).encode('cp1252', 'replace')
    return raw.hex(), FONT.text_length(raw.decode('cp1252'), fontsize=1)


def overlay(doc, page, tsv):
    # Use the cached TSV's original canvas dimensions. PDF y increases upward.
    with gzip.open(tsv, 'rt', encoding='utf8') as src:
        next(src)
        dims = next(src).split('\t')
        sx = page.rect.width / int(dims[8])
        sy = page.rect.height / int(dims[9])
        commands = ['q BT /helv 1 Tf 3 Tr']
        lines = defaultdict(list)
        for line in src:
            fields = line.rstrip('\n').split('\t', 11)
            if len(fields) != 12 or fields[0] != '5' or not fields[11].strip():
                continue
            x, y, width, height = map(int, fields[6:10])
            if width and height:
                lines[tuple(fields[2:5])].append((x,y,width,height,fields[11]))
        for words in lines.values():
            # One baseline per printed line improves phrase selection.
            letters = [w for w in words if any(ch.isalpha() for ch in w[4])] or words
            size = sy * median(w[3] for w in letters) / (FONT.ascender - FONT.descender)
            centre = median(w[1] + w[3]/2 for w in letters)
            baseline = page.rect.height - centre*sy - size*(FONT.ascender+FONT.descender)/2
            for x, _, width, _, token in words:
                word, advance = encoded(token)
                if advance > 0:
                    commands.append(f'{width*sx/advance:.3f} 0 0 {size:.3f} {x*sx:.2f} {baseline:.2f} Tm <{word}> Tj')
    if len(commands) == 1:
        return
    commands.append('ET Q')
    page.insert_font(fontname='helv')
    page.wrap_contents()
    # One compressed stream per page keeps the scan images unchanged.
    contents = page.get_contents()
    stream = doc.get_new_xref()
    doc.update_object(stream, '<<>>')
    doc.update_stream(stream, '\n'.join(commands).encode('ascii'))
    refs = ' '.join(f'{xref} 0 R' for xref in contents + [stream])
    doc.xref_set_key(page.xref, 'Contents', f'[{refs}]')


def export(cache):
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix('.tmp.pdf')
    with fitz.open(PDF) as doc:
        for number, page in enumerate(doc, 1):
            recognize((PDF, cache, number))
            overlay(doc, page, cache / f'{number:04}.tsv.gz')
        doc.save(temp, deflate=True)
    with fitz.open(temp) as result:
        if len(result) != 1021 or not result[100].search_for('blessure'):
            raise ValueError('OCR export verification failed')
    temp.replace(OUTPUT)
    print(OUTPUT)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=4)
    export(scan(PDF, parser.parse_args().workers))
