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

- At the last handoff the user had a loader running on another machine and
  requested read-only database access. Keep this constraint until lifted.
  Use SQLite URI `mode=ro` and temporary or in-memory test databases. Normal
  GUI startup initializes schemas. A zero-dollar load can also write data.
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
| `src/grammar/` | Four-book browser, concept hierarchies, full-text search, French spaCy mappings, OCR, book outlines, SQL schemas, builders and optional local web UI. The reader prefers `data/grammar.db` and accepts the existing `sources/grammar.db`. PDF lookup prefers `exports/` then `sources/`. |
| `src/grammar_bridge.py`, `src/parse_sentence.py`, `src/questions.py` | The independent diagrammer runs the parser in a subprocess with the current interpreter. Only an explicit question invokes OpenAI. Question history supports follow-ups, grammar links and flashcards. |
| `src/reference.py`, `src/pdf_zoom.py` | Larousse and Hanse difficulties, Le Robert and shared PDF navigation. Keep printed page numbers distinct from PDF positions. |
| `src/study.py`, `src/cards.py`, `data/apprentissage.db` | Personal cards, reviews, questions, media and settings are separate so vocabulary refreshes preserve them. Cards can target dialogues, cloze passages, examples and constructions. Default batches of ten require four consecutive successes. Reviews start at 20 hours and change by 25% within 20–2000 hours. All are configurable. See [study](docs/study.md). |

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

The Mac and Denver each passed 43 offline tests and rendered all four books offscreen.
Local sentence analysis succeeded for *J’y pense*. No paid requests or full
OCR rebuild were needed. Verify the installed model and PDF paths when
diagnosing differences across hosts. After source updates, restart the GUI.
