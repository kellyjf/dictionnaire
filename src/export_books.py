"""Export searchable copies. Preserve existing text layers and blank pages."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

import pymupdf as pdf
from searchable import overlay
from ocr import ROOT, recognize


def export(path):
    cache = ROOT / "data/ocr" / ("300-" + sha256(path.read_bytes()).hexdigest())
    cache.mkdir(parents=True, exist_ok=True)
    output = ROOT / "exports" / (path.stem + " - OCR.pdf")
    output.parent.mkdir(exist_ok=True)
    temp = output.with_suffix(".tmp.pdf")
    with pdf.open(path) as doc:
        pages = [
            p.number + 1
            for p in doc
            if not p.get_text().strip()
            and p.get_pixmap(matrix=pdf.Matrix(0.4, 0.4)).color_topusage()[0] < 0.9999
        ]
        print(path.name, len(pages), flush=True)
        with ProcessPoolExecutor(4) as pool:
            for _ in pool.map(recognize, ((path, cache, n, 300 / 72) for n in pages)):
                pass
        for n in pages:
            page = doc[n - 1]
            if page.rotation:
                raise ValueError(f"Rotated page {n} needs manual review")
            overlay(doc, page, cache / f"{n:04}.tsv.gz")
        doc.save(temp, deflate=True)
    with pdf.open(path) as before, pdf.open(temp) as after:
        assert len(before) == len(after)
        for n in pages:
            assert before[n - 1].get_pixmap().digest == after[n - 1].get_pixmap().digest
        print("No text detected", [n for n in pages if not after[n - 1].get_text().strip()], flush=True)
    temp.replace(output)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        export(Path(name))
