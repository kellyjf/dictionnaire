# Phase 8 · Meeting console

[Plan and publish a lesson](lesson.md) · [Acceptance criteria](implementation.md#61-0608--rehearse-and-teach)

## Start or resume

Use the same [disposable trial](relationships.md#try-the-links-on-a-copy)
as the lesson planner. No additional migration is required.

1. Open **Library → Missions** and choose the course and lesson. In
   **Meeting and journal**, choose **Start meeting**. Select a published
   edition. The first activity starts timing immediately.
2. For an existing meeting, select its date and edition and choose
   **Meeting console**. Reopening restores the activity and pauses its clock.
   The application remembers the last selected meeting for each lesson.
3. Read the current direction and the smaller teacher cue. The blue panel
   previews the next activity. Keep this teacher window private.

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
cleared speaker prompts. Partner surprises, answers, teacher cues, the
next activity and notes stay in the teacher window. A missing or changed
clearance hides the presentation. Check the source and publish a reviewed
edition if necessary.

**Esc** in the presentation closes it. **N** opens the teacher’s private
note field. When the presenter and teacher share one display, the
presentation closes first.

## Capture now, rewrite later

Press **N**, type an anonymous observation and press **Command+Return**
on Mac or **Ctrl+Enter** on Ubuntu. The timer continues while you type.
Spaces and letters go into the note. Saving commits the note immediately
and returns focus to the previous control. Only confirmed notes survive
a crash. If saving fails, the text remains in the editor for another try.

In **Meeting and journal**, select a private note and choose **Rewrite
for next time…**. The new prompt starts blank. Remove names and identifying
details yourself. You can link checked Explorer resources to the private
note. Confirm your review, then choose **Queue for next time**. Cancel
leaves the original untouched. Only the new wording enters the course
queue. Adding it to a later draft still requires the usual clearance
before publication.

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
