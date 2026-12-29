# French Suite and standalone Missions

The Dictionnaire checkout includes its original [Phase 8 prototype](lesson.md)
and an optional teaching pack exporter. A fresh checkout has no imported
trial, teaching packs or standalone Missions application. The steps below
assume you have the corresponding sibling projects.

## Start with the imported trial

Double-click **Open Missions trial.command** in `~/src/missions` or run

```sh
cd ~/src/missions
./Open\ Missions\ trial.command
```

The title ends with **trial**. This copy has the pilot lessons, published
editions, meetings and notes. Choose **Materials** to browse the two offline
packs. Select an expression or construction, choose **Add to handout…** and
**Save to lesson**, then publish a new edition when ready. The original
dictionary prototype and its launchers still use their own data. Changes
to either copy stay in that copy.

## Code and data ownership

| Sibling checkout | Owns |
| --- | --- |
| `dictionnaire` | Dictionary, expressions, nuances, difficulties, grammar, existing prototype |
| `connectors` | Connecteurs browser, constructions, examples and specialist work |
| `voyelles` | Phonique, Accent Lab, practice profiles and recordings |
| `missions` | Lesson plans, activities, schedules, handouts, meetings and journal |
| `french-suite` | Reusable suite-data, suite-ui and Folio Press packages |

Keep each checkout and virtual environment separate. Only the app that owns a
database writes to it. Install local wheels into each environment or use
editable package installs during development. The dictionary works without
the suite. To enable the suite in a fresh dictionary environment run from
the Dictionnaire checkout with its virtual environment activated.

```sh
python -m pip install -e ../french-suite/packages/suite_data -e '../french-suite/packages/suite_ui[viewer]' -e ../french-suite/packages/folio_press -e '.[suite]'
```

For a command-line export without the desktop integrations, install just
the data package with `python -m pip install -e ../french-suite/packages/suite_data`
in the activated Dictionnaire environment. The standard editable dictionary
install registers `dictionnaire-pack`.

The sibling READMEs describe their own installations. Third-party wheels
must match the target platform. Keep private data, generated documents,
wheel output, preferences, backups and virtual environments outside Git.

## Refresh the teaching material

Choose **Applications → Export data pack…** in Dictionnaire or Connecteurs.
The standard destinations are `~/FrenchSuite/Packs/dictionary_lessons.db`
and `~/FrenchSuite/Packs/connector_lessons.db`. Alternatively use a
consistent disposable SQLite copy for each source.

```sh
~/src/dictionnaire/.venv/bin/dictionnaire-pack --source /path/to/dictionary-copy.db
~/src/connectors/.venv/bin/connectors-pack --database /path/to/connecteurs-copy.sqlite3
```

The dictionary export includes personal expression wording, headwords,
definitions and examples. Private expression source notes, history, scans
and credentials stay out. Difficulty entries include a heading and page
reference. Connecteurs exports one record per sense and construction.
Treat these as private teaching files.

On the same computer, choose **Library → Refresh packs** in Missions if
the programs share the same root. For a different computer or the isolated
trial, copy the exported pack and choose **Applications → Update data pack…**
in that instance of Missions. A previous valid version is retained beside
its replacement. Saved wording and published editions stay in the lesson
database. Practice in the specialist apps requires those programs locally.

## Back up and recover

Plain `missions` opens `~/FrenchSuite/Missions/missions.db`. The trial uses
`~/src/missions/data/trial/Missions/missions.db`. Set `FRENCH_SUITE_HOME` or
pass `missions --root DIRECTORY` to choose another root. Preferences are
beside the lesson database. A new root can operate without either pack.

Use **Library → Back up…** for the private lesson archive. Restore with
`missions --root NEW_FOLDER --restore BACKUP.zip`, then run
`missions --root NEW_FOLDER --verify` and inspect the PDFs and journal.
Keep separate backups of the dictionary, Connecteurs and Phonique.
For another Phase 8 import use `missions --root NEW_FOLDER --import-phase8 COPY.db`.
The importer refuses an existing destination and copies only its own
lesson tables. It verifies the published packets and database integrity.

## Before Phase 9

Run an independent facilitator trial from planning through private
follow-up. Check duplex cutting on real paper, extended-display privacy,
audio and Ubuntu. Confirm participant access, deletion, recovery, cost
and an offline alternative before any participant service or group rollout.
