# Reference windows

Run `python src/gui.py`. Closing the dictionary also closes its reference windows.

## Grammaire

The book browser and diagrammer ship in `src/grammar/`. The application
opens `data/grammar.db` read-only, falling back to `sources/grammar.db`.
For each of `pbu.pdf`, `precis.pdf`, `etudiant.pdf` and `enseignant.pdf`,
it checks `exports/`, then `sources/`, then the original book filename.
Keep the PDF editions matched to the database.

Install the French model once in the dictionary environment after installing
the top-level requirements. The model is large and stays outside Git.

```sh
.venv/bin/python -m spacy download fr_core_news_lg
```

The **Diagrammeur** button opens the sentence tool independently of the book
window. Use **Toutes mes questions** for a searchable table of past answers.
Double-click a row to restore its sentence and ask a follow-up. Linked terms
in answers open a separate grammar search. The **Fenêtres** menu in Grammaire
also opens **Hiérarchies**, **Recherche** and **Phrase**.
Sentence diagrams run locally with the dictionary's `.venv/bin/python`,
spaCy and `fr_core_news_lg`. **Demander à OpenAI** or Return in the question
box sends a paid request with the sentence, its automatic analysis, the
question and up to six previous exchanges for that sentence. It uses
`OPENAI_API_KEY` and `OPENAI_MODEL` (default `gpt-6-luna`). An analysis
alone never sends a question.

**Questions** searches saved questions and answers in the personal database.
The app also imports the previous grammar browser's saved answers from
`~/.config/grammaire/history.json` if present. Creating a card copies the
question and answer into the editor. Highlight a passage first to make a
fill-in-the-blank card. Saved cards link back to the exchange.

## Difficultés

Use **Ajouter des PDF** or copy books to `sources/difficultes/` and click
**Actualiser**. The app also detects filenames containing “difficultés”
directly in `sources/`. Use unique filenames. Search ignores case and accents.
For Larousse and Hanse, choose a book or keep both and expand a letter,
then a heading, then a numbered paragraph. The page viewer highlights the
selected line. **Impr.** shows the printed number and **PDF** the position
in the file. Larousse starts printed numbering three pages into the file.
Search also shows full-text matches under each book. Other PDFs use their
bookmarks or page groups. **Index** hides or restores
the tree. **Page entière** resets zoom. The text tab allows selection for cards.

The edition-specific index uses the page layout and OCR. Install the
top-level requirements and the Tesseract CLI with French data for Larousse.
OCR can misread headings and paragraph numbers. The local index is `data/difficultes.db`. Scans need French Tesseract data
in `data/tessdata/` or a system installation. To export searchable copies
with the Tesseract CLI, run

```sh
python src/export_books.py sources/Larousse*.pdf sources/Joseph*.pdf
```

The exporter keeps existing text, adds invisible French OCR to scanned
pages without text and writes copies under `exports/`. It checks that
the added text did not change the rendered scans. Check uncertain readings
against the page image.

## Collocations

Click either index heading to sort. The frequency is the word's mean
book and film frequency per million. Unknown values come last. Click
the frequency to browse the article, an underlined word to open the
dictionary or a page number to open the adjacent PDF viewer.

Each headword appears once in the Collocations index. If Le Robert has
several articles for a word, choose one from the menu beside the search
field. Frequencies display as whole numbers and sort at full precision.

## PDF zoom

In Grammaire, Difficultés and Collocations, turn the mouse wheel over
a page or pinch on a trackpad to zoom around the pointer. Two-finger
scrolling pans the enlarged page. If your desktop sends scroll events
instead of a pinch, hold Ctrl or Command while scrolling to zoom.
The + and − buttons remain available.

Drag the enlarged page with the left mouse button, or click it and use the
arrow keys. Click the index or a search field to return keyboard focus there.

## Optional grammar tools

Run `PYTHONPATH=src python -m grammar.server` for the local web browser at
`http://127.0.0.1:8765`. The desktop app runs independently.

Rebuilding requires the four original editions named in `src/grammar/common.py`
in `sources/`, plus Tesseract with French language data. On Linux, check that
the accented filenames match exactly. Back up existing generated files and
close readers before rebuilding. These commands replace generated databases
and PDFs. Skip them when using an existing reference collection.

```sh
source .venv/bin/activate
export PYTHONPATH=src
python -m grammar.ocr_book all
python -m grammar.build_book_db all
python -m grammar.build_pdf all
python -m grammar.build_unified_db
```

OCR records go to `data/grammar-work/ocr/`, book databases to `data/books/`,
searchable PDFs to `exports/` and the unified database to `data/grammar.db`.
