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

The browser remembers the selected group, **Tous les mots** mode and
the exact member row on this computer. Clearing the search keeps the
selected row. Reopening the window scrolls back to it. Dictionary and flashcard links open their specific group.

The footer below the index shows matching rows out of all rows in the current mode.
**Tous les mots** also shows how many distinct groups the matching words represent.

The Tags column fills the remaining width. Drag the other column boundaries to resize them. Their widths are saved on this computer.
Click **Autres mots** to sort alphabetically by the other group members.
Hover over the cell to see all members and their CECR levels. **Tous les mots**
adds a sortable **Mot** column with one row per term per group. For instance,
*arrêt* opens both *arrêté* and *jugement*. Each row omits its own word from **Autres mots**.
Word mode filters the **Mot** column. Group mode also searches explanations,
distinctions and example sentences.

The comparison table has one row per term in this group. A sentence can
distinguish meanings, register or typical usage even when another word is
grammatical. The illustration sits between the comparison table and
**À retenir**. The summary uses full-width French paragraphs followed by
the English translation in blue italics. Clear **Afficher l’anglais** in
Nuances for French alone. The browser and dictionary tab remember this
choice across sessions.
Both views emphasize the compared terms and distinguish
quoted examples from the surrounding explanation. This formatting leaves
the stored text unchanged. Both are searchable
in group mode and included on the answer side of new group cards.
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
English summaries in `explications_en` and API records in `appels`. These include the returned model,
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

To explore a group from one word or expression, enter it in **Nouveau
groupe…** and click **Suggérer des termes · payant**. Astra considers the
terms in the list and the table together. Review up to six suggestions
with short French explanations, check the ones you want and click
**Ajouter la sélection**. Existing rows are preserved. Prefilling the
comparison is a separate paid request.

In **Nouveau groupe…**, paste a list such as *regarder, observer, jeter un
coup d’œil*. Separate terms with commas, semicolons or line breaks. Leave
the list empty to use the first column of the table instead. Click
**Préremplir avec OpenAI · payant** for one paid Astra request. Only the
terms are sent as user content. The first term names the group. Review
the distinctions, examples and both summaries before saving. The original
response is kept in `appels` alongside your saved comparison. Cancelling
discards the draft but cannot undo the API charge.

The same prefill request generates both French and English. To add English
to an older group or refresh it after changing the French, open **Modifier…**
and choose **Traduire en anglais · payant**. This sends just the French
summary to Luna. Review the translation and click **Enregistrer**. You can
also type the translation manually. Opening a group costs nothing.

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

## Nuance tags

Click a cell in **Étiquettes** to open the tag picker for that group.
Click anywhere on a tag row to toggle it, or press Space on the focused row. Type a name and press Return to create
and assign a tag or apply an existing one. Changes save immediately.
Uncheck a tag to remove it from this group. **Renommer…** and
**Supprimer…** affect the tag across all groups.

Choose **Sans étiquette** in the tag dropdown to see groups with no saved
tags. Applying the first tag removes the group from this view. The Livret
checkmark and estimated CECR levels do not count as tags. The same filter
is available in PDF export and as a scope for bulk CECR tagging. All words in a group
share its tags. Existing collections appear as tags automatically. The old
star ratings remain in the database but are no longer used.

### CECR levels and bulk tagging

The sortable **CECR** column shows the title’s levels or, in **Tous les mots**
mode, the levels for each word. The comparison table and printed booklet
also show the dictionary’s estimated levels below each word. Hover over the index title for the full list. All recorded senses
of matching lemmas contribute. A recorded inflection with one matching
lemma can supply a missing level. **≈** marks a provisional learner estimate
for an otherwise unclassified source term. It participates in filtering and bulk
tagging like a recorded level. A dictionary level automatically takes precedence
on refresh. Existing saved tags stay unchanged. A dash means no level was found.
These estimates do not classify the specific example sentence.

