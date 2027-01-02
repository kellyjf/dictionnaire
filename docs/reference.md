# Reference windows

Run `python src/gui.py`. Open a reference from **Bibliothèque** or its toolbar
icon. Hover over an icon for its name. Closing the dictionary also closes
its reference windows.

## Verb conjugations

Select a verb and choose **Mot → Conjuguer** or **Word → Conjugate**
(Command+J on macOS, Ctrl+J on Ubuntu). The table opens in a separate
window. Choose the sense first, including the *se* or *s’* tab where
available. For example, *appeler* gives *j’appelle* and *s’appeler*
gives *je m’appelle*. Open the command again to switch to another verb.

The **Indicatif** tab starts with the present and passé composé. Scroll
for the other tense pairs. **Tournures** compares the near future and
recent past. **Other forms** includes the infinitive, participles and
gerund. Click the speaker beside a form or select text and right-click
to listen, copy it or make a card. Escape closes the window.

For verbs such as *sortir*, use the auxiliary selector to compare
*je suis sorti* with *j’ai sorti*. Tables use masculine subjects and
plural *vous*. See the participles for other agreement forms. Agreement
in a sentence can depend on its objects. The tables give a representative
conjugation and may omit alternatives. Impersonal and defective verbs
can have fewer persons or tenses.

### Offline data and recovery

