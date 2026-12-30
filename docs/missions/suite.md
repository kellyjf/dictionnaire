# French Suite and Meetings

**Meetings** is the organizer's repository. The app, command and existing
trial still use **Missions**. **Meeting Prep** is the proposed learner app.
See the [suite handoff](https://github.com/kellyjf/french-suite/blob/main/HANDOFF.md)
for the development sequence and verification checklist. The shared
packages and the organizer's repository require GitHub access.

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

| GitHub repository under `kellyjf` | Local folder under `~/src` | Owns |
| --- | --- | --- |
| `dictionnaire` | `dictionnaire` | Dictionary, expressions, nuances, difficulties, grammar, existing prototype |
| `connecteurs` | `connectors` | Connecteurs browser, constructions, examples and specialist work |
| `accentlab` | `voyelles` | Phonique, Accent Lab, practice profiles and recordings |
| `meetings` | `missions` | Lesson plans, activities, schedules, handouts, meetings and journal |
| `french-suite` | `french-suite` | Reusable suite-data, suite-ui and Folio Press packages |

For a fresh checkout, specify the local folder when the two names
differ, for example `git clone git@github.com:kellyjf/meetings.git missions`.
Existing checkouts can stay in place. The Applications menu uses local
paths and installed commands.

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

## Personal practice proposal

The following names describe the proposed workflow. The installed planner
still uses `missions`. The commands and paths above continue to apply.

| Term | Meaning | Example |
| --- | --- | --- |
| Theme | What people talk about | Travel |
| Situation | Where, with whom and under what circumstances | Calling a hotel |
| Mission | A conversational goal | Change a reservation, clear up a misunderstanding or convey an idea without knowing the word |
| Strategy | How the speaker pursues a mission | Repeat a date for confirmation or describe what an object does |
| Starter | An opening that lets the speaker continue with simple French | *C’est pour…* or *Je cherche…* |

One meeting can combine several themes and missions. One mission can
recur across themes. A lesson is a reusable plan. A meeting is a scheduled
occasion that uses a particular edition of the plan.

### Existing Atlas material

Reuse the [Phase 8 import](import.md#what-the-comparison-includes).
In the 2026-12-29 trial, all 57 mission keys, French titles and goals
match `atlas_codex/output/missions/missions.sqlite3` after removing the
`v4-` prefix from the Atlas keys. The trial has 13 groups of conversational
goals and 285 dialogue turns. For example, mission `5.3`, *Contourner un
mot*, asks the learner to describe an object without naming it. The same
mission can be practised while cooking or shopping.

The 93 mission row links in `output/missions/patterns.sqlite3` cover 38
missions, 18 sentence patterns and 180 associated examples. The trial
also includes the 25 stems, 100 uses and 400 endings from
`data/conversation/starter-sets.psv` and 31 functions from
`data/handouts/starter-functions.psv`. Preserve their distinct source
keys. A link to an example is neither a complete list of valid responses
nor a count of the options a learner was asked to recall.

### From the organizer to the learner

**Meetings** publishes a participant handout and a small offline study
pack from the same edition. The pack contains the question of the week,
selected vocabulary, examples, starters and practice goals. Exclude the
animator's cues, answer keys and journal. **Meeting Prep** also accepts a
question typed by the learner. Keep drafts, feedback, recordings and
progress private. Importing a revised pack preserves earlier work and
reuses existing cards for unchanged material.

Build the **Starters** browser from those existing records. Group openings
by what they help someone do. Show the simplest continuation first, its
register, a short example and any usage constraints. For example, Atlas
uses *Je peux…* both to offer help (*Je peux porter ton sac*) and to
ask permission (*Je peux entrer ?*). Link related expressions and
constructions.

### Review across activities

Record each attempt against its prompt, the specific targets tested,
the learner's response, help used and outcome. Keep task success,
language accuracy and range of expression separate. For an exercise
with five explicit targets, two independent recalls, one prompted
recall and two misses are three different outcomes. Schedule each
target separately. Leave untested targets unchanged. Accept appropriate
alternatives in open conversation without imposing a fixed answer list.

For a recurring error, offer a short correction and a retry, then revisit
it later without a hint in a different situation. Keep the evidence for
each attempt. Group recurring errors under the same practice goal.
Uncertain feedback and optional changes of style do not create failures.
The shared review code can calculate due dates from these observations
while each trainer decides what counts as a successful attempt.
