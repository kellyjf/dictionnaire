# Phase 8 · Meeting console

[Plan and publish a lesson](lesson.md) · [Acceptance criteria](implementation.md#61-0608--rehearse-and-teach)

## Start or resume

Use the same [disposable trial](relationships.md#try-the-links-on-a-copy)
as the lesson planner. For older trials see [journal migration 0005](import.md#update-a-phase-8-trial).

1. Open **Library → Missions** and choose the course and lesson. In
   **Meeting and journal**, choose **Schedule** to create a meeting from
   a published edition. Type a date as YYYY-MM-DD or choose **Calendar**
   (Alt+↓). The start time defaults to 10:00 AM in the course time zone.
   Choose a quarter hour and duration. You can save the date before
   deciding the location. Both covers will show *To be confirmed*.
   **Save** selects this meeting in the journal. Use **Edit meeting**
   there to complete the details or select **New meeting** to reuse an edition.
2. **Meeting console** opens the selected meeting with its clock stopped.
   Choose **Start** for a scheduled meeting or **Resume** for a paused one.
   Space also starts the clock. To start directly from the journal use
   **Start scheduled**. The app remembers the last meeting for each lesson.
   A closed meeting opens for review with recorded times and activity
   notes. Without a meeting, the console previews the published agenda or
   an unpublished draft privately. Previewing creates no meeting.
3. Read the current direction and the animator cue. The blue panel
   previews the next activity. Keep this window private.

**Space** pauses or resumes. The large number counts down. **Actual**
counts time spent on this activity, including repeats and overruns.
At zero, the console prompts you to advance. Timing continues until you
pause or move on. The class stays on the current activity.

**Next activity** marks the step done. **Skip** records it as skipped.
Selecting an activity in the run sheet or pressing **Back** lets you
revisit it. Completed or skipped steps reopen paused. **Repeat** starts
another full interval and retains the accumulated actual time. The
published plan stays unchanged.

**Pause and leave** saves the current position and returns to the
journal. **End meeting** or **Finish** on the last step closes the run
after confirmation. Closing locks the timing record. Notes and rewrites
remain available. To teach the same material again, start a new meeting.

## Present safely

Choose **Present** to open a separate **Missions · Participants** window.
On an extended desktop the app places it on another display. Share only
that window. If the displays are mirrored, turn off mirroring or stop
sharing before opening any private field. Hiding an app window cannot
prevent the operating system from broadcasting your entire desktop.

Participants see the activity number, title, timer, French directions and
shared prompts. Live cues, answers, host scripts, the next activity
and notes stay in the private console. Missing or changed sources hide
the presentation. If [text and rights review](lesson.md#optional-text-and-rights-review)
is enabled, the console also checks current clearance.

**Esc** in the presentation closes it. **N** opens the teacher’s private
note field. When the presenter and teacher share one display, the
presentation closes first.

## Capture now, rewrite later

Press **N**, type an anonymous observation and press **Command+Return**
on Mac or **Ctrl+Enter** on Ubuntu. The timer continues while you type.
Spaces and letters go into the note. Saving commits the note immediately
and returns focus to the previous control. Only confirmed notes survive
a crash. If saving fails, the text remains in the editor for another try.

The saved notes appear under their activity. Select one to edit or delete
it. The journal shows all activities together and remains editable after
the meeting ends. Use **Edit** there to change the activity, including for
older notes marked **Activity unassigned**. Deleting a note also removes
its queued rewrite. A rewrite already used in another lesson remains there.

In **Meeting and journal**, select a private note and choose **Rewrite
for next time…**. The new prompt starts blank. Remove names and identifying
details yourself. You can link checked Explorer resources to the private
note. Confirm your review, then choose **Queue for next time**. Cancel
leaves the original untouched. Only the new wording enters the course
queue. The same optional publication setting applies to later drafts.

## Keyboard controls

| Action | macOS | Ubuntu |
| --- | --- | --- |
| Meeting and journal | Command+3 | Ctrl+3 |
| Open the selected meeting | Command+7 | Ctrl+7 |
| Pause or resume outside the note field | Space | Space |
| Previous or next activity | Option+← or → | Alt+← or → |
| Skip | Option+↓ | Alt+↓ |
| Repeat | Option+R | Alt+R |
| Present or hide | Command+P | Ctrl+P |
| Private note | N | N |
| Save note | Command+Return | Ctrl+Enter |
| Cancel a note or hide the presenter | Esc | Esc |
| Pause and leave | Command+W | Ctrl+W |
| End meeting | Command+Shift+Return | Ctrl+Shift+Enter |
| Help | F1 | F1 |

## Recovery and checks

The clock uses monotonic time. SQLite commits the elapsed seconds, current
activity and remaining time on pause, activity change, orderly exit and
every 15 seconds while running. After an interruption, reopen the same
trial, course, lesson and meeting. The clock starts paused at the last
successful save. If another window changed the meeting, reopen it before
making further changes. The journal retains the manual time controls for
corrections to an open meeting.

Run the crash, timing, note, display and keyboard tests with the project
environment. These tests use temporary databases and synthetic notes.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p 'test_mission_console.py' -v
```
