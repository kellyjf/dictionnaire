# Phase 2 · Dictionary relationships

[Planning and milestones](README.md) · [Import and recovery](import.md)

## Try the links on a copy

Run from the project root. This trial uses the private consolidated library
and the local Atlas checkout. Keep the temporary folder private. Allow room
for the SQLite copy and its pre-migration backup.

```sh
atlas="$HOME/src/openai/atlas_codex"
trial=$(mktemp -d)
target="$trial/missions.db"
PYTHONPATH=src .venv/bin/python -c 'from pathlib import Path
from sys import argv
from library_db import DB
from transfer import snapshot
copy = Path(argv[1]).resolve()
copy.touch(mode=0o600, exist_ok=False)
snapshot(DB, copy)' "$target"
.venv/bin/python src/import_atlas.py --source "$atlas" --db "$target" --dry-run \
  > "$trial/preview.json"
cat "$trial/preview.json"
```

Check for migrations 2 through 5 in the preview. They require the lexical,
Nuances, Difficultés and grammar tables. Migration 2 adds dictionary links.
The later scripts support the [offline lesson and handouts](lesson.md).
An empty Atlas target lacks the reference tables and remains at version 1.

```sh
digest=$(.venv/bin/python -c 'import json,sys
print(json.load(open(sys.argv[1]))["digest"])' "$trial/preview.json")
.venv/bin/python src/import_atlas.py --source "$atlas" --db "$target" \
  --apply --expect-digest "$digest"
.venv/bin/python src/gui.py --missions-copy "$target" --word assister --sense 3
```

Add `--language en` or `--language fr` for a particular interface.
The trial launcher refuses the live library, disables dictionary loading
and uses an in-memory study profile. Links persist in the trial database.
The reference PDFs and OCR files still come from the normal local folders.
After closing the trial, keep any wanted trial work private. To start over,
use another disposable copy or restore the verified backup to a new path.

## What to check

- **Synonyms** in teal and **antonyms** in rust stay in the same order
  above the definitions. Bold text and a dot mark terms for the selected
  sense. Select a term to follow it. If several
  entries match, choose one from the filtered list. Back (Alt+Left) restores
  the sense and detail section.
- **Usage / Difficultés** (Alt+D) and **Nuances** (Alt+N) show counts only
  when matches exist. Choose the exact group or numbered section from the
  menu when there is more than one destination. These actions are also
  available under Word / Mot.
- **Link senses / Lier les sens** (Ctrl+Shift+L, Command+Shift+L on macOS)
  opens the group's checkboxes. Select a row to see the member's distinction
  and example. Check any applicable senses, then save. Follow the numbered
  links in Nuances to return to the dictionary. A partial check flags a
  changed source. Recheck after reviewing it, uncheck to remove it or leave
  it untouched. Missing and ambiguous members must be resolved before saving
  a new link.
- **Rule comparison** also works on the normal, unmigrated library.
  Enter *malgré* in the dictionary. Find Larousse §1 under Usage / Difficultés
  and choose Compare with a rule beside the page link. Search for 1253.
  Check the two highlighted PDF passages. The grammar source is *Grevisse
  de l’enseignant*, printed page 308 (PDF 310). Turn a page in either pane
  to clear confirmation. **Passages** searches the books independently of
  the rule list. **Contents** opens the book outline or the original printed
  contents. Both are read-only. Return to **Rules** to review a
  numbered rule. Only explicit confirmation and approval save a link.
  The rule keeps its own status. A verified rule
  opens from the dictionary and links back to the marked section. Review
  link lets you check it again or remove it.

## Storage and tests

The normal application never installs a migration on startup. The word
strip, reference links and rule comparison work without the new tables.
Editing links requires migration 0002. In `src/dictionary_links.py`,
`lm_sense_nuance` records the sense ID, group ID, stable member key and
evidence from the lemma, category, definition and member comparison.
Member order and the group's display title can change independently.
`lm_difficulty_rule` records the book, heading, section, excerpt fingerprint,
rule ID, rule fingerprint and review state. Section zero identifies an
unnumbered entry. Navigation rechecks the sources, including uniqueness.
A stale relationship stays available for review. No approval is inferred
from matching text or from an Atlas import.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p test_dictionary_links.py -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s src/tests -p test_import_atlas.py -v
```
