# Missions · Plan and print the travel lesson

[Design and handoff](README.md) · [Acceptance criteria](implementation.md#60-0305--plan-and-print) · [Recovery](import.md)

## Start a private trial

Use the [consolidated copy instructions](relationships.md#try-the-links-on-a-copy)
from the repository root. The preview should list migrations 1 through 4.
An existing Phase 2 copy needs 3 and 4. Close any open trial before upgrading.
For a fresh trial, allow room for a private library snapshot and a second
copy for recovery. A standalone Atlas import lacks the dictionary parents.

Open the migrated copy with the project Python. The language override is optional.

```sh
.venv/bin/python src/gui.py --missions-copy "$target" --language en
```

Choose **Library → Missions** or **Bibliothèque → Missions**. The shortcut
is Command+Shift+M on macOS or Ctrl+Shift+M on Linux. The normal launcher
leaves the live library unmigrated. On first use, the trial installs a
travel theme, teaching relationships, a production objective and activity
templates on the copy. All resources start without local distribution clearance.

The trial saves the last course, lesson and export preferences beside the
copy in a private `.missions.ini` file. Keep the database, backups and
preferences together in a private directory. Restore to a new path with
the [snapshot procedure](import.md). Keep the old copy until the restored
lesson opens and its edition and packet digest match.

## 03 · Find teaching material

1. Create a lesson with **New lesson**. Leave the travel sample checked for
   the eight-step agenda. You can also explore before creating the lesson.
2. In **Explorer**, check **Travel** and **Condition**, select **Connector**
   and choose **Find**. The supplied teaching paths lead to *si* and
   *à condition que*. Inspect **Source** to compare their restrictions.
   Atlas identifies use-0088 as approved and use-0090 as needing review in
   the tested snapshot. A question mark denotes missing restriction evidence.
3. **Related** follows the selected item's local relationships. **Back**
   restores filters, position and selection. Checkboxes persist across
   searches and the count includes hidden selections. **Pin** keeps an item
   near the top of its matching set. Show all results to exceed five per type.
4. Clear both filters to search the whole catalog. Try `si-pattern-04`
   as a conditional example or `advance` for *s’y prendre à l’avance*.
   Check an item, choose **Add to lesson** and choose its step and role.
   A teaching relationship explains a suggestion. Only an explicit addition
   changes the draft.

## 04 · Edit, review and freeze

In **Lesson**, edit shared French directions, optional English support,
duration and private notes by double-clicking an activity or using Edit.
Keep names, answers and surprises out of the shared directions. Move an
activity with **Up** or **Down** or Alt+Up/Down. Its links move with it.
The toolbar arrows move whole lessons in the course. **Move 5 min** shows
the proposed transfer before changing both durations. For the sample,
move five minutes from the missions to the conditional exercise. They
become 15 and 20 minutes respectively. The total remains 90.

Edits save locally in one transaction. If another window has saved a newer
draft, reload and reconcile your changes. A stale save cannot overwrite it.

**Clearance** or **Droits** shows the texts for this draft. Select each row
to read the full text. Decide separately whether to approve the wording and
whether distribution is permitted. These decisions belong to the resource.
Approving a connector cannot clear an example. Leave uncertain material
unchecked and unlink it or replace it with your own reviewed wording.
Resolve source conflicts before use. The sample test decisions were simulated.

**Publish** checks every selection and activity, asks for acknowledgement
of excess time, then shows the instructions and roles together. Check the
review box only after comparing the texts and intended audiences. Publication
creates a local, numbered edition with a digest and a new editable draft.
It sends nothing over the network. Later changes stay in the new draft.

## 05 · Print and teach

In **Handouts** choose the frozen edition, audience, paper, pages per sheet,
image quality and English support. The sheet selector shows logical page
numbers in their physical positions. Export each role separately. The preview
uses the bytes saved to disk. Review the size and open the PDF or its folder.

- **Speaker** gets the starters, selected vocabulary and mission goals.
- **Partner** gets a separate complication. Reveal the price increase during
  the exchange. Ask what would change the decision and confirm the first step.
- **Teacher** gets the agenda, facilitation cues, selected references and keys.
  Private editing notes and meeting observations stay in SQLite.

Choose a consecutive 1-, 2- or 4-up reader for a full cover and linked contents.
For single-sided printing use 2- or 4-up cut-and-stack. Keep sheet order,
cut on the guides and stack piles left to right across the upper row, then the
lower row. For 12 logical pages at 4-up the first sheet reads 1, 4, 7, 10.
Changing English support may change page count. Check the new preview.

In **Meeting and journal** start a meeting against the intended edition.
The [meeting console](console.md) opens with a live clock. Use **Pause
and leave** to return to manual timing and the journal. Select **Meeting
console** to resume. **Anonymous note** keeps the original observation private.
To propose a follow-up, check the queue option and write a separate prompt.
In the next lesson of that course, open the journal, select the prompt and
add it to a draft step. It still needs review and distribution clearance.
The source note remains with the original meeting.

## Repeat the offline checks

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p test_mission_lesson.py -v
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s src/tests
```

The fixtures use synthetic approvals. The test suite verifies graph discovery,
reimport, history, draft conflicts, immutable meetings, private follow-up,
all ten layout and language choices for each role, link coordinates, image
presets and odd pile depths. For Gate A, have a facilitator run the paper lesson
with a speaker and a listener. Record any step needing developer help, retain
marked-up pages privately and check the rewritten follow-up after reopening.
