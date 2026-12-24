# Dictionnaire project context

Last updated 2026-12-24. Read this first when resuming work. See [AGENTS.md](AGENTS.md)
for the standing instruction to update this file with every GitHub push.

## Purpose

A personal French learning desktop application for macOS and Ubuntu. The user
wanted a smaller alternative to FLDB, built around the structured response of
`src/lexeme.py`. The dictionary, grammar books, usage guides and collocations
support the same activity. A learner encounters an expression in context,
checks its meaning and construction, then makes a card about the part worth
remembering. For example, hiding *y* in *J’y pense* practices the complement
of *penser à*. Keep direct links between these tools.

## Standing preferences and design decisions

Record new user preferences here as they come up. Revise the relevant
entry when a preference changes. Keep the current decision easy to find
and leave implementation history below. Update this handoff with each commit
and include it in every push.

- Use PyQt5 on macOS and Ubuntu. Prefer one SQLite library and relative
  paths for large external media. Keep local settings, recent searches
  and credentials out of Git. Preserve the last dictionary word and nuance
  selection. Allow direct launches to a specific entry or window.
- Offer French and English interfaces. French is the initial default.
  Keep study content, stored keys and user tags independent of translated
  labels. English checkboxes default on in English and off in French.
  Remember explicit overrides by language. Interface changes take effect
  on automatic restart after saving. See `src/interface_language.py` and the README.
- Use tables for comparisons and linked entries. Display IPA, valence,
  register and CECR where available. Use blue italics for English.
  Right-click speech targets one cell or just the selected text.
- Keep Nuances ordered as definitions and examples, illustration, then
  **À retenir**. Bullet member explanations, italicize examples and put
  English last. Show each word’s recorded CECR levels across senses,
  including variation. Keep unknown levels distinct from untagged groups.
- Keep the Nuances index resizable and remember local column widths.
  Let the tag column fill the remaining width.
  Show the other group members in place of the count. Use smaller type
  for member lists and CECR levels, with full details available on hover.
- Prefer editable tags over priority stars. Support multiple tags per group,
  an untagged filter, bulk CECR tagging with a preview, and separate Livret
  checkmarks for quick selection. Let the image queue prioritize checkmarks.
- Keep booklet pages visually consistent with the browser. Offer a linked
  reader PDF and 2-up and 4-up cut-and-stack layouts. Filter by tags and
  illustration availability. Copy browser filters into PDF export. Default
  to thematic chapters, offer alphabetical order and index every member.
  Name included collections and use an illustration from them on the cover.
  Use one continuous TOC with indented full group listings. Keep the
  alphabetical word index dense and link every occurrence to its group.
  Show result counts and distinct groups in word mode. Offer to open the PDF or reveal it in Finder.
- For new filename sequences use four digits. Keep existing image IDs and
  filenames stable. Sync changed media independently of database updates.


## Operating constraints

- The loader finished and the user authorized Mac database writes on
  2026-12-23. The Mac now uses a single private library. See
  [migration and recovery](docs/library.md). Keep tests isolated.

- Mac and Ubuntu host `denver` use `~/src/dictionnaire` and independent
  Python environments. Denver is preferred for long loads under tmux.
  Check which machine has the current data before transferring anything.
  Git synchronizes code only. Never copy a running SQLite database with scp
  or replace a checkout wholesale. Use [SQLite snapshots](docs/ubuntu.md).
  A dictionary-only transfer leaves study history on its original machine.
- Paid calls require explicit authorization and a current budget. Previous
  campaign approvals were one-time. Keep keys, books, generated data,
  model files, recordings and personal questions out of Git.
- Use OpenAI for dictionary generation and grammar questions. The default is
  `gpt-6-luna` with `OPENAI_MODEL` override. Local parsing needs no API key.

## Architecture and decisions

| Location | Role |
| --- | --- |
| `src/load.py`, `src/lexeme.py`, `data/dictionnaire.db` | FLDB provides book and film frequency seeds. Automatic runs favor missing nouns, verbs, adjectives and adverbs, reward collocations and avoid conjugated verb readings. Explicit words retain all readings. A coordinator writes structured results and commits each successful lookup. See [loader](docs/loader.md). |
| `src/gui.py`, `src/sense_view.py` | PyQt5 dictionary with linked senses, examples, IPA, pronunciation and optional loading of missing words. Reference windows share the dictionary’s lifetime. |
| `src/grammar/` | Four-book browser, concept hierarchies, full-text search, French spaCy mappings, OCR, book outlines, SQL schemas, builders and optional local web UI. The reader prefers the consolidated library, then `data/grammar.db` and `sources/grammar.db`. PDF lookup prefers `exports/` then `sources/`. |
| `src/grammar_bridge.py`, `src/parse_sentence.py`, `src/questions.py` | The independent diagrammer runs the parser in a subprocess with the current interpreter. Only an explicit question invokes OpenAI. Question history supports follow-ups, grammar links and flashcards. |
| `src/reference.py`, `src/pdf_zoom.py` | Larousse and Hanse difficulties, Le Robert and shared PDF navigation. Keep printed page numbers distinct from PDF positions. |
| `src/study.py`, `src/cards.py` | Cards, reviews, questions, media and settings share the library. Cards can target dialogues, cloze passages, examples and constructions. Default batches of ten require four consecutive successes. Reviews start at 20 hours and change by 25% within 20–2000 hours. All are configurable. See [study](docs/study.md). |

