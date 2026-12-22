"""Positioned index for the Larousse and Hanse editions in sources/."""

from pathlib import Path
import re
import sqlite3
from contextlib import closing
import sys

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
VERSION = 1


def edition(path, length):
    name = path.name.lower()
    if "larousse" in name and length == 162:
        return "Larousse"
    if "hanse" in name and length == 1032:
        return "Hanse"


def printed(book, page):
    if book == "Larousse":
        return page - 3 if 4 <= page <= 161 else None
    if book == "Hanse":
        return page if 5 <= page <= 1031 else None


def hanse(doc):
    """The hanging indent is narrower than the body and numbered paragraphs."""
    entry = last = 0
    for number in range(17, 1032):
        lines = [
            line
            for block in doc[number - 1].get_text("dict", flags=0)["blocks"]
            for line in block["lines"]
            if line["bbox"][1] > 24
        ]
        for line in sorted(lines, key=lambda line: line["bbox"][1]):
            x, y, right, bottom = line["bbox"]
            spans = line["spans"]
            text = "".join(span["text"] for span in spans).strip()
            if x < 27 and re.match(r"^\[?[A-ZÀ-ÖØ-ÞŒ]", text):
                title = spans[0]["text"].strip()
                if len(title) <= 2 or len(title) > 44 or ", " in title:
                    title = re.split(r"[,.]| \(", text)[0][:50]
                if title in ("A", "À") and text.startswith(("A ", "À ")):
                    title = "À" + text[1:].partition(".")[0].partition(", ")[0][:36]
                title = title.strip(" ,.;:")
                if not title:
                    continue
                entry += 1
                last = 0
                yield entry, number, x, y, right - x, bottom - y, title, 0, ""
                match = re.search(r"\s(?:1|l|I)\s*\.\s+", text[:70])
                if match:
                    yield entry, number, x, y, right - x, bottom - y, title, 1, text[match.end() :][:80]
                    last = 1
            elif entry and 39 < x < 56:
                match = re.match(r"^(\d(?:\s?\d)?|l|I)\s*\.\s*(.*)", text)
                if not match:
                    continue
                k = int(match[1].replace(" ", "").replace("l", "1").replace("I", "1"))
                if 1 <= k <= max(3, last + 2):
                    yield entry, number, x, y, right - x, bottom - y, title, k, match[2][:80]
                    last = k
        if number % 50 == 0:
            print(number, flush=True)


def larousse_boxes(page):
    import cv2
    import numpy as np

    pix = page.get_pixmap(matrix=pdf.Matrix(3, 3))
    rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3)
    r, g, b = cv2.split(rgb.astype("int16"))
    purple = (b > r + 12) & (b > g + 14) & (r < 170)
    red = (r > g + 25) & (b > g + 10) & (g < 160)
    boxes = []
    for circle, mask in enumerate((purple, red)):
        for stats in cv2.connectedComponentsWithStats(mask.astype("uint8"))[2][1:]:
            x, y, w, h, area = map(int, stats)
            if not (89 < y < 1430 and (10 < x < 112 or 460 < x < 590)):
                continue
            if circle:
                if not (18 <= w <= 38 and 20 <= h <= 33 and area > 200):
                    continue
            elif w <= 28 or h < 24 or area < w * h * 0.38:
                continue
            boxes.append((x, y, w, h, circle, rgb[y : y + h, x : x + w].copy()))
    return sorted(boxes, key=lambda box: (box[0] > 450, box[1]))


