"""Offline OCR for the scanned two-column Le Robert dictionary."""
import argparse
import re
import sqlite3
from collections import defaultdict
from difflib import SequenceMatcher
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import os
from pathlib import Path
import subprocess
import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / 'sources/DICTIONNAIRE DES COMBINAISONS DE MOTS Le Robert.pdf'
MODEL = ROOT / 'data/tessdata'
DB = ROOT / 'data/dictionnaire.db'


def recognize(job):
    path, cache, number, *options = job
    scale = options[0] if options else 2.8
    dest = cache / f'{number:04}.tsv.gz'
    if dest.exists():
        return
    with pymupdf.open(path) as doc:
        image = doc[number-1].get_pixmap(matrix=pymupdf.Matrix(scale, scale),
                                         colorspace=pymupdf.csGRAY)
    cmd = ['tesseract', 'stdin', 'stdout', '-l', 'fra', '--psm', '3',
           '-c', 'tessedit_create_tsv=1']
    if (MODEL / 'fra.traineddata').exists():
        cmd.extend(['--tessdata-dir', str(MODEL)])
    result = subprocess.run(cmd, input=image.tobytes('pnm'), stdout=subprocess.PIPE,
                            env=dict(os.environ, OMP_THREAD_LIMIT='1'), check=True)
    if not result.stdout.startswith(b'level'):
        raise ValueError(f'No OCR text on PDF page {number}')
    temp = dest.with_suffix('.tmp')
    temp.write_bytes(gzip.compress(result.stdout, compresslevel=1))
    temp.replace(dest)


def scan(path, workers):
    cache = ROOT / 'data/ocr' / hashlib.sha256(path.read_bytes()).hexdigest()
    cache.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(path) as doc:
        if len(doc) != 1021:
            raise ValueError('Expected the 1,021-page Le Robert scan')
    jobs = ((path, cache, n) for n in range(10, 1021))
    with ProcessPoolExecutor(workers) as pool:
        for i, _ in enumerate(pool.map(recognize, jobs), 1):
            if i % 25 == 0 or i == 1011:
                print(f'{i}/1011 pages', flush=True)
    return cache


# At this rendering scale the running title ends near y=120. Read down
# each column independently, keeping state across columns and page turns.
SECTION = re.compile(r'\b(?:VERBE|ADJECTIF|NOM|ADVERBE|PRÉPOSITION)\b')
HEADING = re.compile(
    r"^(.{1,38}?)\s+(?:(?:[nrst]om|[rn]m|[nm]on)\.?\s*(?:m[ao]s\w?|f?[ée]?m)"
    r"|\w{1,4}\.?\s+(?:m[ao]s[cë]?|f[ée]m|invar))\b", re.I)
WORD = re.compile(r"[a-zà-ÿœ]+(?:[-’'][a-zà-ÿœ]+)*")


def word_rows(path):
    groups = defaultdict(list)
    with gzip.open(path, 'rt', encoding='utf8') as f:
        for row in f:
            cells = row.rstrip('\n').split('\t', 11)
            if cells[0] != '5' or len(cells) != 12 or not cells[11].strip():
                continue
            x, y, w, h = map(int, cells[6:10])
            if y < 140 or y > 2300 or h > 110:
                continue
            col = int(x >= 833)
            groups[(col, *cells[2:5])].append((x, y, w, h, float(cells[10]), cells[11]))
    ordered = sorted(groups.items(), key=lambda g: (g[0][0], min(t[1] for t in g[1])))
    for (col, *_), words in ordered:
        yield col, words


def lines(path):
    for col, words in word_rows(path):
        raw = ' '.join(t[-1] for t in words)
        margin = words[0][0] - col*675
        # The scan uses centred dots of two sizes. Tesseract often reads
        # them as punctuation. Keep true colons introducing examples.
        parts, scores = [], []
        for x, y, width, height, score, token in words:
            if x-col*675 < 210 and width < 25 and not token.isalpha():
                continue
            if not any(c.isalnum() for c in token) and (height <= 10 or token in ('.', '+', '«', '»', '·', '-')):
                token = '·'
            elif any(c.isalpha() for c in token):
                scores.append(score)
            parts.append(token)
        yield raw, margin, ' '.join(parts), round(sum(scores)/max(1, len(scores)), 1)


def section(raw):
    if not SECTION.search(raw) or len(raw) > 85:
        return None
    clean = re.sub(r"^[^\w]+", "", raw)
    return re.sub(r"^\w{1,2} +(?=[^+ ])", "", clean).strip()


def anchor(label):
    if not label or ' + ' not in label:
        return ''
    chunks = label.split(' + ')
    value = chunks[-1] if SECTION.search(chunks[0]) else chunks[0]
    return value.split(' (')[0].strip(' :.,').replace('(s)', '').lower()