Keep source and tests under `src/`, documentation in `docs/`, databases in
`data/`, private inputs in `sources/` and output in `exports/`. Keep
`README.md`, `requirements.txt` and this handoff at the root.

## History

- `62564dc` established the SQLite dictionary, loader and browser.
- `019f8bf` and `a6baf12` added content-word ranking, Le Robert OCR,
  concurrent enrichment, grammar browsing and contextual review.
- `72ba7c1` and `496b182` added IPA, sortable collocations, independent
  reference windows, searchable difficulties, saved questions and card media.
- `e9e1e21` introduced wheel and pinch zoom. `df839b2` added a
  [read-only OCR review](docs/ocr.md). A colon inside an example may mark
  a missed collocation. Check italics in the scan before applying any split.
- 2026-12-23 — Integrated the grammar project from `grammaire` revision
  `9620636`. The previous runtime import from a sibling checkout silently
  fell back to a simpler view on Denver. One checkout now owns both windows
  and the rebuild tools. The old Claude API workflow is retired. Added
  left-drag and focused arrow-key panning to all desktop PDF panes.

- 2026-12-23 — Reorganized sense details around relations, with English
  under the gloss, CECR beside register and ten recent searches. Added
  Difficultés links, verb valence, word families and IPA comparisons
  with spaced A/B playback and listening cards to practice confusable words.
  Added a sortable Nuances browser and dictionary tab. The comparison
  table pairs each term with its distinction and a sentence showing why
  it fits. Optional local pictures appear above the table.

## Nuances handoff

The Mac library contains 502 Astra group explanations and 1,340 comparisons.
Preserve the group IDs and paid results. See [reference](docs/reference.md).

On 2026-12-23 the user requested a single portable file. Merged the study,
Nuances, Difficultés and grammar databases, etymologies and 15 viewer files
into the Mac dictionary. Denver remained unchanged. Its 25,266 lookups
were all present on the Mac. Verified a clean GUI restore, PDF rendering,
FTS, integrity, foreign keys and a private-data-free lexical export.
Avoid replacing the library with a loader snapshot.

## December 23 follow-up

The Mac OCR repair split 1,219 merged rows and added 2,008 searchable
partners. Review the remaining 731 cases in `exports/robert-review.html`.
See [OCR notes](docs/ocr.md) for the audit and backup procedure.

Ten Nuances illustrations were generated with the built-in image tool,
then embedded in the Mac library. No project API cost was measured.
Nuances and flashcards now share model selection, guidance and preview
for paid image requests. Offline tests mock the API. Restart the app to
pick up the new controls.

Nuances now supports local group creation and editing. The first term
names the group. The editor preserves group IDs and original PDF links.
The index importer and Astra loader skip personal edits. The shared image
dialog offers explicit size and quality.

On 2026-12-23 the user chose to test individual illustrations before
considering a bulk run. No batch is scheduled or authorized. If requested
later, offer a choice to skip existing images or overwrite them. Default
to skipping so manually chosen pictures survive. Confirm a new budget
before starting a paid run.

## December 23 sync and preferences

The Mac is authoritative for the next Denver sync. The read-only check
found a different, older Denver library. No live replacement was performed.
Use [Ubuntu instructions](docs/ubuntu.md) for `src/sync_denver.py`.
Matching libraries skip SCP while still pulling main. A newer target
requires explicit `--force`. Run `--check` first. After sync, install
updated requirements in Denver’s virtual environment and restart the GUI.

The toolbar and `src/backup.py` offer verified single-file USB backups
after consolidation. The last successful destination and last Nuances
group are local preferences. The masked OpenAI setting uses the system
keyring with an environment fallback. Secrets stay out of library copies.
A temporary macOS Keychain entry was tested and removed. Denver drive
detection was checked without writing to USB. See [backup](docs/library.md).

## December 24 follow-up

- French and English UI labels are in `src/interface_language.py`. The
  interface setting lives in local QSettings. Use `--language en` or
  `--language fr` to test without changing it. Existing shared English
  display settings have been superseded by per-language defaults and
  overrides for Nuances, the booklet and grammar names.
