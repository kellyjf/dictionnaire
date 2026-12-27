# Dictionnaire project context

Last updated 2026-12-26. Read this first when resuming work. See [AGENTS.md](AGENTS.md)
for the standing instruction to update this file with every GitHub push.

## Purpose

A personal French learning desktop application for macOS and Ubuntu. The user
wanted a smaller alternative to FLDB, built around the structured response of
`src/lexeme.py`. The dictionary, grammar books, usage guides and collocations
support the same activity. A learner encounters an expression in context,
checks its meaning and construction, then makes a card about the part worth
remembering. For example, hiding *y* in *J’y pense* practices the complement
of *penser à*. Keep direct links between these tools.

## Current handoff · 2026-12-26

- **Missions Phase 8** · [Meeting console](docs/missions/console.md)
  starts from a published edition in Meeting and journal. Use
  Command/Ctrl+7 to reopen the selected run paused. The monotonic clock
  checkpoints every 15 seconds and on transitions. Notes commit separately.
  Explicit rewrites enter the queue. A separate window receives only the
  speaker's cleared prompts. No new migration. The local Mac demo in
  `exports/missions-phase-8-*` uses a disposable copy with simulated
  review decisions. The live library remains unmigrated.
- **Checks for Phases 6–8** · 376 offline tests and 69 Missions tests
  at 2× passed. Recovered step 6 paused at 15 seconds after a forced
  exit at 17 seconds, including the confirmed note. Native Mac checks
  at 800 × 560 covered both languages, keyboard use, single-display
  privacy and guided and independent responses. Tested second-screen
  privacy with simulated placement. Verify a physical extended display,
  Ubuntu, audio, assistive technology and the independent paper lesson.
  Review hosting and privacy before Phase 9. No service was deployed.

- **Missions Phase 7** · [Conversations](docs/missions/conversations.md)
  opens a private rehearsal in Missions with Command/Ctrl+6. Try the
  15.1 → 15.4 branch or negotiate a room at a full hotel. Changing
  earlier answers preserves the previous path. Keep partner outcomes,
  self-reports and help separate. Only explicit private saves write
  conversation text. All four Mac launchers in `exports/missions-phase-7-*`
  use the disposable Phase 6 database.

- **Missions Phase 6** · [Workshop](docs/missions/workshop.md) rehearses
  conditional forms without writing learner text or grades. Open the
  Phase 5 trial with `--missions-copy`, then Library → Missions → Workshop.
  The checker uses imported slot orders and restrictions. Only authored
  pairs can be converted, with preview, acceptance and undo. Unknown
  wording stays ungraded. The red X, editor and Hints menu now move with
  the affected block. Verified 24 reversible changes and bilingual mouse
  and keyboard trials at 800 × 560. The local Mac demo under
  `exports/missions-phase-6-*` uses a small disposable Atlas import
  with empty dictionary and study tables.