The [CC0 catalog from conjugaison.app](https://conjugaison.app/donnees)
provides the source forms. When you open an uncached table, the app
requests the infinitive over HTTPS, plus a model or auxiliary if needed.
It checks the spelling, including accents. Some missing or incomplete
tables use a conjugation pattern such as *parler*. **Modèle** / **Pattern**
identifies these. Pronominal forms can also be built from the base verb.
If a lookup fails, use **Retry** when connected.

The first successful load creates `conjugaisons` in the open library.
Full library backups include it. To preload a different installation,
run this from its checkout with the dictionary closed.

```sh
.venv/bin/python src/conjugations.py --db data/dictionnaire.db --source-dir sources/conjugaisons
```

The importer reuses downloaded letter files, adds the entire catalog
and reports coverage of the dictionary’s first 1,000 distinct verbs by
book and film frequency. Give it a new empty source directory to get
a fresh edition. Loading is transactional and preserves existing entries,
examples and study history. The source files are only needed to repeat
the import offline.

## Grammaire

The book browser and diagrammer ship in `src/grammar/`. The application
reads grammar from the [consolidated library](library.md). Split installations
use `data/grammar.db` or `sources/grammar.db`.
For each of `pbu.pdf`, `precis.pdf`, `etudiant.pdf` and `enseignant.pdf`,
it checks `exports/`, then `sources/`, then the original book filename.
Keep the PDF editions matched to the database.

Open a section and choose **PDF page** (**Page du PDF**). On a Mac,
hold **Control** and click the page or its gray margin to see the page
commands and shortcuts. A right-click works on both Mac and Ubuntu.

The page arrows move within the selected section. If a section fits on
one page, both arrows are gray. To browse beyond the section, choose
**Go to PDF page…** (Command+G on Mac, Ctrl+G on Ubuntu), enter a different
PDF page number and press Return. The arrows now move through the book.
Select a section in the outline to return to section navigation.

| Full grammar browser | Mac | Ubuntu |
| --- | --- | --- |
| Previous or next page | Option+Page Up or Page Down | Alt+Page Up or Page Down |
| Zoom in or out | Command+Plus or Minus | Ctrl+Plus or Minus |
| Fit width | Command+0 | Ctrl+0 |
| Fit page | Command+Shift+0 | Ctrl+Shift+0 |

Install the French model once in the dictionary environment after installing
the top-level requirements. The model is large and stays outside Git.

```sh
.venv/bin/python -m spacy download fr_core_news_lg
```

The **Diagrammeur** button opens the sentence tool independently of the book
window. **Analyser** or **⌘Return** (**Ctrl+Return** on Ubuntu) analyzes the
sentence locally. **Exemples** lists complete sentences to try. Use
**Toutes mes questions** for a searchable table of past answers.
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
Select a row to read the full answer alongside the list. Turn on
**Toutes les colonnes** to see the sentence, answer and model in the
sortable table with the full answer underneath.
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

Choose **Usage** or **Difficultés** in the detail tabs or the menu above
the detail pane. Matching headings preserve accents and ignore OCR spacing
differences. Each book lists links to its indexed PDF pages and numbered
sections. The Usage badge beside the word opens the source directly or
offers a choice of matches. The PDF viewer highlights the indexed line.

For example, look up *malgré*. Under Larousse, choose **Compare with a
rule** beside **§ 1 · PDF 89**. The left pane fits the marked column.
In **Rules**, enter **1253** to see the highlighted paragraph in *Grevisse
de l’enseignant* on printed page 308 (PDF 310). You can also start a
comparison from **Word** (Alt+R, Option+R on Mac) or from the bottom of
the Usage reader when an indexed heading or section is selected.

In the right pane, search by rule number or wording. For a broader search,
choose **Passages** and type a phrase such as *malgré que*. This searches the
indexed text of all four grammar books. Use ↑ and ↓ in the search box or
open the results menu to change the highlighted passage. OCR errors can affect
search results. The reading pane shows the original PDF.

Drag the divider to resize the panes. Use the arrows to turn pages, or enter
a PDF page number. In *Grevisse de l’étudiant*, the arrows visit each half
of a spread in reading order. Zoom with the wheel or pinch, drag to pan and
use **Fit width** to reset the grammar view. The curved arrow **Return to
match** restores the grammar passage. **Return to passage** restores the
Usage entry on the left. Control-click on a Mac or right-click the grammar
page on the right to see its commands and shortcuts. This also works over
a linked contents entry and leaves the current page in place.

### Browse a grammar book

In **Compare with a rule**, open the **Rules** menu and choose **Contents**
(**Sommaire**). The shortcut is Ctrl+T, or Command+T on Mac. The outline
uses the space on the right while the Usage entry remains visible. When a
search result is selected, its book and section are already selected in
the outline. You can also browse without a search match.

- Pick a book, expand the triangles or filter by title. Click a heading
  or press Enter to open the PDF. Most headings have an exact position.
  When the index supplies only a page, the reader starts at the top.
- **Printed contents** opens the book’s own contents pages. Use the arrows
  to leaf through them. In *Petit bon usage* click a linked title. In the
  *Précis* click a linked page number. The two scanned Grevisse books use
  the outline for navigation because OCR can misidentify printed links.
- Click the underlined **p.** number in the toolbar or press Ctrl+G
  (Command+G on Mac) to jump by printed page, including the correct half of
  a spread. *Petit bon usage* uses PDF numbers only.
- **← Contents** returns to the outline. Choose **Rules** or **Passages**
  to return to your search. Ctrl+T or Command+T opens the outline from a
  page and returns to your last search from the outline.

Comparison works in the regular dictionary. To approve or remove a link
use a [migrated Missions copy](missions/relationships.md). Approval requires
a uniquely identified Usage passage, a numbered rule and explicit review.
Changing the result, opening the outline or leaving either source page
clears confirmation. Full-text matches and book browsing are for reading only.

Use **Ajouter des PDF** or copy books to `sources/difficultes/` and click
the circular arrows (**Actualiser**). The app also detects filenames containing “difficultés”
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

In **Difficultés**, **Collocations** and the visual dictionary, the arrows
turn pages. Enter a PDF page number to jump directly to it. **Imprimé**
shows the page number printed in the book when available. The fit icon
between the minus and plus buttons restores the whole page.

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
**Ajouter la sélection**. The explanations expand as they wrap. Scroll the
list to read longer suggestions while the action buttons stay visible.
Existing rows are preserved. Prefilling the
comparison is a separate paid request.

In **Nouveau groupe…**, use **Collections…** next to the chapter selector
to check any number of existing collections. To create one, enter its name
and click **Ajouter** or press Return. Confirm with **OK**. The button shows
the number selected. Hover over it to see the names. Collections and
memberships are saved with the group. Cancelling the draft leaves the
library unchanged. Saving returns to the Nuances browser with the group
selected. Later, use its **Étiquettes** cell to change membership.

In **Nouveau groupe…**, paste a list such as *regarder, observer, jeter un
coup d’œil*. Separate terms with commas, semicolons or line breaks. Leave
the list empty to use the first column of the table instead. Click
**Préremplir avec OpenAI · payant** for one paid Astra request. Only the
terms are sent as user content. The first term names the group. Review
the distinctions, examples and both summaries before saving. The original
response is kept in `appels` alongside your saved comparison. Cancelling
discards the draft but cannot undo the API charge.

The same prefill request generates both French and English and suggests a
chapter. The editor applies it only if the chapter is still **À classer**.
You can change the selection before saving.

To illustrate a new group before saving, click **Illustrer avec OpenAI…**.
Nuances and flashcard image instructions follow the interface language.
In English, the Nuances prompt uses the English summary when available,
otherwise it labels the French summary and examples as source material.
French terms retain their original spelling and accents in the artwork.
If the table is empty, enter at least two distinct terms in the list first.
Choose a model, edit the prompt or add guidance, then explicitly start the
paid generation. **Utiliser cette image** adds a thumbnail to the draft and
copies the terms into an empty table. You can regenerate or remove the
image. Saving attaches the accepted image to the new group. Cancelling the
group discards the draft and does not refund a generation.

To add English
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
- **Groupe actuel** (**Current group**) prints the group open in the
  browser. It temporarily ignores the dialog filters and leaves the
  saved selection intact.

In the first two modes, narrow the selection by chapter, tag, CECR or **Avec illustration uniquement**.
For example, choose **Tous les résultats**, select your conversation tag
and check the illustration filter to print illustrated conversation groups.

For a handout, select **Current group**, leave **1 page per sheet** selected
and uncheck **Cover, contents and index** (**Couverture, sommaire et index**).
For any single group at 1-up the dialog now shows the handout page count.
The exporter tries a compact layout and a smaller illustration when needed.
Long groups can continue onto another page. Adjust the options below or
turn off the English translation to shorten the result. Handouts keep
group bookmarks and omit navigation to the removed pages.

Two independent options add French dictionary material after **À retenir**.
Both start unchecked and remember the last successful export.

- **Expressions** lists the expression, meaning and example. The words
  beneath each expression show which group members it belongs to. A
  shared entry prints once. Personal additions and corrections are
  included. The private source field stays in the dictionary.
- **Collocations** lists complete phrases separated by commas under each
  matching member. Word-level and sense-level phrases are combined and
  duplicates removed. Le Robert's separate construction fragments remain
  in the article browser.

The cover, contents and index are enabled each time the dialog opens.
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
is the initial default. Choose **Maximum compression · 432 px** for the
smallest file. It reduces picture detail while preserving text and links.
Subcompact (576 px) targets small attachments,
Compact (768 px) offers more detail, and High quality (1,550 px) suits
printing. These widths are upper bounds. Only the embedded copies are
resized. The full two-up reader with 502 illustrations measured 19.48 MB
in Subcompact. File size depends on the illustrations and page count.
The dialog reports the actual size and remembers the last successful preset.

Choose Letter or A4. **Inclure l’anglais** and **Afficher l’anglais** both
default to on for the English interface and off for French. Each remembers
its own override per interface language. A full booklet contains a cover,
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

### Examples for dictionary collocations

The dictionary's **Combinations** tab shows general and sense-specific
phrases first. Purple sentences marked GPT-6 Luna illustrate those phrases.
The loader supplies the French definition for each sense-specific phrase.
It leaves grammatical constructions and their original examples untouched.
Reopen the entry to see newly saved examples.

Preview with `.venv/bin/python src/robert_examples.py --dictionary --count 30 --verbose`.
To generate examples, add `--run` and an approved `--budget`. In dictionary mode
the dollar ceiling is **cumulative for this library**, including earlier runs
and outstanding reservations in `couts_collocations_luna`. Reuse the same
ceiling when resuming. The processing counts and rates refer to the current
invocation. Run only one loader. Completed and declined phrases are skipped.
For pending rows use the recovery instructions below with `--dictionary` added.

The `exemples_collocations_luna` table retains the source phrase, lemma,
category, gender and definition. A source change hides stale examples.
Omitting `--dictionary` selects the independent Robert workflow below.

### Missing Robert examples

Preview the next 30 eligible partners without writing or contacting OpenAI.

```sh
.venv/bin/python src/robert_examples.py --verbose
```

To generate up to 500 examples with a fresh USD 0.05 limit for this invocation, run

```sh
.venv/bin/python src/robert_examples.py --run --count 500 --budget 0.05 --verbose
```

The loader uses the Preferences key or OPENAI_API_KEY. It sends the lemma,
heading, construction, partner, page and row ID to gpt-6-luna in groups of
up to 30. Estimates extrapolate the original 30-row pilot. The budget
uses the project's Luna token rates and reserves headroom before each call.
Every invocation has its own budget. Run one loader at a time.
The loader overlaps up to four API requests by default. Use `--workers 1`
for sequential processing or reduce to `--workers 2` if rate limited.
All workers share the same budget. The main thread saves each returned
batch and reports rows per minute with `--verbose`. After a failed request
it stops scheduling work and saves successful responses already in flight.

The loader skips printed examples, remarks and likely OCR problems.
Screening is heuristic. Review the purple sentences in the collocation
browser, where the preview credits Luna. Reopen the article to refresh it.
In the dictionary's **Combinations** tab, matching Robert articles appear
below the dictionary combinations. Each article covers all senses of that
headword. Its heading opens the article in the collocation browser. The
purple count and text identify generated examples. Printed examples take
precedence.
Generated examples live in exemples_robert_luna in the dictionary database.
The original OCR stays intact. Source changes hide outdated sentences.

Rerun to continue. Completed batches persist. An empty sentence records a
declined pair. NULL means an interrupted or failed request whose billing
may be uncertain. Both are skipped on subsequent runs. Inspect pending rows
with `SELECT * FROM exemples_robert_luna WHERE exemple IS NULL`. The loader matches
answers by ID regardless of order. Missing, repeated or unexpected IDs
leave that batch pending, as do incomplete replies and invalid JSON.
The loader continues with subsequent batches. After three consecutive
invalid replies it stops scheduling new requests to limit wasted spending.
Pending rows are included in the processed count. Check the saved total
and the pending count separately.

Once other loaders have stopped, preview pending rows at least three
minutes old with `python src/robert_examples.py --retry-pending --verbose --count 60`.
Add `--run --budget 0.02` to pay for another attempt in groups of five.
The previous requests may already have been billed. No deletion is needed.

## Visual dictionaries and OCR review

Run `.venv/bin/python src/link_visual.py` to create linked copies of the three
Dictionnaire Visuel volumes in exports/. Click a contents row to jump to the
printed page and Sommaire in the footer to return. The page mapping is specific
to these editions. Keep the originals in sources/.

Run `.venv/bin/python src/cycling_reference.py` to rebuild the expanded bilingual cycling
guide. Also keep sheet 0009 described below. Keep the local illustrations in exports/cycling/ (bike.png and gear.png)
with your backups. They are outside Git.

Run `.venv/bin/python src/screen_robert.py` with the Robert PDF and cached OCR
available. The read-only scan writes exports/robert-screen.csv and a standalone
exports/robert-splits.html with source excerpts. Compare each proposed split
with its scan before correcting data. Passing the automated checks does not
guarantee that a phrase is suitable for example generation.

## Everyday visual guides

Open **Tools → Visual dictionary** or use **Visual** beside a dictionary entry.
The left checkboxes select whole topics for export. Click a topic name to
browse it, even when its box is clear. Use **None** then check one topic
for a short booklet. Search filters the current table. **Check**
and **Uncheck** change the matching rows. Export uses the checked
rows across all checked topics, including rows hidden by the search.

- Double-click French, English, IPA or example text to edit it. Use **+**
  to add a word. Clear **PDF** to omit a word from the pages and indexes.
- Clear **Image** to keep the text without its picture or callout. A diamond
  marks a scene label. The shared scene itself stays intact. Disable
  **Labeled scenes** to omit a topic’s diagrams. The image tool attaches
  a local picture in place of the original illustration or callout.
  The circular arrow restores the original. Checking a word with no artwork
  opens the file chooser.
- Select a row to preview its page. Use the arrows to browse, double-click
  to enlarge, or use the book icon to open the source PDF.
- **Cover, contents and index** starts checked. Clear it to export just
  the vocabulary pages. For a one-page handout, try six illustrated cards
  from one topic with **Labeled scenes** off and one page per sheet.
- Choose Letter or A4, pages per sheet and image quality. All sheets print
  in portrait. The preview shows one page. At 2-up, two wide pages stack
  vertically. At 4-up, four portrait pages form a grid. To print an older
  selection in portrait, export it again.
- For a consecutive reader leave **Cut and stack** clear. For cut-and-stack,
  print single-sided at actual size, cut on the marks and stack piles left
  to right, top row first, preserving sheet order. The export dialog reports
  file size.

With labeled scenes enabled, the body diagrams include related vocabulary
and examples beside each label. Select *aisselle* to see it beside *épaule*.
Shops have both a street view and individual cards with extra vocabulary.
Cycling parts share labeled bike diagrams. Words without pictures appear
in a compact glossary. Switching off a topic’s scenes restores its separate
picture cards and keeps selected words in the edition.

Changes save automatically to `editions_visuelles` in the dictionary.
The original catalog still supplies dictionary lookups. Custom art is copied
to `exports/visuals/custom/`. Keep that directory and `exports/visuals/scenes/`
with the other local artwork. Scene labels use the original keys and points
in `src/visual_scenes.txt`. Renaming a label preserves its position.
Added words can have their own pictures. Adding a new line to a shared
scene requires editing its coordinates in that file.

### Rebuilding the original catalog

Run `.venv/bin/python src/visual_guides.py` to rebuild the individual guides and
the combined *La vie quotidienne* reader. Edit the French labels, English
glosses and French usage examples in src/visuals.txt. Each standard topic has three, four, six, nine or twelve
illustrated pages. Each page contains six pictures with three terms per
picture. Topic headers give the sheet IDs in order, then the French and
English titles. Each vocabulary row gives the French label, English gloss,
French example, two more bilingual pairs and the main label’s IPA.
The combined reader and individual everyday guides include separate French
and English alphabetical indexes. Use the contents, sidebar or INDEX FR
and INDEX EN footer links. Each entry links to its illustrated page.
Repeated terms retain separate links for each occurrence.
Both combined editions use exports/visuals/la_vie_quotidienne.png as the
cover illustration. Click anywhere on the cover to open the contents. Each of the six
bilingual chapter dividers links to its topics and shows their page ranges.
The contents and sidebar link to both dividers and topics. Existing catalogs
from the previous reader use the plate bookmarks to follow the new pagination.
In src/visual_guides.py, CHAPTERS lists each guide by its first sheet ID.
The last chapter includes Le vélo as its fifth guide. After changing the order,
rebuild the readers and run `.venv/bin/python src/visual_catalog.py` so
dictionary links follow the new page order.

Back up exports/visuals/ alongside exports/cycling/. Sheets 0001–0008 and
0010–0057 supply the everyday guides. Gestures alternate between sheets
0017 and 0027. Sheet 0009 supplies the three additional bicycle types
in *Le vélo*. The combined readers reuse the ten illustrated cycling pages
and three glossary pages from src/cycling_reference.py and src/cycling_terms.txt.
The combined editions include IPA from src/cycling_ipa.txt and the bike type
labels in cycling_reference.py. Run the cycling script separately to rebuild
the standalone edition with its own contents and page numbers.

The hygiene guide uses sheet 0039 for the after-bath plate, including the terry bathrobe. Keep exports/cycling/winter.png with the other cycling artwork for the cold-weather clothing plate.

The combined reader includes *Au concert et au cinéma*, *Fêtes et traditions*,
*Les commerces et services*, *Hôtel et location de vacances* and
*La location de voiture*. The latter covers different bicycle carriers.
The two clothing guides each have 216 entries, including sportswear and travel clothing on sheets 0046 and 0047. The kitchen, food market, restaurant and holiday guides each have 162
indexed entries. The beach and cinema guides have 108 each.

*Maquillage et accessoires* has 12 plates with 72 pictures and 216 indexed entries. Sheets 0042–0045 cover makeup, brushes and tools, jewelry, hair accessories and bags.

The lodging guide also has 216 entries. Its last six plates (0048–0049) cover room furniture, bedding, air conditioning, heating, TV controls, power and appliances. Search *télécommande* to choose between the TV and AC remotes.

*En voyage* now includes 216 entries on 12 illustrated plates. Sheets
0050–0053 supplement sheet 0011 with airport procedures, transit, ferries,
packing, connectivity and sightseeing. Sheet 0053 supplies the last row
of the excursions plate.

The builder writes both *Visuel - La vie quotidienne.pdf* and
*Visuel - La vie quotidienne - Compact.pdf*. The latter recompresses the
embedded pictures at JPEG quality 82 without reducing their pixel dimensions.
The dictionary opens the full reader. The compact copy is suitable for sharing
or carrying on a phone and retains searchable text and navigation.

After rebuilding the PDFs, run `.venv/bin/python src/visual_catalog.py` to
refresh the generated categories, sheet and cell references, IPA, vocabulary
and reader page numbers in data/dictionnaire.db. This checks the printed
labels and IPA against the PDF before committing. Use the matching copy of
exports/Visuel - La vie quotidienne.pdf on every machine. The separate PNGs
are needed for rebuilding only. On Ubuntu the IPA font is DejaVu Sans.

Open **Visuel** (English **Visual**) beside the word to see the illustrated
page. Multiple matches offer a menu, e.g. *lunettes*. Use the Tools menu
to open the reader at the contents. The standalone cycling guide is separate.

## Prioritizing Robert corrections

Once screening finishes, run `.venv/bin/python src/robert_queue.py`.
Open exports/robert-priority.html for a read-only selection of likely center
dots. Each side must occur independently with at least three headwords in
the same grammatical pattern. This is a review aid. Check the printed heading,
position markers, neighboring examples and quotations before applying changes.
Use `.venv/bin/python src/robert_queue.py --broad` to include square
separators and dots lost in OCR in exports/robert-broad.html. For less frequent
pairs, run `.venv/bin/python src/robert_queue.py --rare`. The separate
exports/robert-rare.html uses the same scan criteria as the broad report
when the less common word has only one or two supporting headwords.
All three reports exclude previously repaired entries and their new rows.
Record exceptions in the local exports/robert-deferred.csv with columns
`id,lemma,expression,reason`. They stay in the full report.

Run `.venv/bin/python src/robert_sentences.py` for a read-only list of
possible examples in the expression field. Open exports/robert-sentences.csv
and compare each candidate with the printed page. The preceding row is
a clue only. Earlier repairs can separate a sentence from its partner,
and a long noun phrase may be a valid expression.
Use `--embedded` to write exports/robert-embedded.csv separately. It flags
expressions of six or more words containing a subject pronoun after the
first word. Use `--auxiliaries` for a separate report of long expressions
containing common forms of *être* or *avoir* in exports/robert-auxiliaries.csv.
Check the scan for an italic example, quotation, definition or usage note.
For example, *repentir actif* includes a parenthetical legal definition.

Run `.venv/bin/python src/robert_language.py` to list possible subheadings
and spelling errors in exports/robert-language.csv. This read-only check
includes rows with examples. It compares rare words against repeated forms
using common OCR confusions. Check each suggestion against the scan. A heading
such as *avec exactitude* may govern several verbs on the same page.

Run `.venv/bin/python src/robert_short_examples.py` to find single-word
examples that look like infinitives and occur as verb partners under at
least three other headwords. Review exports/robert-short-examples.html
against the printed separators, italics and surrounding constructions.
The CSV records support counts. This report makes no database changes.
The CSV column `related_ids` lists other rows in the same article and
construction that already contain the proposed verb or would introduce it
if split. Check those rows together before deciding whether to split.
When a preposition appears alone, `preceding_id` and `preceding_expression`
show the previous ID if it shares the page, article and construction. Check
the scan before joining anything, since earlier repairs can change row order.

Use `.venv/bin/python src/robert_short_examples.py --all-single` for
a broader audit of verb constructions. It includes hyphenated verbs,
parenthesized forms and sentence fragments regardless of word length or
frequency. Check exports/robert-single-tokens.html against the scans before
editing. A single token may be a sentence whose spaces disappeared.