- All 502 groups now have verified PNGs. Five initially blocked groups
  succeeded using explicit teaching scenes with `--retry-prompts`. Use
  concrete examples or figurative meanings for sensitive vocabulary.
  The local ledger retains the earlier reservations. The campaign ended
  within budget. No automatic retries or new budget are implied.
- The Mac offline suite passed 107 tests, including language persistence,
  overrides, English checkboxes and preserving stored card types. Verify
  on Ubuntu after deployment. See the README for startup destinations,
  docs/reference.md for tags and booklets, and docs/ubuntu.md for the
  incremental sync and `--skip-db` mode.

## Restart and verification

Use [README](README.md) and [reference setup](docs/reference.md). Install
requirements in a machine-local virtual environment, then run
`.venv/bin/python -m spacy download fr_core_news_lg` once per environment.
The four viewer files are `pbu.pdf`, `precis.pdf`, `enseignant.pdf` and
`etudiant.pdf`. The original editions for rebuilding are private Mac inputs.
A private transfer archive includes viewer copies. It omits the model and
original grammar scans. Never rebuild merely to fix an old interface.

```sh
git status -sb
QT_QPA_PLATFORM=offscreen GRAMMAIRE_CONFIG_DIR=$(mktemp -d) PYTHONPATH=src \
  .venv/bin/python -m unittest discover -s src/tests
```

On 2026-12-24 all 107 offline tests passed locally. This release adds
bilingual study tools, a resizable Nuances index with related words and CECR
levels, tags for selecting groups, and reader and cut-and-stack booklets.
All 502 illustrations are external to Git. Use src/sync_denver.py to
transfer them with the library. Denver received all 502 images and passed 107 tests at 186937e.
ReportLab 4.5.1 is installed in Denver's venv.

2026-12-24 follow-up. Linux defaults to Wayland on Wayland sessions.
Saving an interface language change requests a restart. Tags fill spare
index width, collection rows toggle across their full width, and A/B waits
0.5 seconds. Provisional ≈ levels cover 51 Nuances gaps across 50 terms
and yield to recorded dictionary levels. All 109 offline tests passed.
Review the 30-example Luna pilot in exports/robert_luna.html before
considering expansion. Estimated $0.001303. No OCR changes or further
spending authorized. The pilot HTML and JSON receipt are outside the usual
media sync. Copy both separately to review offline without another call.
No schema migration is required. Restart the GUI after updating.
Native Wayland launch still needs desktop testing.

2026-12-24 chapter update. Reviewed 502 Luna proposals ($0.008380
estimated), adjusted 34 and saved all 502 in chapitres_nuances locally.
The library carries the assignments. On an older checkout without this
table, groups appear unclassified until the updated database is synced.
No further API calls needed. Settings now identifies the Git commit and timestamp at launch.
114 offline tests passed, including cover selection in all three layouts.
Verified 503 reader header links back to the exact group listings across
14 contents pages. Four live filter combinations matched export
IDs. The illustrated reader now uses a continuous TOC and seven pages of
word links for 1,340 entries. Chapter and group bookmarks have independent
destinations even when they open the same page. The reader and receipts
stay in exports. Review personal and project AGENTS.md during precommit
documentation updates.

2026-12-24. Page count per sheet and cut-and-stack ordering are independent.
The GUI defaults to consecutive reader order at all three sizes. For existing
Python callers, pass cut_stack=False for multi-page readers. Verified all
644 logical pages of the two-up reader across 326 sheets, without cut marks.
Reader covers fill the first sheet. Contents, chapters and the index begin
on fresh sheets. Cut-and-stack ordering is unchanged.
Chapter headers and TOC headings use matching faint tints keyed by chapter
ID. Checked all 12 colors in the two-up reader. 116 offline tests passed.


2026-12-24 release check. Local suite passed 116 tests. Denver preflight
found a clean checkout and a changed library. After sync, verify the 502
assignments across 12 chapters and restart the GUI to see the new revision.
Generated reader PDFs stay local. Recreate them offline from the Nuances
export dialog. No dependency changes.

2026-12-24. PDF export offers four local image presets, initially Standard.
The 576 px Subcompact two-up reader measured 19.48 MB with all 502 images
and the same 3,747 link destinations. Source PNGs stay unchanged. All 117
offline tests passed. File sizes vary with content.

2026-12-24. Nuances browser and PDF word columns adapt to each group.
All 1,340 labels fit on single lines in the 450 and 560 pixel offscreen
browser checks and in the two-up Subcompact reader. 119 tests passed.

2026-12-24 release check. Shifted about 50 pixels from the Nuances index
to the definitions pane to give examples more room. Both index modes fit
without horizontal scrolling in the default offscreen window. All 119
local tests passed. No database or dependency changes in this release.
Restart the GUI to load the new export controls and default split.