def heading(raw, following):
    match = HEADING.search(raw)
    if not match:
        return None
    name = re.sub(r"^[^a-zà-ÿœ]*", "", match[1].lower())
    candidate = anchor(following)
    if candidate and (WORD.fullmatch(candidate) or SequenceMatcher(None, name, candidate).ratio() >= .75):
        if candidate == name + 's':
            return name
        return candidate
    return name.split(' (')[0] or None


def join_headings(rows):
    """Rejoin wrapped noun labels, glosses and construction titles."""
    i = 0
    while i < len(rows):
        raw, margin, text, confidence = rows[i]
        i += 1
        if margin < 214:
            while i < len(rows):
                after, x, _, _ = rows[i]
                wrap = (raw.endswith('-') and (section(raw) or HEADING.search(after))
                        or raw.endswith('+') and SECTION.match(after)
                        or HEADING.search(raw) and raw.count('(') > raw.count(')')
                        and x < 214 and not section(after) and not HEADING.search(after))
                if not wrap:
                    break
                raw = (raw[:-1] if raw.endswith('-') else raw + ' ') + after
                i += 1
        yield raw, margin, text, confidence


def records(cache):
    article = 0
    pattern = name = ''
    for page in range(10, 1021):
        content = list(lines(cache / f'{page:04}.tsv.gz'))
        yield 'page', (page, '\n'.join(row[0] for row in content), cache.name)
        content = list(join_headings(content))
        group = []
        for i, (raw, margin, text, confidence) in enumerate(content):
            title = None
            if margin < 214 and HEADING.search(raw):
                following = next(filter(None, (section(r[0]) for r in content[i+1:i+4])), None)
                title = heading(raw, following)
            label = section(raw) if margin < 226 else None
            inferred = anchor(label)
            if (not title and inferred and WORD.fullmatch(inferred)
                    and inferred.rstrip('s') != name.rstrip('s')
                    and SequenceMatcher(None, inferred, name).ratio() < .8):
                title = inferred
            if title or label or margin < 210:
                if group:
                    yield from split_group(article, page, pattern, group)
                    group = []
            if title:
                article += 1
                name = title
                pattern = label or ''
                yield 'article', (article, title, raw, page)
            elif label:
                pattern = label
            elif raw.startswith(('REM.', 'REM ', 'EX.')):
                pattern = 'Remarque'
                group.append((raw, confidence))
            elif article and pattern and text:
                group.append((text, confidence))
        if group:
            yield from split_group(article, page, pattern, group)


def split_group(article, page, pattern, group):
    text = re.sub(r'(?<=\w)-\n(?=\w)', '', '\n'.join(t for t, _ in group)).replace('\n', ' ')
    score = round(sum(c for _, c in group)/len(group), 1)
    for part in ([text] if pattern == 'Remarque' else text.split('·')):
        part = part.strip()
        value, _, example = re.sub(r' +; +', ' : ', part).partition(':')
        if any(c.isalpha() for c in value):
            yield 'item', (article, page, pattern, value.strip(), example.strip() or None, score)


def publish(cache, db):
    from storage import initialize_schema
    initialize_schema(db)
    data = defaultdict(list)
    for kind, values in records(cache):
        data[kind].append(values)
    if len(data['page']) != 1011 or not data['article'] or not data['item']:
        raise ValueError('Incomplete OCR import')
    blank = [number for number, text, _ in data['page'] if not text]
    if blank:
        print('Pages without recognised text:', blank)
        with pymupdf.open(PDF) as doc:
            for number in blank:
                pixels = doc[number-1].get_pixmap(colorspace=pymupdf.csGRAY).samples
                if pixels.count(b'\xff') < len(pixels)*0.999:
                    raise ValueError(f'Unexpected empty OCR on page {number}')
    # Run the image analysis before acquiring a write lock. Append split
    # partners after all original IDs have been assigned.
    from robert_review import inspect_pages
    from repair_robert import update_rows
    candidates = defaultdict(list)
    names = {article: word for article, word, *_ in data['article']}
    for cid, (article, page, pattern, value, example, _) in enumerate(data['item'], 1):
        if pattern != 'Remarque' and example and ':' in example:
            candidates[page].append((cid, names[article], value, example))
    changes = [row for row in inspect_pages(cache, candidates, strict=True) if row[6]]
    with db:
        db.execute('DELETE FROM collocations_robert')
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='corrections_robert'").fetchone():
            db.execute('DELETE FROM corrections_robert')
        db.execute('DELETE FROM articles_robert')
        db.execute('DELETE FROM pages_robert')
        db.executemany('INSERT INTO pages_robert VALUES (?,?,?)', data['page'])
        db.executemany('INSERT INTO articles_robert VALUES (?,?,?,?)', data['article'])
        db.executemany('''INSERT INTO collocations_robert
            (article_id,page_pdf,construction,expression,exemple,confiance)
            VALUES (?,?,?,?,?,?)''', data['item'])
        update_rows(db, changes)
    print('Splits:', len(changes))
    print({k:len(v) for k,v in data.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    cache = scan(PDF, args.workers)
    DB.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(DB, timeout=30)
    try:
        publish(cache, connection)
    finally:
        connection.close()
