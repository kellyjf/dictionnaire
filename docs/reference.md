# Reference windows

Run `python src/gui.py`. Closing the dictionary also closes its reference windows.

## Grammaire

The book browser and diagrammer ship in `src/grammar/`. The application
reads grammar from the [consolidated library](library.md). Split installations
use `data/grammar.db` or `sources/grammar.db`.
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
the key saved in **Paramètres** (fallback `OPENAI_API_KEY`) and `OPENAI_MODEL` (default `gpt-6-luna`). An analysis
alone never sends a question.

**Questions** searches saved questions and answers in the personal database.
The app also imports the previous grammar browser's saved answers from
`~/.config/grammaire/history.json` if present. Creating a card copies the
question and answer into the editor. Highlight a passage first to make a
fill-in-the-blank card. Saved cards link back to the exchange.

## Nuances

The browser reopens the last selected group on this computer, even after
a restart. Dictionary and flashcard links open their specific group.

Click **Nuance** or **Nombre** to sort by heading or group size. **Tous les mots**
adds a sortable **Mot** column with one row per term per group. For instance,
*arrêt* opens both *arrêté* and *jugement*. The size includes the heading once.
Word mode filters the **Mot** column. Group mode also searches explanations,
distinctions and example sentences.

The comparison table has one row per term in this group. A sentence can
distinguish meanings, register or typical usage even when another word is
grammatical. The original explanation appears below under **À retenir**.
Use **Image…** to attach an existing picture. The app saves a local PNG in
`exports/nuances/<group id>.png` and displays it above the table. Pictures
are optional and travel with the full private transfer.

The five scans in `sources/Nuances.pdf` index words under named entries.
They do not contain the full comparison boxes. The verified transcription
in `exports/nuances.tsv` has three tab-separated fields per row in reading
order (PDF page, word, group). A word can occur under several headings.
Parenthetical forms keep their original wording. Browser searches ignore
accents, while dictionary matches preserve them.

The library (formerly `data/nuances.db`) contains `groupes`, membership
and PDF positions in `mots`, one current French explanation per group in
`explications`, per-term distinctions and examples in `contrastes`,
and API records in `appels`. These include the returned model,
input groups, raw response, token usage and cost estimate. The dictionary
opens the database read-only. Use a full private transfer to move the library. Git excludes the scans, index and database.

Use **Créer une carte** for a whole comparison or select text and right-click
for a cloze card. The source link on the card opens the group again.

For a fresh local database, `python src/nuances.py --index exports/nuances.tsv`
imports the index offline. Importing adds missing associations. An added
member marks its group for regeneration. Preserve the database to retain
stable card links and previously paid results.

Only with a newly authorized budget, run `python src/nuances.py --budget USD`
with a numeric total. This requests missing explanations from
`gpt-6.3-astra` with storage disabled on the API. Use just one writer.
The cumulative ceiling includes prior calls and outstanding reservations.
Costs use the FLDB estimates of $8 and $40 per million input and output
tokens. Check rates before running again. Use `--count` to limit the number
of groups. Add `--contrasts` to generate missing comparison rows instead
of the group summaries. Both tasks share the same cumulative cost ledger.
Responses are committed by batch. **Actualiser** refreshes the view.

## Difficultés

The dictionary shows a **Difficultés** tab for matching indexed headings.
It matches the lemma, preserves accents and ignores OCR spacing differences.
Use the book links at the top to jump between matches, then **Ouvrir dans
Difficultés** to see the source page. The tab uses the existing index and
reads the PDF text layer in column order. When searchable PDFs are missing,
the indexed page text can include adjacent entries. Verify OCR against the scan.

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
OCR can misread headings and paragraph numbers. The library includes the index formerly stored in `data/difficultes.db`. Scans need French Tesseract data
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

## Creating and editing Nuances groups

Use **Nouveau groupe…** to start a comparison or **Modifier…** to edit any
group. Double-click a cell to edit the term, distinction or example.
Add at least two distinct terms for a new group. The first term is the
unique group title. Use **Monter** or **Descendre** to reorder the terms.
**À retenir** holds the optional summary. **Enregistrer** saves locally
without contacting OpenAI. **Annuler** discards the draft.

Personal edits are protected from index reimports and automatic Astra
updates. The original PDF links remain available on edited source groups.
Existing illustrations and linked flashcards keep the same group ID.
Their contents remain unchanged, so review them after changing terms.

## Illustrating a Nuances group

Choose **Image… → Illustrer avec OpenAI…** or **Régénérer avec OpenAI…**.
The editable prompt includes the terms, distinctions and examples. Pick or
type a model for this request and optionally add scene or style guidance.
Each generation is a paid API request. Check the preview, especially the
French captions, then choose **Utiliser cette image** and confirm any
replacement. **Image… → Fichier…** still accepts local pictures.

The ten pilot groups include *absorber*, *accompagner*, *affairé*,
*allonger*, *alluvions*, *angoisse*, *anonymat*, *appétit*, *arôme*
and *ascension*. Use **Tous les mots** to find a group by either term.

Choose **Format** and **Qualité** to specify the output. For a two-term
comparison, try `1536x768` and `high` with `gpt-image-2.5-flare`.
The default `auto` leaves the choice to the model. Price varies with the
model, settings and prompt. The dialog also offers these controls for cards.