Combine the tag dropdown with **Tous niveaux** to filter the index.
In group mode, a level matches any member. **Tous les mots** narrows the
list to the individual matching words.

- **Niveaux variables** finds a word with multiple recorded sense levels.
- **Profils différents** finds groups where at least two words have
  different sets of known levels. This filter keeps the group together.
- **Sans niveau** finds groups without any known levels, or individual
  unclassified words in **Tous les mots** mode.

Use **CECR…** to tag displayed groups, all groups, the Livret selection
or an existing collection. Each group is counted once. Include every
member or clear the checkbox to use only the group title. Choose the
levels or special tags to add. The preview shows new associations per tag.
To collect matches for any selected criterion under one name, check
**Regrouper les correspondances** and choose or type a destination tag.
Only **Ajouter les étiquettes** saves changes. Existing tags remain intact.
The saved tags are a snapshot. Live filters use the dictionary on refresh.
No paid requests are made.

### Chapters

Each group has one primary chapter, independent of its tags. Use **Modifier…**
to change it. New groups start in **À classer**. The chapter filter above the
index combines with tags, CECR levels and search. Editing only the chapter
keeps the original explanation, examples, translations and source attribution.

The reviewed assignments live in `chapitres_nuances` in the library. Opening
an older library without this table shows unclassified groups. Sync the library
to transfer assignments. No API access is required for browsing or editing.
The initial paid batch used `src/classify_nuances.py propose` and retained
receipts under `exports/chapters/`. Further paid runs require a new budget.
Inspect `proposals.json` and save reviewed entries to `reviewed.json` before
running `python src/classify_nuances.py apply`. Import rejects changed terms
and existing assignments and rolls back the entire import on conflict.

## Nuances booklets

Check **Livret** for a quick selection that persists across restarts.
**Exporter en PDF…** copies search, word mode, tag, chapter and CECR filters.
Active filters start in **Tous les résultats**. Each matching group prints
once, with all members. With no filters, a saved selection takes precedence.
Adjust the copied filters without changing the browser.

- **Sélection Livret** prints checked groups. Search by any member to
  find groups without narrowing the PDF. **Cocher les résultats** and
  **Décocher les résultats** change only visible matches. Save the
  selection separately or export to save it automatically.
- **Tous les résultats** prints all visible matches, including the text
  search, without changing the saved Livret selection.

In either mode, narrow the selection by chapter, tag, CECR or **Avec illustration uniquement**.
For example, choose **Tous les résultats**, select your conversation tag
and check the illustration filter to print illustrated conversation groups.

The cover names the selected collection. With no tag filter it lists each
collection represented in the final selection once. An entirely untagged
selection reads **Sans étiquette**. The cover uses the first illustrated
member of the listed collections in alphabetical order, restricted to the
groups in the PDF. If none has artwork, the cover uses a geometric motif.

**Par chapitre** is the default. A single continuous table of contents
indents groups under chapter headings. Each chapter has a pale background
color shared by its contents heading and page headers, including continuation
pages. The colors stay consistent across filtered exports. Each row shows the group title in
bold followed by every other member. Click a row to open the group or
use **Dans le sommaire** to return to its listing. In the reader PDF, click
the chapter heading at the top of a group page to return directly to the
contents page listing that group, even when a chapter spans several pages. **Ordre alphabétique**
lists all groups alphabetically with the same full member lists.
Both formats end with a compact multicolumn index. Each word links to its
group, with separate page numbers and links for repeated words.

Choose **Image quality** independently of page layout. Standard (1,024 px)
is the initial default. Subcompact (576 px) targets small attachments,
Compact (768 px) offers more detail, and High quality (1,550 px) suits
printing. These widths are upper bounds. Only the embedded copies are
resized. The full two-up reader with 502 illustrations measured 19.48 MB
in Subcompact. File size depends on the illustrations and page count.
The dialog reports the actual size and remembers the last successful preset.

