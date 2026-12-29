# Phase 1 · Atlas inventory and migration

[Design handoff](README.md) · [Task 01 and acceptance criteria](implementation.md#59-0102--import-and-link)

The standalone importer runs offline with the project Python environment. It
doesn't run at application startup. Use a fresh disposable path outside the
Atlas checkout. The importer refuses the project's live library and aliases
of either database. It has no default target.

An empty target receives migration 0001. When the target also has the
required dictionary, Nuances, Difficultés and grammar tables, the same
command includes migration 0002 for [dictionary relationships](relationships.md)
and 0003–0005 for the [Explorer, lesson planner and journal](lesson.md).
Phase 5 reads the frozen packet from migration 0004.
Check the planned migrations in the preview before applying them.

## Update a Phase 8 trial

The December 27 Mac demo already has migration 0005. For an older trial
with migrations 0001–0004, close the trial and use a separate SQLite
snapshot. Set `target` to the path of that disposable snapshot. Keep the
matching private `.expressions.db` and `.missions.ini` beside it.

```sh
.venv/bin/python src/import_atlas.py --journal-only --db "$target" --dry-run
.venv/bin/python src/import_atlas.py --journal-only --db "$target" --apply
```

The preview should report version 5 planned. Apply creates a private
backup beside the target and adds meeting details and activity links to
notes. This operation leaves the Atlas import and published editions
alone. Earlier notes have no activity number. Assign one in the journal.
Startup never runs migrations.

## Preview, apply and verify

From the repository root, create a private trial directory and run a preview.

```sh
atlas="$HOME/src/openai/atlas_codex"
trial=$(mktemp -d)
target="$trial/missions.db"
.venv/bin/python src/import_atlas.py --source "$atlas" --db "$target" --dry-run \
  > "$trial/preview.json" 2> "$trial/errors.json"
cat "$trial/preview.json"
```

A preview reads any existing target in read-only mode and simulates the
migration and merge of its Missions tables in memory. It leaves an absent
target absent. Inspect the inventory, changes, conflicts, missing rows and
unresolved references. A failed command exits with status 1 and reports the
error on stderr, including the input name and line for malformed text rows.

To test with legacy data, start instead with a fresh directory and make a
consistent copy **before** the preview. Treat the entire directory as private.

```sh
PYTHONPATH=src .venv/bin/python -c 'from pathlib import Path
from sys import argv
from library_db import DB
from transfer import snapshot
copy = Path(argv[1]).resolve()
copy.touch(mode=0o600, exist_ok=False)
snapshot(DB, copy)' "$target"
```

After reviewing the preview, pin that input snapshot and apply to the same
trial path. Run another preview to verify zero additions, changes, conflicts
and retirements. Unresolved conflicts from earlier imports remain visible in
`conflicts` even when `counts.conflicted` is zero.

```sh
digest=$(.venv/bin/python -c 'import json,sys
print(json.load(open(sys.argv[1]))["digest"])' "$trial/preview.json")
.venv/bin/python src/import_atlas.py --source "$atlas" --db "$target" \
  --apply --expect-digest "$digest" > "$trial/applied.json"
.venv/bin/python src/import_atlas.py --source "$atlas" --db "$target" --dry-run
```

Only `--apply` writes. A changed existing target gets an integrity-checked
SQLite backup next to the copy before any writes. Its name appears in
`backup`. Migrations, comparisons, content changes and the import log share
one write transaction. A staged row mismatch, invalid reference or failed
SQLite check aborts the batch. To recover, close the trial, keep the failed
copy for diagnosis and use the backup as the source of a fresh SQLite
snapshot in a new private directory. Never replace a running library. Remove
the private trial and backups when finished.

## What the comparison includes

- `src/missions_0001.sql` installs only `lm_` objects. The importer checks
  the ordered version and SHA-256 history in `lm_migration` and the installed
  schema. Add future scripts to `MIGRATIONS` in order and leave applied
  scripts unchanged. `lm_import` records one row per distinct source digest.
  Counts cover imported data rows, including relationships and catalog
  records. They exclude the two logs.
- `src/missions_source.py` reads the 14 normalized tables in
  `output/atlas.sqlite3` by primary key. It checks source columns, key order,
  foreign keys, slot references, context consistency and the rebuilt
  `lm_atlas_usage` against the upstream view when present. The snapshot
  digest covers ordered records and the names and hashes of text inputs.
- `src/missions_text.py` requires the mission contexts, missions, English
  goals, reference exchanges, variations and starter functions under
  `data/handouts/`, plus `patterns.psv` and `starter-sets.psv` under
  `data/conversation/`. The optional English label lookup can leave a
  French context untranslated. The three activity JSON files are inventoried
  only. The importer uses the explicit starter code mapping from Atlas and
  reports unknown codes. No runtime import of Atlas code is needed.
- Mission keys remain strings. A shared opening leads to either of two
  replies and their respective exits. `lm_pattern_row` keeps the final row
  number separately. Duplicate assignments quarantine every candidate,
  withdrawing any previous link for that row. Raw French endings retain
  `^` and `~` and their zero-based offsets. Starter functions, stems and
  pattern sets retain separate identities.
- Atlas review statuses stay in the mirror. Each local resource starts
  pending with distribution disabled. `lm_release_eligible` lists only
  individually approved, cleared, active resources without an override
  conflict. Approval of a use cannot clear its examples. No material is
  published by this importer.
- A source change resets local approval and clearance. `lm_override` retains
  teacher edits against the original digest. Review `lm_conflict` before
  rebasing any edit. Missing records stay in place by default. Use
  `--complete` on both preview and apply only for a known complete snapshot.
  It retires missing resources and prunes obsolete source rows. Retired
  missions retain local finish criteria and branches. Keep teacher-created
  resources under a separate origin and use overrides for local edits.

## Offline acceptance

```sh
PYTHONPATH=src .venv/bin/python -m unittest discover -s src/tests -p test_import_atlas.py -v
```

The synthetic fixture includes missions 15.1 and 15.4, uses use-0088 and
use-0090, a pending example, two lexical senses, a rule, a card and legacy
learner tables. Tests cover a new and existing target, replay, rollback
after writes, edited inputs, independent approvals, teacher conflicts,
ambiguous links, retirement and recovery. The full-library trial also
compares legacy schema and table contents against the pre-migration backup.