- **Workshop speech** · Check and Show completion work immediately with
  *à condition de*. Confirm the shared subject at acceptance. Record
  (Option/Alt+R) opens in-memory practice using Voyelles audio devices.
  Compare plays the take then the example. The optional macOS 26
  [dictation helper](docs/missions/workshop.md#optional-french-transcription-on-this-mac)
  was built in `.venv/bin`. Rebuild after recreating the environment.
  The installed French model matched 9 of 12 synthetic conditions but
  only 2 of 12 isolated verbs. It confused *ai* and *aie*. Verified
  transcript editing with synthetic input in both languages. Real
  microphone and speaker checks remain open.

- **Dictionary and Usage** · The dictionary shows teal synonyms and rust
  antonyms and offers [side-by-side PDF comparison](docs/reference.md#difficultés).
  In Usage, Compare with a rule opens the indexed column beside the grammar
  scan. The Rules view follows the source passage, including the side of a
  spread. Passages searches all four books. [Contents](docs/reference.md#browse-a-grammar-book)
  opens the outline or the printed contents in the same pane. Click the
  printed page number to jump. Only saving links needs a migrated copy.
  Checked bounds for 1,417 rules and 1,104 section destinations, including
  35 with page numbers only. Verified 612 original contents links in
  Petit bon usage and Précis. Skip inferred OCR links in the scans.
  [Control-click or right-click](docs/reference.md#grammaire) the PDF or
  margin for page commands in both grammar readers. The full browser
  previously lacked a menu. Command+G selects the PDF page field there
  and opens a printed-page jump in comparison where available.
  All 24 focused checks at 2× scale passed on macOS.
  Checked both languages on disposable copies and native Mac mouse
  events in an isolated window. No links saved or live changes.
  Ubuntu is unverified.

- **Missions Phases 1–5** · See [design](docs/missions/README.md),
  [import and recovery](docs/missions/import.md), [dictionary links](docs/missions/relationships.md)
  and [offline lesson](docs/missions/lesson.md). Use `--missions-copy` on a
  migrated consolidated trial, then Library → Missions. Startup never migrates.
  Scripts 0003–0004 add Explorer relationships, versioned drafts, frozen
  editions, meetings and private follow-up. The PDF builder reads frozen
  editions and separates roles. No real approvals, live migration or Denver run.
  Verified both languages offscreen on macOS down to
  800 × 560 and all 30 packet combinations. The 4,365 imported rows and 109
  legacy storage tables matched. Both originals stayed unchanged. See
  `exports/missions-phase-5-*` for sample proofs and verification. Atlas on
  the Mac lacks English labels for 62 pattern contexts. Check Ubuntu and run
  the independent paper lesson for Gate A.

- **Desktop layout** gives definitions more room. The dictionary moves
  section names into a menu in narrow windows and wraps long headwords
  above the pronunciation controls. Study, Settings, Questions and
  reference windows share controls in `src/desktop_style.py` and `src/icons/`.
  Restart the app after updating. No migration is needed. Reviewed French
  and English screens on macOS with temporary profiles and a read-only
  library. All 260 offline tests passed on the isolated layout changes.
  Check the layouts on Ubuntu, including the 800 × 560 window.

- **Dictionary examples** finished on the Mac. Of 173,716 rows, 172,818
  have text, 688 were declined and 210 remain pending. Confirmed cost was
  $4.867155 including the pilot. No retry started. See
  [dictionary mode](docs/reference.md#examples-for-dictionary-collocations).
  Before the December 26 sync, all completed Denver examples matched the Mac.
  Denver’s previous snapshot still had four unconfirmed batches.
- **USB backups** now collect local databases, PDF references, study media,
  preferences, grammar history and Voyelles performance. Use one ZIP or
  separate numbered database and supporting file ZIPs. See [recovery](docs/library.md#usb-backups).
  The Mac split trial verified three ZIPs in temporary storage. All 252
  offline tests passed, including simulated FAT32 and profile restore.
  Physical USB and Ubuntu restore still need verification.
- **Robert OCR is paused** at 145,957 rows. The latest local queue is
  `exports/robert-screen-20261224-102730.csv` with 4,480 flagged rows,
  including 2,090 suspected merges. Flags overlap. The last repair passed
  replay, SQLite quick check and foreign key checks. Its rollback snapshot is
  `data/before-robert-20261224-102730.db` and its changes are recorded in
  `exports/robert-merged-20261224-102730.json`. Preserve later work when
  recovering. Review the [scan procedure](docs/ocr.md) before resuming.
- **Luna examples** now overlap four requests by default with one shared
  budget and SQLite writer. After a truncated JSON response stopped Denver,
  the loader now leaves incomplete replies, invalid JSON and ambiguous IDs
  pending. It matches reordered answers by ID and stops scheduling requests
  after three consecutive invalid replies. All 255 offline tests passed on
  macOS. No live retries were made. Once other loaders stop, preview the 150 rows
  pending at last check with `python src/robert_examples.py --retry-pending
  --count 150 --verbose`. Rows must be older than three minutes. Retrying
  may incur another charge. Preserve both machines' rows when deploying
  with `src/sync_denver.py --skip-db`. Running jobs retain their original
  behavior until restarted. Preview current eligibility without spending
  using `.venv/bin/python src/robert_examples.py --verbose`. Get a fresh
  budget before starting a paid run.
  [Generation and recovery](docs/reference.md#missing-robert-examples)
  explains the separate table, interruption handling and source checks.
- **Visual editor** (2026-12-24) opens from Tools and dictionary hits.
  `visual_browser.py` previews `visual_pdf.py` layouts. `visual_book.py` adds
  ten labels and saves an SQLite overlay per category on first edit.
  Keep stable image/position IDs and the five local sheets in
  `exports/visuals/scenes/` for the 30 diagrams. Preserve custom images
  alongside them. See [editor controls](docs/reference.md#everyday-visual-guides).
  Standard and subcompact editions have 247 pages and 3,076 entries.
  Checked all 216 body entries appear once across 11 pages, corrected
  callouts, and grouped bike parts and text-only vocabulary. Verified 269
  tests, offscreen edits and A4 2/4-up readers and cut stacks.
  The December 24 release includes pale yellow vocabulary boxes. Both
  editions passed checks on 1,305 box positions and 7,917 links each.
  Sync the generated PDFs and five scene sheets with the source revision.
  Physical printing and Ubuntu desktop review remain untested.
- **Visual guides** share a bilingual reader, IPA and French and English
  indexes. The catalog has 3,066 entries across 25 topics, including 186
  cycling entries alongside 2,880 everyday entries. Keep the full PDF
  with the corresponding library. [Denver sync](docs/ubuntu.md#visual-reader-and-voyelles)
  includes visual guides, artwork, Voyelles manuals, the exercise pack and
  local voice and OCR models even with `--skip-db`. Keep practice profiles
  and preferences local. Back up both computers independently.
- **Nuances** now stages collections and an illustration while creating a
  group. Prefill proposes a chapter only when unassigned. Prompt language
  follows the interface. The booklet offers maximum compression at 432 px.
- **Voyelles calibration** now explains when to start and stop, distinguishes
  accepted takes from saved vowels and confirms each save. The learner
  confirmed the timing works. All 102 Voyelles tests passed, including a
  simulated retry and save. No profile migration or scoring change. Rebuild
  the PDF guides and ZIP before distributing the update.
- **Voyelles** has a standalone launcher, a two-word first lesson and
  searchable Help with three PDF guides. To run it from any directory,
  install once from the project root with
  `.venv/bin/python -m pip install -e ./src/voyelles`. Activate the environment
  and type `voyelles`. See [the trainer handoff](docs/VOYELLES_HANDOFF.md)
  for profile recovery and rebuilding the ZIP after a commit.
- **Verification** at `6cecd2e` passed all 248 offline tests on macOS and
  Denver, including 101 for Voyelles. The PDF checks cover contents and
  index links. Denver verified the SQLite snapshot and retained its previous
  library under `data/dictionnaire.db.before-sync-*`. Both machines reported
  the same Robert and visual catalog counts. The separately transferred
  full visual reader and pronunciation pack matched their Mac SHA-256
  checksums. Native audio and live batch
  generation remain unverified.
  See the [dated development log](docs/history-20261224.md) for earlier checks.

## Standing preferences and design decisions

Record new user preferences here as they come up. Revise the relevant
entry when a preference changes. Keep the current decision easy to find
and leave implementation history below. Update this handoff with each commit
and include it in every push.

Use a light, full-page original scene for both unified visual reader covers.
Keep chapter lists and sample plates off the cover. Link the whole cover to
the contents. Keep one bilingual divider per major category with topic links.
Group body vocabulary and examples around the diagrams. Repeat a visual
entry when it teaches extra vocabulary or a different context, as in the
shops section. Use compact lists for words without their own pictures.
In visual previews and PDFs, group each word, IPA, translation, example
and related vocabulary in a pale yellow box with a fine rounded border.

- Use PyQt5 on macOS and Ubuntu. Prefer one SQLite library and relative
  paths for large external media. Keep local settings, recent searches
  and credentials out of Git. Preserve the last dictionary word and nuance
  selection. Allow direct launches to a specific entry or window.
- Favor icon toolbars with tooltips, menus, visible keyboard shortcuts
  and a bottom status bar to reduce button clutter. Use Nuances as the
  reference for a resizable index beside a reading pane and Voyelles for
  grouping controls around the current task. Keep Voyelles recording
  controls in place while the user tries the current layout. Show timing
  in the calibration sidebar and the next action in the feedback bar.
  Offer all Voyelles PDF manuals through Help. Show the Git revision and timestamp
  with UTC offset in Help and Settings. Keep the one-word `voyelles` launcher.
- Offer French and English interfaces. French is the initial default.
  Keep study content, stored keys and user tags independent of translated
  labels. English checkboxes default on in English and off in French.
  Remember explicit overrides by language. Interface changes take effect
  on automatic restart after saving. See `src/interface_language.py` and the README.
- Use tables for comparisons and linked entries. Display IPA, valence,
  register and CECR where available. Use blue italics for English.
  Right-click speech targets one cell or just the selected text.
- Keep synonyms and antonyms together in distinct colors above the senses.
  Mark the active sense and keep the word order stable. Use direct PDF and
  rule comparison links in Usage. Keep OCR body text out of that section.
  Use grammar OCR for searching and show the original PDF at the marked
  passage in the comparison pane. Keep both books independently navigable.
  Share the space on the right between the book outline and the PDF so
  the Usage entry stays visible while browsing or leafing through a book.
  Support Mac Control-click and secondary click on both grammar PDFs.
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
- For Missions, keep blocked choices inspectable and distinguish grammar
  from communicative intent. Explain how to make a connector fit and let
  the learner try before revealing a conversion. Keep the controls on the
  moving blocks. Mark a confirmed error with a red X, make the phrase
  editable there and offer a hint or a completion on request.
  Let learners record the entire sentence and compare their voice with
  the example. Review any transcription before checking the wording.
- Let bilingual printouts toggle English independently of 1/2/4-up layout
  and cut-and-stack order.
- Keep booklet pages visually consistent with the browser. Offer a linked
  reader PDF and 2-up and 4-up cut-and-stack layouts. Filter by tags and
  illustration availability. Copy browser filters into PDF export. Default
  to thematic chapters, offer alphabetical order and index every member.
  Name included collections and use an illustration from them on the cover.
  Use one continuous TOC with indented full group listings. Keep the
  alphabetical word index dense and link every occurrence to its group.
  Show result counts and distinct groups in word mode. Offer to open the PDF or reveal it in Finder.
- For Robert repairs check center dots, italics and superscripts against
  the page. Preserve position markers and usage labels. Keep AI examples
  distinct from printed examples and hide them when the source changes.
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
| `src/voyelles/`, `src/vowel_lab.py` | The standalone trainer has its own local profile. The dictionary adapter uses the same practice screens with dictionary speech preferences. Keep saved calibration audio out of distributions. |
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
  it fits. The current view places the illustration below the table.

## Nuances handoff

The Mac library contains 502 Astra group explanations and 1,340 comparisons.
Preserve the group IDs and paid results. See [reference](docs/reference.md).

On 2026-12-23 the user requested a single portable file. Merged the study,
Nuances, Difficultés and grammar databases, etymologies and 15 viewer files
into the Mac dictionary. Denver remained unchanged. Its 25,266 lookups
were all present on the Mac. Verified a clean GUI restore, PDF rendering,
FTS, integrity, foreign keys and a private-data-free lexical export.
Avoid replacing the library with a loader snapshot.

## Historical notes · December 23

The Mac OCR repair split 1,219 merged rows and added 2,008 searchable
partners. Later passes superseded the initial queue.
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
- Language checks cover persistence, overrides, English checkboxes and
  preserving stored card types. See the README for startup destinations,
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