Choose Letter or A4. **Inclure l’anglais** and **Afficher l’anglais** both
default to on for the English interface and off for French. Each remembers
its own override per interface language. Each PDF contains a cover,
a clickable **Sommaire**, bookmarks and return links. Each group starts
with the browser’s **Mot**, **Nuance** and **Exemple en contexte** table,
followed by its illustration
when available, then the French summary and optional English translation.
In **À retenir**, member explanations are bulleted and examples in quotes
or following a colon are italicized. After export, choose **Ouvrir le PDF**
or **Afficher dans le Finder** on macOS. On Ubuntu, **Ouvrir le dossier**
opens the containing folder. The browser and PDF size the word column for the longest
label in each group. A long label can use slightly smaller type while
the definition and example retain their normal size. Long
tables repeat the column headings on continuation pages. Export is offline. The default folder is `exports/`.

Choose **1, 2 or 4 pages per sheet** independently of **Cut and stack**
(**Couper et empiler**). Leave it unchecked for a reader. Pages read left
to right, then top to bottom, without cut marks. The cover fills the first sheet.
The contents, each chapter and the word index start on fresh sheets.
Unused space at section breaks does not affect logical page numbers. Links and bookmarks
target the correct position on each sheet.

For cut-and-stack printing, check the box after selecting two or four pages.

- **2 pages** uses a landscape sheet. Cut vertically
  and place the left pile on top of the right pile.
- **4 pages** uses a portrait sheet. Cut along both
  guides. Stack the piles from top to bottom in this order — upper left,
  upper right, lower left, lower right.

For either cut layout, print single-sided at actual size with one PDF
page per sheet. Turn off printer booklet and multiple-page settings.
Arrange sheets face up with sheet 1 on top before cutting. Keep each pile
in order and remove any blank leaves at the end. Different layouts may
wrap longer groups onto different numbers of pages.

## Translating missing summaries

`python src/translate_nuances.py --budget 0` reports the number of French
summaries awaiting English and creates the English table if necessary.
For a paid run with an approved budget, pass a cumulative dollar limit
with `--budget`. The ledger includes prior bulk translations and pending
reservations. Use `--count` for a trial. Luna translates summaries in batches,
preserving French terms and example sentences. Completed translations
are saved in `explications_en` with response records in `appels`.
Run one translator at a time. Existing English and changed French source
texts are protected. Click **Actualiser** in Nuances after a run.

### Generating missing Nuances illustrations on macOS or Linux

Run `.venv/bin/python src/illustrate_nuances.py --budget 20 --quality high`
from the project root. This makes paid OpenAI requests. Existing group PNGs
are skipped. Add `--count 1` for a single image. The default quality is medium.

Add `--checked-first` to generate missing **Livret** pictures first. The
queue reads saved checkmarks before each request, then continues with
unchecked groups. Previously blocked requests are skipped on restart.

For a targeted retry, supply `--retry-prompts exports/scenes.json` with
a UTF-8 JSON object mapping group IDs to new teaching scenes, for example
`{"123": "Illustrer les deux termes par deux gestes du quotidien."}`.
Only listed groups with an earlier blocked request and no picture are
eligible. The generator uses the new scenes and the original word labels.
The ordinary queue is excluded. This is a paid operation.

The dollar budget includes previous runs recorded in
`exports/nuance-images.jsonl`. Keep this file when resuming. The script
reserves $0.50 before each request, then replaces the reservation with the
estimated cost from reported tokens at $5 per million input and $30 per
million output tokens. Interrupted requests keep their reservation.
Check Flare pricing before a new campaign. The budget is enforced locally.

### Robert example pilot

Open `exports/robert_luna.html` to compare the 30 generated sentences with
the source constructions. Four editorial notes appear below the original
sentences. The OCR and library remain unchanged. Run
`python src/trial_robert.py` to rebuild the report from its local JSON
receipt. Keep that receipt to prevent repeat spending. Only use `--run`
with fresh approval if the receipt is missing. The fixed pilot is limited
to one request and a $0.05 ceiling.