def headings(images):
    """Read white-on-purple labels as black-on-white strips in batches."""
    import cv2
    import numpy as np
    import subprocess

    strips = []
    for i, img in enumerate(images):
        mono = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        for part in np.array_split(mono, 2 if len(mono) > 80 else 1):
            bw = np.where(part > 172, 0, 255).astype("uint8")
            bw[:2, :] = bw[-2:, :] = bw[:, :2] = bw[:, -2:] = 255
            strips.append((i, cv2.resize(bw, (int(img.shape[1] * 52 / len(bw)), 44))))
    result = [[] for _ in images]
    cmd = ["tesseract", "stdin", "stdout", "-l", "fra", "--psm", "6", "-c", "tessedit_create_tsv=1"]
    model = ROOT / "data/tessdata"
    if (model / "fra.traineddata").exists():
        cmd.extend(["--tessdata-dir", str(model)])
    for a in range(0, len(strips), 35):
        sheet = np.full((35 * 76, 840), 255, np.uint8)
        batch = strips[a : a + 35]
        for j, (_, img) in enumerate(batch):
            sheet[j * 76 + 15 : j * 76 + 59, 20 : 20 + img.shape[1]] = img
        tsv = subprocess.check_output(cmd, input=cv2.imencode(".png", sheet)[1].tobytes())
        for line in tsv.decode().splitlines():
            fields = line.split("\t")
            if fields[0] == "5":
                pos = (int(fields[7]) + int(fields[9]) // 2) // 76
                if pos < len(batch):
                    result[batch[pos][0]].append(fields[-1])
    return [
        re.sub(r" [a-zA-Z]$", "", " ".join(parts).strip(" _|.!,:;}")).strip().upper() for parts in result
    ]


# Correct common OCR confusions in the reversed-out heading type.
FIX = {
    "ADIJECTIF VERBAL": "ADJECTIF VERBAL",
    "(S) AGIR": "(S’) AGIR",
    "ASYNDËÈTE": "ASYNDÈTE",
    "DE 4": "DE",
    "DEVOIR HU": "DEVOIR",
    "DIEU SAIT QUE..., SE": "DIEU SAIT QUE…, SI…",
    "LÉVITER": "ÉVITER",
    "FÜT-CE": "FÛT-CE",
    "IL YA": "IL Y A",
    "CINFINETIF": "INFINITIF",
    "MAIORITÉ": "MAJORITÉ",
    "LLE": "LE",
    "NOUSS": "NOUS",
    "ORDINAE": "ORDINAL",
    "": "PEINE",
    "LA) PLUPART": "(LA) PLUPART",
    "PLÛT À DIEU (AU CIEL": "PLÛT À DIEU (AU CIEL)",
    "RELATIVE LU": "RELATIVE",
    "SOUPIRAEL": "SOUPIRAIL",
    "UN 4": "UN",
    "Y À": "Y",
    "RAREMENT À": "RAREMENT",
    "RELATIF À": "RELATIF",
    "SAVOIR À": "SAVOIR",
    "SI À": "SI",
    "SUBORDINATION À": "SUBORDINATION",
}

# Roman-numeral subdivisions restart the red numbering at 1.
RESTARTS = {
    "ACCORD": (3,),
    "CE": (2,),
    "DÉTERMINANT": (7,),
    "EN": (6,),
    "INFINITIF": (4,),
    "NE": (6,),
    "PARTICIPE": (5, 7),
    "QUOI": (3,),
}


def clean(label):
    label = label.rstrip(" -'»").replace(" )", "").replace(", . ", ", ").replace("_", "")
    label = label.replace("’'", "’").replace(" L(", " (")
    return FIX.get(label, label)


def larousse(doc, path):
    boxes = []
    for n in range(6, 162):
        boxes.extend((n, *box) for box in larousse_boxes(doc[n - 1]))
        if n % 20 == 0:
            print(n, flush=True)
    labels = iter(headings([box[-1] for box in boxes if not box[-2]]))
    entry = main = k = 0
    active = ""
    copy = ROOT / "exports" / (path.stem + " - OCR.pdf")
    with pdf.open(copy if copy.exists() else path) as text_doc:
        last_page = None
        for n, x, y, w, h, circle, img in boxes:
            if not circle:
                title = clean(next(labels))
                entry += 1
                if h > 42:
                    active = title
                    main = entry
                    k = seen = 0
                yield entry, n, x / 3, y / 3, w / 3, h / 3, title, 0, ""
                continue
            if n != last_page:
                words = text_doc[n - 1].get_text("words")
                last_page = n
            parts = sorted(
                (left, word)
                for left, top, r, bottom, word, *_ in words
                if x + 10 < left * 3 < x + 423 and abs((top + bottom) * 1.5 - y - h / 2) < 16
            )
            snippet = " ".join(word for _, word in parts)
            if seen in RESTARTS.get(active, ()):
                k = 0
            seen += 1
            k += 1
            yield main, n, x / 3, y / 3, 141, h / 3, active, k, snippet


def build(path, destination):
    with pdf.open(path) as doc:
        book = edition(path, len(doc))
        if not book:
            raise ValueError(path)
        rows = list(larousse(doc, path) if book == "Larousse" else hanse(doc))
    with closing(sqlite3.connect(destination)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS outline(
            book TEXT,entry INTEGER,page INTEGER,x REAL,y REAL,w REAL,h REAL,
            title TEXT,section INTEGER,preview TEXT)""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS layouts(book TEXT PRIMARY KEY,stamp INTEGER,version INTEGER)"
        )
        db.execute("DELETE FROM outline WHERE book=?", (path.name,))
        db.executemany(
            "INSERT INTO outline VALUES (?,?,?,?,?,?,?,?,?,?)", ((path.name, *row) for row in rows)
        )
        db.execute(
            "INSERT OR REPLACE INTO layouts VALUES(?,?,?)", (path.name, path.stat().st_mtime_ns, VERSION)
        )


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
