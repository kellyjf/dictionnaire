"""Read-only audit of Le Robert examples with possible missing separators."""

from collections import defaultdict
from contextlib import closing
import base64
import csv
import json
import hashlib
import re
import sqlite3
from statistics import median

import cv2
import numpy as np
import pymupdf

from ocr import DB, PDF, ROOT, word_rows


def markers(image):
    """Isolated squares and centred dots. Paired colon dots have ink above/below."""
    ink = (image < 145).astype("uint8")
    result = defaultdict(list)
    for x, y, w, h, area in cv2.connectedComponentsWithStats(ink)[2][1:]:
        if not (4 <= w <= 11 and 4 <= h <= 12 and 14 <= area and area >= 0.54 * w * h and abs(w - h) <= 3):
            continue
        if not 140 <= y <= 2320:
            continue
        if ink[y - 9 : y + h + 9, x - 2 : x + w + 2].sum() != area:
            continue
        result[y + h // 2].append((x + w // 2, w, h))
    return result


def compact(text):
    return "".join(c for c in text if c.isalnum() or c in ":;").replace(";", ":")


def page_map(tsv, image):
    """Locate candidate breaks in reading order, retaining the OCR character offsets."""
    dots = markers(image)
    positions = {}
    spans = []
    length = 0
    tokens = []
    for col, words in word_rows(tsv):
        ymid = round(median(y + h / 2 for x, y, w, h, _, t in words))
        line = []
        for x, y, w, h, _, t in words:
            if x - col * 675 < 210 and w < 25 and not t.isalpha():
                continue
            if not any(c.isalnum() for c in t) and h <= 10:
                continue
            text = compact(t)
            if not text:
                continue
            tokens.append(text)
            line.append((x, x + w, t, length))
            spans.append((length, length + len(text), x, y, w, h))
            length += len(text)
        if not line:
            continue
        for row in range(ymid - 6, ymid + 8):
            for cx, w, h in dots[row]:
                if line[0][0] - 39 <= cx <= line[0][0] - 12 and w >= 7 and h >= 7:
                    positions[line[0][3]] = "square"
                for i, (left, right, t, start) in enumerate(line):
                    if not left - 24 <= cx <= right + 3:
                        continue
                    if i and line[i - 1][1] - 3 <= cx <= left + 3:
                        positions[start] = "dot"
                    for match in re.finditer(r"[:;.,·+\-]", t):
                        guessed = left + (right - left) * (match.start() + 0.5) / len(t)
                        if abs(guessed - cx) <= min(22, 5 + (right - left) * 0.08):
                            positions[start + len(compact(t[: match.start()]))] = "dot"
    return "".join(tokens), positions, spans


def slant(ink):
    """Compare the alignment of vertical strokes at the upright and italic angles."""
    if min(ink.shape) < 10:
        return 0
    # Italic stems move left towards the baseline.
    edges = cv2.Sobel(ink, cv2.CV_32F, 1, 0)
    upper = edges[:-9, 3:-3]
    lower = edges[9:]
    upright = (upper * lower[:, 3:-3]).sum()
    italic = (upper * lower[:, 1:-5]).sum()
    return float((italic - upright) / (np.square(upper).sum() + 1))


CONNECTORS = set("de à faire être laisser en pour la le sur dans une les au aux du sa un par sous "
                 "des se mettre contre avec sans avoir prendre rendre son perdre donner ses entre "
                 "passer comme bien leur".split())


def confident(parts, offsets, words):
    """Require upright partners and italic examples, even at visible dots."""
    for (expr, example), (left, right) in zip(parts, offsets):
        label = re.sub(r"\([^()]*\)", "", expr).strip()
        if (not re.fullmatch(r"[a-zà-öø-ÿœæÀ-ÖØ-ÝŒ][\w ’'/-]*", label)
                or len(label.split()) > 6 or label.casefold() in {"etc", "rem", "ex"}
                or expr.count("(") != expr.count(")") or expr.startswith("(")):
            return False
        # Two adjacent content words may still hide a missed dot.
        if " " in label and not CONNECTORS.intersection(label.split()):
            return False
        if any(len(token) > 19 or token.isupper() for token in label.split()):
            return False
        boundary = left + len(compact(expr))
        upright = [s for a, b, s in words if left <= a < boundary]
        if not upright or upright[0] > -0.10 or median(upright) > -0.12:
            return False
        if example:
            italic = [s for a, b, s in words if boundary < a < right]
            if len(italic) < 2 or median(italic) < 0.035 or italic[-1] < -0.18:
                return False
    return True


def propose(value, example, mapping, image, strict=False):
    stream, marks, spans = mapping
    original = value + " : " + example if example else value
    needle = compact(original)
    start = stream.find(needle)
    if start < 0 or stream.find(needle, start + 1) >= 0:
        return [], "unmatched"
    chars = [m.start() for m in re.finditer(r"[^\W_]|[:;]", original)]
    end = start + len(chars)
    words = []
    for a, b, x, y, w, h in spans:
        if a >= end:
            break
        if a < start or h < 13 or w < 15:
            continue
        letters = [p for p in range(a, min(b, end)) if stream[p].isalpha()]
        if letters:
            words.append((letters[0], letters[-1], slant(image[y : y + h, x : x + w])))
    breaks = {}

    def split_at(pos, reason):
        idx = chars[pos - start]
        if original[idx] in ":;":
            breaks[idx] = (idx + 1, reason)
        else:
            sep = re.search(r"[\s·.+,\-]+(?=[(\[{]*$)", original[:idx])
            if sep and sep.start() > 0:
                breaks[sep.start()] = (sep.end(), reason)

    for pos, reason in marks.items():
        if not start < pos < end:
            continue
        if stream[pos - 1] in ":;":
            pos -= 1
        if pos <= start:
            continue
        if stream[pos] != ":":
            following = next((s for a, b, s in words if a == pos), None)
            if following is not None and following > 0 and reason != "square":
                continue
        split_at(pos, reason)

    colons = [i for i in range(start, end) if stream[i] == ":"]
    last = None
    for i, pos in enumerate(colons):
        stop = colons[i + 1] if i + 1 < len(colons) else end
        after = [s for a, b, s in words if pos < a < stop][:3]
        if chars[pos - start] in breaks:
            continue
        # A run of upright partners often follows a dot misread as a colon.
        if after and after[0] < -0.20 and (len(after) == 1 or after[1] < -0.10 or after[0] < -0.38):
            split_at(pos, "upright")
            continue
        if last is not None:
            before = [(a, s) for a, b, s in words if last < a < pos]
            if before and not any(chars[last - start] < p < chars[pos - start] for p in breaks):
                # Example text is italic. A return to upright type before
                # the next example is a missed partner boundary.
                j = len(before)
                while j and before[j - 1][1] < -0.08:
                    j -= 1
                if 0 < j < len(before) and before[j][1] < -0.25 and before[j - 1][1] > 0.04:
                    split_at(before[j][0], "type change")
        last = pos

    if not breaks:
        return [], "no marker"
    chunks = []
    offsets = []
    prev = 0
    for i, (j, reason) in sorted(breaks.items()):
        if i < prev:
            continue
        offsets.append((start + len(compact(original[:prev])), start + len(compact(original[:i]))))
        chunks.append(original[prev:i].strip())
        prev = j
    offsets.append((start + len(compact(original[:prev])), end))
    chunks.append(original[prev:].strip())
    parts = []
    for chunk in chunks:
        expr, _, ex = chunk.partition(":")
        if not any(c.isalpha() for c in expr) or ":" in ex:
            return [], "ambiguous"
        parts.append((expr.strip(), ex.strip()))
    if strict and not confident(parts, offsets, words):
        return [], "verify type"
    return parts, " + ".join(sorted(set(r for j, r in breaks.values())))


def excerpt(image, mapping, value, example):
    """Include the surrounding line in each affected column for visual verification."""
    stream, _, spans = mapping
    needle = compact(value + ":" + example if example else value)
    start = stream.find(needle)
    if start < 0 or stream.find(needle, start + 1) >= 0:
        return ""
    clips = []
    for left, right in [(145, 824), (825, 1504)]:
        bounds = [
            (y, y + h)
            for a, b, x, y, w, h in spans
            if a < start + len(needle) and b > start and left <= x < right
        ]
        if bounds:
            top = max(0, min(y for y, _ in bounds) - 38)
            bottom = max(y for _, y in bounds) + 38
            clips.append(image[top:bottom, left:right])
    if not clips:
        return ""
    ok, jpg = cv2.imencode(".jpg", np.vstack(clips), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return base64.b64encode(jpg).decode("ascii") if ok else ""


def review(strict=False):
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    cache = ROOT / "data/ocr" / digest
    pages = defaultdict(list)
    with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("SELECT DISTINCT sha256_pdf FROM pages_robert").fetchall() != [(digest,)]:
            raise ValueError("Source PDF mismatch")
        for page, cid, word, expr, ex in db.execute("""SELECT c.page_pdf,c.id,a.lemme,c.expression,c.exemple
              FROM collocations_robert c JOIN articles_robert a ON c.article_id=a.id
              WHERE instr(c.exemple,':')>0 AND (?=0 OR c.construction!='Remarque') ORDER BY c.page_pdf,c.id""", (strict,)):
            pages[page].append((cid, word, expr, ex))
    yield from inspect_pages(cache, pages, strict)


def inspect_pages(cache, pages, strict):
    if not pages:
        return
    with pymupdf.open(PDF) as doc:
        for page, items in pages.items():
            pix = doc[page - 1].get_pixmap(matrix=pymupdf.Matrix(2.8, 2.8), colorspace=pymupdf.csGRAY)
            image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
            mapping = page_map(cache / f"{page:04}.tsv.gz", image)
            for cid, word, expr, ex in items:
                parts, reason = propose(expr, ex, mapping, image, strict)
                yield (
                    cid,
                    page,
                    word,
                    reason,
                    expr,
                    ex,
                    parts,
                    "" if strict else excerpt(image, mapping, expr, ex),
                )


def export():
    destination = ROOT / "exports"
    destination.mkdir(exist_ok=True)
    template = (ROOT / "src/robert_review.html").read_text(encoding="utf8")
    head, tail = template.split("/*ROWS*/")
    with (
        (destination / "robert-review.csv").open("w", encoding="utf8", newline="") as out,
        (destination / "robert-review.html").open("w", encoding="utf8") as html,
    ):
        writer = csv.writer(out)
        writer.writerow(["id", "pdf", "lemme", "indice", "expression", "exemple", "proposition"])
        html.write(head)
        for row in review():
            parts = row[-2]
            writer.writerow([*row[:6], " | ".join(a + (" : " + b if b else "") for a, b in parts)])
            html.write(json.dumps(row, ensure_ascii=False).replace("<", r"\u003c") + ",\n")
        html.write(tail)


if __name__ == "__main__":
    export()
