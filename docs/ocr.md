# Le Robert OCR

These scripts target the 1,021-page, two-column scan at
`sources/DICTIONNAIRE DES COMBINAISONS DE MOTS Le Robert.pdf`.
Keep that original file for the GUI page viewer. The source, generated
PDF, database and OCR cache are excluded from Git.

Install the Python dependencies from the root requirements file and
Tesseract with French data. On macOS, use `brew install tesseract tesseract-lang`.
Alternatively, install just Tesseract and place the French model
[fra.traineddata](https://github.com/tesseract-ocr/tessdata_fast/blob/main/fra.traineddata)
in `data/tessdata/`.

From the repository root with the virtual environment activated, run
the following commands sequentially.

```sh
python src/ocr.py --workers 4
python src/searchable.py --workers 4
```

The first command recognises PDF pages 10–1020, including blank dividers.
Compressed word coordinates are cached by source SHA-256 in `data/ocr/`.
Interrupted scans resume when rerun. Parsing always runs again. The import
replaces only the Robert tables and their FTS5 index in one transaction.
Reopen the GUI browser after import. The second command can run independently.
It also recognises the front and end pages and writes a separate searchable
copy under `exports/`. The scan remains visible beneath an invisible text layer.

## Data and limitations

- `pages_robert` stores the PDF page number, source hash and OCR body in column order.
- `articles_robert` stores the lemma and original heading. Numbered articles remain separate.
- `collocations_robert` stores the construction, partner text, optional example,
  PDF page and average OCR confidence for the source group. Confidence measures
  word recognition, not the accuracy of the inferred split or article assignment.
- `recherche_robert` indexes partner text for accent-insensitive reverse lookup.
  Search matches tokens, without automatic conjugation or lemmatisation.

The book uses dots of different sizes, italics and small grammatical annotations.
Some OCR readings combine multiple partners, split an example or attach a
continuation to the wrong heading. Use page links for verification. The results
remain separate from generated dictionary senses. High-confidence partner
counts provide a capped boost to the automatic vocabulary queue.

```sql
SELECT a.lemme, c.construction, c.expression, c.exemple, c.page_pdf
FROM articles_robert a JOIN collocations_robert c ON c.article_id=a.id
WHERE a.lemme='accord' ORDER BY c.id;
```

## Reading the table

The **Collocations** tab lists one OCR reading per row. **Par million**
shows the associated word’s mean book and film frequency per million words
when the complete partner text matches a frequency entry. The source has no
frequency counts for word pairs. Unknown values appear as **—** after the
ranked rows, alphabetically. Click **Mot associé** for an alphabetical view
or another header to sort by that column. Click again to reverse the order.
Select a row for the full example, speech and text selection. Click its PDF
number to check the scan.

Purple examples with a Luna credit are generated study material. The
page link identifies the source construction. The printed sentence field
remains unchanged. See [generating examples](reference.md#missing-robert-examples).

Before splitting an entry, check the printed center dots, superscript
position and register labels, and where italics begin and end. A colon can
introduce an example. A lone preposition can complete the preceding verb.
Check adjacent entries and the article heading before changing either.

## Read-only review of extra colons

Run `python src/robert_review.py` with the original PDF, its cached TSV
files and the dictionary database available. This opens SQLite in read-only
mode and closes the connection before processing the scans. No new OCR,
model calls or database updates are performed.

Open `exports/robert-review.html` locally to compare imported examples
with the scan. Filter by printed separator, typography alone or uncertain
cases. The companion CSV uses a vertical bar between proposed entries.
The ID identifies a row in the audited database.

A colon inside an example can be a misread dot, a missing boundary before
an upright partner, or punctuation between two italic examples. Proposals
are heuristics. Check the scan before accepting a split. These files do
not change the normal import process or the searchable PDF.

## Repairing merged collocations

Run `python src/repair_robert.py` for a count. With `--apply` it takes a
private SQLite backup, then splits eligible rows in a transaction and
refreshes the two review files. The importer uses the same rules. Both
paths need the matching PDF and cached TSV files.

A split needs a unique scan match, upright partners and evidence of italics
for each retained example. These are visual heuristics. They cannot correct
all spelling errors or detect all missing boundaries. Each first partner
keeps its ID and all partners retain the article link. Original text and
resulting IDs are recorded in `corrections_robert` until the next full OCR
import. The search index is rebuilt and checked before commit.
