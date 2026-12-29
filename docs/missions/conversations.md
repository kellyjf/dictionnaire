# Phase 7 · Conversations

[Open a disposable trial](relationships.md#try-the-links-on-a-copy) · [Travel lesson](lesson.md) · [Acceptance criteria](implementation.md#61-0608--rehearse-and-teach)

## Start a private rehearsal

In the trial, choose **Library → Missions**, then **Private practice → Rehearse a conversation**.
The shortcut inside Missions is Command+6 on macOS and Ctrl+6 on Ubuntu.
In Explorer, open mission 15.1 or 15.4 and choose **Rehearse privately**.
No new migration is needed.

The speaker window shows the goal, the current reply and your own turns.
The travel scenes combine imported Atlas goals and questions with local
practice choices. The hotel scene is a separate exercise from the handbook.
The teacher’s key, the partner’s private card and future replies stay off
the screen. This is a private desktop preview. There is no online delivery.

**Leave at any time** with **Back to Missions** at the bottom left, Esc,
Command+W on macOS or Ctrl+W on Ubuntu. This works during a turn and on
the final review. If there are unsaved changes, choose **Save** for a
private file, **Discard** to leave without saving or **Cancel** to stay.
You can leave without finishing the exchange or rating it.

1. Select an intention. Say your answer aloud and choose **I said it**.
   Typing your own words is optional. The program does not listen, record
   or grade free speech. Your chosen intention determines the next reply.
2. For help, check **Show openings**. Pick a starter and an ending. The
   sentence appears together. Use the speaker button to hear it with the
   dictionary’s local French voice. Switching between compatible openings
   keeps the ending. Confirm before clearing an incompatible choice.
3. Uncheck **Show openings** to practise speaking without a model. Help
   already seen still counts for that turn. The next turn starts unaided.
4. Select a previous response and choose **Change answer**. **Restore path**
   returns to the conversation before the edit. **Restart** also keeps the
   previous path available. The three starting scenes have separate drafts.

## Two walkthroughs

**15.1 · Making plans.** Choose *Je compte partir.*, then *En mai. Tu viens ?*
and *Non, je vais comparer les prix.* Ask your partner to repeat the plan
and the first step. Change the third answer and choose **Reconsider the
trip · 15.4**. Explain what is holding you back and what would make you
change your mind. Use **Restore path** to recover 15.1.

**At reception.** Report the noise and ask to change rooms. When the hotel
is full, ask about tomorrow, look for a quieter solution tonight or propose
something else. A response outside the scripted choices leads to free
conversation. A six-turn limit also leads to free conversation or restart.

## Keep results or discard the session

At the end, ask the partner whether the goal was met. Independently report
whether you used the target language. Leave either judgment open if you
prefer. **Keep this result** adds the two decisions and the highest level
of help to **Results**. It does not copy the sentence into the result.

**Save on this device** writes a private `.conversation.json` file with
all three scenes’ answers, drafts, earlier paths and results. Use only
on a personal device. The file contains readable text. **Open private
conversation** checks the file against the same version of the exercise.
On a shared device close the conversation and choose **Discard**.
Previously saved files remain until you delete them. Nothing is written
to the lesson, journal or study database.

Press **F1** for page help. Command on Mac or Ctrl on Ubuntu combines
with J to toggle openings, Return to continue, L to hear the current
reply, E to change an answer, Z to restore, S to save and O to open.

## Verify the pilot

Run the offline tests from the repository root.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover \
  -s src/tests -p 'test_mission*.py' -v
```

The tests validate the Atlas turn links, exercise destinations and exits,
compatible completions, private session files, free answers, help and
outcomes, both interface languages and cancellation when closing a trial.
