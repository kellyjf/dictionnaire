# Missions · Plan and print a lesson

[Design and handoff](README.md) · [Acceptance criteria](implementation.md#60-0305--plan-and-print) · [Recovery](import.md)

## Start a private trial

On the original Mac, open `exports/missions-phase-8-20261227-172853/`.
**Plan a lesson.command** and **Préparer une leçon.command** start at
Explorer in English and French. **Meeting.command** and **Séance.command**
start at the journal or a meeting. All four use the same disposable
database. It contains a snapshot of the previous trial. Later edits in
the earlier copy stay separate. If a meeting opens, choose **Pause and leave** to
reach the journal. A closed run opens at the journal. Choose **Schedule**
for another meeting or **Meeting console** to review the previous one.
Choose **Handouts** (Command+4) for the PDF preview. Restart the prototype
after updating the code. To open the dictionary on that trial instead,
run this from the repository root.

```sh
.venv/bin/python src/gui.py --missions-copy data/missions-phase-8-20261227-172853.db --language en
```

### Set up a new trial

Use the [consolidated copy instructions](relationships.md#try-the-links-on-a-copy)
from the repository root. The preview should list migrations 1 through 5.
An existing Phase 2 copy needs 3 through 5. For a Phase 8 trial, use
[the journal upgrade](import.md#update-a-phase-8-trial) on a separate copy.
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
templates on the copy.

The trial saves the last course, lesson and export preferences beside the
copy in a private `.missions.ini` file. Keep the database, backups and
preferences together in a private directory. Restore to a new path with
the [snapshot procedure](import.md). Keep the old copy until the restored
lesson opens and its edition and packet digest match.

## Build a lesson

A course is an ordered set of lessons. Each lesson has a timed agenda.
A mission is a speaking goal, such as asking for help. A context groups
related missions. **Help** explains these choices inside Missions.

Choose **New lesson** and check a mission or a whole context. The planner
also picks up checked missions and contexts from Explorer, including hidden
checks. The activity preview changes as you choose. Set the duration and
review context. **Create draft** saves the agenda for editing in **Lesson**.
The first menu also offers **Travel sample** and **Manual agenda**.

Every new agenda begins with a welcome and ends by asking what helped,
what to change and which topic to discuss next. Select either activity
for the host’s French script. The animator packet and meeting console
also include the script. **Free conversation** reserves 30 minutes by
default. The draft offers two French questions at each of A2, B1 and B2
for the selected theme. Edit the activity to adapt them. Publish a new
edition to include the questions in an older lesson. In short lessons
the planner reduces or omits this activity.
Check the timed preview or uncheck it to leave more time for other work.

For an older draft, choose **Lesson → Add host activities**. Check the
proposed timing before accepting. This keeps the selected language review
time and adjusts other activities to fit. Earlier published editions and
their meetings stay unchanged.

### Choose resources and preview an activity

In **Lesson**, the book button beside **Append** previews the highlighted
template before you add it. Select a row in the agenda to work on an
activity already in your draft. A **!** in the Links column flags a
missing resource. Look under **Resources** for what's missing, what's
optional or a message that the directions are self-contained.

Try **A change of plans** in a manual agenda.

1. Select the template and choose **Append**. Under **Resources**, click
   **Choose…** (Command/Ctrl+Shift+G). The guide starts with the first
   missing item. The travel sample may already have these resources.
2. Choose **Initial plan**. Read the proposed goal and select **Add to
   activity**. This saves it as a shared prompt and advances to the live cue.
3. Add the sample cue or choose **Write a cue…** and describe what to
   reveal and when. Only the animator receives it. Add optional resources
   if useful. **Done** closes the guide. Each addition has already saved.
4. Use **Preview activity** (Command/Ctrl+Shift+P) in Lesson or from the
   guide. It opens the **Participant** handout. Switch to **Animator** to
   see the cue and teaching tips. Compare English and French instructions,
   use the arrows for continuation pages and zoom or drag for detail.

The preview shows just the selected activity.
It leaves the lesson, meeting, published editions and export settings
unchanged. Planning notes stay out of both views. The checklist follows the
built-in template. If you adapt the directions, use your judgment about
which items still apply. A missing item is a reminder and leaves publication
available.

For **Language review**, **Choose…** opens the student handout editor
below. To explore from an attached resource, use [Find links](#find-links).

### Choose what goes on the student handout

Choose the lesson in the toolbar, then **Lesson → Student handout**.
The number on the button counts the checked items in this draft.
New lessons built from missions start with suggestions for the selected
context. An older lesson or an empty draft can add the same review.

- **Language points** lets you choose difficulties, nuances and grammar
  points independently. Search the 39 original conversation notes by
  context or wording. Apply the checked choices, including hidden ones.
- **Expressions** searches dictionary phrases and headwords as you type.
  You can also search definitions and examples. Choose **Use this
  expression** or double-click. Add as many as needed. Only the French
  phrase goes into the review. In Explorer, **Expressions** defaults
  to the current lesson. Uncheck that destination to suggest the phrase
  for your next new lesson instead. The picker includes additions and
  revisions saved through [Library → Expressions](../../README.md#expressions)
  in the same library. Source notes stay private. Separate trial copies
  keep their own entries.
- Uncheck any item to leave it out. Choose **Save to lesson**. Adding the
  5–10 minute discussion leaves other activities untouched. Check the
  total and shorten another activity if needed.

Use **Publish** to make a new edition. Both packets
include the checked material under **Language review**.
The projector shows the shared discussion prompt. The Handouts tab
warns if the selected edition has different review items from the draft.
Earlier editions keep their original handouts. Rehearsing under
**Private practice** leaves the lesson unchanged.

Full library copies read their own `expressions` and `lexemes` tables.
The compact demo has an empty dictionary and a separate lexical file beside
the trial. Keep the matching `.expressions.db` file when moving the demo.
For a new empty trial only, set `target` to the disposable database path
and run the following once. This reads the source in read-only mode and
refuses to replace an existing file.

```sh
PYTHONPATH=src .venv/bin/python -c 'import sys; from mission_expressions import snapshot_expressions; print(snapshot_expressions("data/dictionnaire.db", sys.argv[1]))' "$target"
```

## 03 · Find teaching material

1. Create a lesson with **New lesson**. Choose **Travel sample** for
   the eight travel activities with a welcome and closing. You can also
   explore before creating the lesson.
2. In **Explorer**, open **Link filters**. The menu lists topics and
   missions with teaching links. For the travel sample, select **Travel
   with friends** and **Express a condition**, then select **Connector**.
   Each filter applies immediately. Results must match every selected link.
   These filters change the
   results only. Use **Find** or Return for a word or ID. The supplied
   teaching paths lead to *si* and *à condition que*. Inspect **View source**.
   A question mark denotes missing restriction evidence.
3. Highlight a row to see **Suggested activities** on the right. **Find
   links** opens related material beside the list. Check contexts and
   missions for **New lesson** or enable **Select for journal** to mark
   other resources. Checks persist across searches and the count includes
   hidden selections. **Pin** keeps an item
   near the top of its matching set. **Show all results** starts checked
   in the default mode. Uncheck it for a shortlist.
4. Clear both filters to search the whole catalog. Try `si-pattern-04`
   as a conditional example or `advance` for *s’y prendre à l’avance*.

### Suggested activities

1. Open the travel sample. In **Explorer**, clear any link filters, choose
   **Connector**, enter `use-0088` and press Return. Click **Si · If**.
   Suggestions use only the highlighted row. You can leave the boxes alone.
2. In the right pane, choose **Preview** beside **Connect two ideas**.
   Look for *si* in the participant handout. You can also inspect the
   animator packet and see whether the activity needs any other material.
3. Close the preview. Click **+ Add · Connect two ideas** to save a new
   seven-minute activity with *si* already attached as a shared prompt.
   It goes before free conversation or the closing. The other activities
   keep their times, so check the total in **Lesson**.

**Attach to #…** adds the resource to a compatible step already in the
draft. **View #…** opens a step that already uses it. Both the preview
and [Try in workshop](workshop.md#open-the-workshop) leave the plan
unchanged. You can practise *si* privately there before deciding to add it.

### Find links

Suppose you want a sentence for practising *si*. You can look up a
connector and follow its links to examples, even if you have already
checked other material for a different activity.

1. Open the travel sample. In **Explorer**, clear any link filters, choose
   **Connector**, enter `use-0088` and press Return. Highlight **Si · If**.
   You can leave the checkbox alone.
2. Choose **Find links**. Your list, scroll position and checks stay in
   place. The side pane shows related resources and explains the link
   for the highlighted result. **Done** or Esc closes the pane.
3. Select *Si tu passes demain, je te montrerai le jardin.* In **Suggested
   activities**, choose **Attach to #5 · Under what condition?**. Your step
   number may differ. This adds only that sentence as a shared prompt.
4. In **Lesson**, select the activity to see the sentence under
   **Resources**. After publication everyone can read it on the handout.
   Ask each person to keep *Si tu passes demain…* and invent a new ending.

If you already have a resource in **Lesson**, highlight it and use **Find
links** right there. The links open beside the resource list. **Unlink**
removes an attachment from this activity and keeps the original in Explorer.

### What the right pane shows

In Explorer the details explain the highlighted resource, including its
French text, translation, source and context where available. **Example**
includes connector sentences from the Atlas database and conversation
models from Atlas's `data/conversation/patterns.psv`. The **In class**
suggestion gives you a way to use the example. **View source** opens
the source record for closer inspection.

### Optional text and rights review

**Missions → Preferences → Require text and rights review** starts off.
Explorer includes the full catalog, and **Publish** makes a local edition
without a checklist. Existing review decisions stay unchanged. This setting
is saved beside the trial database in its private `.missions.ini` file.
Animator cues, answers and private notes stay off the participant handout
in either mode.

Enable this option to show **Status**, **Include pending**, **Text and
rights** and the publication checklist. **Include pending** keeps the
reviewed shortlist and adds up to five pending results of each type.
**Show all results** removes those limits.

**Preview** means the wording needs review. **Private** means the wording
has been reviewed and distribution permission is pending. **Ready**
means both checks passed for this version. Use **Text and rights** to
review one item or **Publish** to review the lesson. A source's own
approval is separate from the local decision to distribute the material.

## 04 · Edit and publish

In **Lesson**, double-click an activity or choose **Edit**. Set the minutes
beside its title and edit the French and English directions side by side.
Enlarge the window for longer directions or drag the horizontal divider
to give the animator cue and planning note more room. **Save** updates
the draft. **Cancel** or Esc leaves it unchanged.
Keep names, answers and live developments out of the shared directions.
Use **Animator only** for information to introduce during the activity.
**Private note** stays out of both PDFs. Move an
activity with **Up** or **Down** or Alt+Up/Down. Its links move with it.
The **Missions** menu moves whole lessons earlier or later. **Move 5 min** shows
the proposed transfer before changing both durations. Select an activity
to see its planning note. Use **Private note** to add, edit or delete it.

Edits save locally in one transaction. If another window has saved a newer
draft, reload and reconcile your changes. A stale save cannot overwrite it.

With optional review enabled, **Publish** shows the instructions and roles
together. Once you have
reviewed the wording, audiences and distribution rights, check the single
review box. It checks both columns for every resource used in this lesson.
Choose **Checklist** to inspect individual entries. Unchecking one prevents
publication. Cancel leaves the review decisions unchanged. Replace or remove
uncertain material before publishing. The demo uses simulated decisions.

Confirm any excess time before publishing. Publication
creates a local, numbered edition with a digest and a new editable draft.
It sends nothing over the network. Later changes stay in the new draft.

## 05 · Print and teach

In **Meeting and journal**, choose **Schedule**. Type a date as YYYY-MM-DD
or use **Calendar**. The start time defaults to 10:00 AM in the course
time zone. Choose a quarter hour and duration. The agenda total is separate
so you can allow time for a break. A blank location prints as *To be
confirmed*. Use **Edit meeting** to complete the details. Choose
**New meeting** from the list to reuse the edition on another date.

In **Handouts**, check the edition and the meeting details on the cover.
Use **Meeting and journal →** to change them. Expand **Participant**
or **Animator** on the left and select a
page. The preview shows its physical side and outlines the chosen page on
multi-page sheets. Use the arrow buttons, arrow keys or Page Up and Page
Down to change sides. Pinch or use the scroll wheel to zoom, drag to pan
and choose **Fit page** to reset. Select paper, layout, quality and language,
then export each role separately. The preview uses the bytes saved to disk.

- **Participant** is the single PDF for the whole group, including starters,
  shared examples, questions and selected language points.
- Keep **Animator** private. It includes the host's scripts, live cues,
  references and answer keys. In the travel activity the animator announces
  a 30% ticket price increase after the first proposal. Private editing
  notes and meeting observations stay in SQLite.

**English instructions** prints the directions once in English. Keep words,
sentence starters and examples such as *« Si je peux… »* in French. This
also applies to the sample's live cues. For a custom
activity write the full English instruction, including any French quotations,
in **Edit activity**. A blank English field uses the shared prompt. Uncheck
the option for French directions. Check the preview after changing language.

### Print and cut

Choose a consecutive 1-, 2- or 4-up reader for a full cover and linked contents.
At 1-up the two print checkboxes are hidden. At 2-up and 4-up **Two-sided**
defaults to on, independently of print order. The trial remembers your choice.
For a cut stack, choose 2 or 4 pages per sheet and check **Cut and stack**.
The PDF already contains the smaller pages. In the printer dialog choose
**one PDF page per side**, actual size, normal order, and the matching paper.

| Handouts options | Printer setting |
| --- | --- |
| Two-sided off | Print single-sided. A 12-page 4-up job starts with 1, 4, 7, 10. |
| 4-up and Two-sided | Portrait, flip on the long edge. |
| 2-up and Two-sided | Landscape, flip on the short edge. |

Print each role separately. For a 12-page 4-up duplex packet, the first
sheet has 1 and 5 above 9 and a blank. Turn it over like a book. The back
has 6 and 2 above a blank and 10. This puts the contents behind the cover.
Keep the cover face up on top, cut along the guides and assemble the piles
from left to right, upper row first. Put the upper-left pile on top, then
the upper-right beneath it, then the lower row. Discard fully blank pieces.
The old single-sided files need to be exported again for two-sided printing.

### Capture and follow up

In **Meeting and journal** select the planned date and choose **Start scheduled**.
The [meeting console](console.md) opens with a live clock. Use **Pause
and leave** to return to manual timing and the journal. Select **Meeting
console** to resume. **Anonymous note** keeps the original observation private
and associates it with the selected activity. Select a saved note to edit
or delete it. For earlier unassigned notes choose an activity in **Edit**.
To propose a follow-up, check the queue option and write a separate prompt.
In the next lesson of that course, open the journal, select the prompt and
add it to a draft step. The same optional review setting applies.
The source note remains with the original meeting.

For **Gate A**, the speaker and listener work from paper. Packing and
conditions (steps 3 and 4 in the original travel edition) are spoken.
The lines are for optional notes.
No student screen or recording is required. The facilitator can jot down
an anonymous difficulty on paper during the conversation. To test recovery,
save it in **Meeting and journal** and queue a separate rewrite. Reopen the
next lesson and check that only the rewrite appears in the queue. Keep
marked-up handouts and a private list of places where the facilitator needed
help. That usability feedback stays outside the teaching queue.

## Repeat the offline checks

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p 'test_mission*.py' -v
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s src/tests
```

The fixtures use synthetic approvals. The test suite verifies graph discovery,
reimport, history, draft conflicts, immutable meetings, private follow-up,
all eighteen layout and language choices for each role, link coordinates, image
presets and odd pile depths. For Gate A, have a facilitator run the paper lesson
with a speaker and a listener. Record any step needing developer help, retain
marked-up pages privately and check the rewritten follow-up after reopening.
