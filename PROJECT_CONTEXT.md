# Dictionnaire project context

Last updated 2026-12-23. Read this first when resuming work. See [AGENTS.md](AGENTS.md)
for the standing instruction to update this file with every GitHub push.

## Purpose

A personal French learning desktop application for macOS and Ubuntu. The user
wanted a smaller alternative to FLDB, built around the structured response of
`src/lexeme.py`. The dictionary, grammar books, usage guides and collocations
support the same activity. A learner encounters an expression in context,
checks its meaning and construction, then makes a card about the part worth
remembering. For example, hiding *y* in *J’y pense* practices the complement
of *penser à*. Keep the French interface and direct links between these tools.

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

On 2026-12-23 all 75 offline tests passed locally. Read-only SQLite
integrity and foreign key checks passed for Nuances. All 1,340 examples
were distinct across 502 groups. Denver’s earlier 43-test run predates
these changes. Both machines previously rendered all four grammar books
offscreen. Restart the GUI after updating and rerun the suite on Denver.
