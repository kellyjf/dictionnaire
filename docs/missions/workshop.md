# Phase 6 · Connector workshop

[Lesson planner](lesson.md) · [Teaching design](connectors.md) · [Acceptance criteria](implementation.md#61-0608--rehearse-and-teach)

## Open the workshop

Use the [disposable library copy](relationships.md#try-the-links-on-a-copy)
from Phases 3–5. A copy with migrations 0001–0004 is ready. Open it with
the project Python, replacing `$target` with that copy’s path.

```sh
.venv/bin/python src/gui.py --missions-copy "$target" --language en
```

Choose **Library → Missions → Workshop** or **Bibliothèque → Missions →
Atelier**. From Missions you can press Command+5 on a Mac or Ctrl+5 on
Ubuntu. You can start before creating a course. In **Explorer**, search for
a pilot use ID with pending material included and choose **Try in workshop**
to inspect that connector in the current exercise.

The footer identifies the Atlas use, construction and source review state.
This is a private teacher preview. The sentences are authored exercises.
A source approval applies only to the indicated Atlas use. Practising
grants no distribution rights and leaves the agenda, journal, approvals
and handouts unchanged.

## Try one change at a time

1. Start with *Si je peux partir, je réserverai.* Drag the orange condition
   across the blue result or choose **Swap order**. The connector moves with
   the condition. The arrow always points to the result. The controls
   on each block move with it, even during an edit.
2. Hover over or focus **à condition que**. Its square tab indicates the
   subjunctive. The round socket on *je peux partir* indicates the indicative.
   The current sentence stays below the board. Click the choice or drag it
   onto the board to try it. You can also choose **Change** on the navy block.
3. A red X marks a required correction. Edit the phrase in the marked block.
   Type *puisse* or *je puisse partir* and press Return or choose **Check**.
   For a clue, choose **Hints → Give me a hint**. **Show completion**
   previews an authored answer when one is available. The **?** on the
   navy block explains the requirements, shortcuts and source IDs.
   Asking for a hint, a completion or an explanation marks the exercise
   as assisted. Moving a block and trying an answer are unaided.
4. Compare *Je réserverai à condition que je puisse partir.* with the
   original ideas. The speaker on the blue block reads it with the dictionary’s local
   French voice. **peux → puisse** plays just the two forms. **Accept** keeps
   the proposed version if the condition still means what you intended.
   **Cancel** discards the preview.
5. **Undo** once to recover *Je réserverai si je peux partir.* Undo again to
   put the condition first. Undoing a change preserves the help indicator.
6. Try **à condition de**. Type *pouvoir partir* and choose **Check**,
   or use **Hints → Show completion** immediately. The preview asks
   whether the same person does both actions. Choose **Yes, accept** if
   so. Otherwise cancel and choose *si* or *à condition que*. Known
   different subjects still block an infinitive. Use the **My ideas** pencil on
   the orange block to change the result to *nous réserverons*
   and the condition to *je peux partir*. Inspect why this exercise needs
   an explicit subject with those two ideas.
7. Switch to **Avoir**. Compare *j’ai assez d’argent*, *j’aie assez d’argent*
   and *d’avoir assez d’argent*. Each exercise keeps its own current wording,
   help indicator and undo history in memory.

Use **My ideas** to enter original clauses or carry over the words you
just typed. Unrecognized wording stays ungraded. Advice and unknown wording
do not trigger a red X. **Keep ungraded** lets you retain a tentative connection for
discussion. Use Undo to recover earlier wording. Quit Dictionnaire to forget
the rehearsal. Keep any notes you need separately.

## Listen to your whole sentence

Choose **Record…** on the blue result block. If the condition needs
changing, you can try it aloud before seeing the answer. The gap stands
for the whole condition. After checking a phrase, the window shows the
full preview in the current order.

1. Choose **Record** (R) to start the default microphone. Allow access if
   your computer asks. Say the whole sentence and choose **Stop** (R).
   Recording stops after 12 seconds or when you switch applications.
2. **My voice** (M) replays your take. **Example** (E) plays the dictionary’s
   French voice. **Compare** (C) plays your take followed by the example.
   Hearing a hidden answer counts as help. Recording alone does not.
3. **Try again** replaces the take after a successful recording.
   Closing the window discards the audio. No recording is sent to the
   teacher, stored in a file or graded.

### Optional French transcription on this Mac

After recording, choose **Transcribe** (T). Read and edit what the Mac
heard. If the condition is still editable, **Use text** returns the
transcript to the block. Choose **Check** separately. You can say the
condition or the full example in its current order. Capitalization,
common punctuation and straight or curly apostrophes are allowed.
Check the spelling yourself, especially *j’ai* and *j’aie*.

In a small trial with two synthetic French voices, the recognizer matched
2 of 12 isolated verbs, 9 of 12 conditions and 8 of 12 full sentences.
Those numbers describe the test voices. They do not measure student
pronunciation or predict accuracy for a class.

The optional helper uses [Apple’s on-device dictation model](https://developer.apple.com/documentation/speech/dictationtranscriber)
for French (France). The application supplies audio only on request and
does not download models. After rebuilding the project environment on
macOS 26 with the macOS 26 SDK and Swift installed, build the helper from
the repository root and restart the app.

```sh
swiftc -target "$(uname -m)-apple-macos26.0" src/mission_dictation.swift -o .venv/bin/missions-dictate
```

If the French model is missing, check [Dictation languages in Keyboard settings](https://support.apple.com/guide/mac-help/use-dictation-mh40584/26/mac/26).
Recording and comparison work independently of the helper on Mac and Ubuntu.
You can also use system dictation directly in the editable condition field.

## Keyboard controls

| Action | macOS | Ubuntu |
| --- | --- | --- |
| Move the condition first or last | Option+↑ or ↓ | Alt+↑ or ↓ |
| Swap order | Command+Shift+S | Ctrl+Shift+S |
| Choose a connector in display order | Option+1, 2 or 3 | Alt+1, 2 or 3 |
| Select the editable phrase | Option+T | Alt+T |
| Check your edit | Return | Enter |
| Show a completion | Option+C | Alt+C |
| Accept a preview | Command+Return | Ctrl+Enter |
| Cancel the preview | Esc | Esc |
| Undo an accepted change | Command+Z | Ctrl+Z |
| Listen | Command+L | Ctrl+L |
| Open whole-sentence practice | Option+R | Alt+R |
| Explain the choice and show shortcuts | F1 | F1 |

Tab to a connector to inspect it, then press Space to choose it. The
same controls work when a form needs changing. On Mac keyboards with
media controls, use Fn+F1 for help.

## Scope and checks

The pure function `check_binding(use, variant, clauses)` in
`src/mission_binding.py` checks the imported slot order and returns a reason
and source IDs for each slot. The pilot covers *si* (use-0088) and
*à condition que* (use-0090) with con-004, plus *à condition de*
(use-0089) with con-008 when available. Rejected, retired and locally
overridden uses are excluded. Only the small authored phrase pairs can
be converted. The present condition and future result are the pattern
for this exercise. Other tense pairs exist. A typical preference gives
advice. Missing evidence calls for review. The learner judges the meaning.

No new migration, online service, automatic grade or paid API is involved.
Restart on the same trial to clear a rehearsal. For a missing use, check
the source and [import report](import.md) on a fresh disposable copy.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p 'test_mission*.py' -v
```
