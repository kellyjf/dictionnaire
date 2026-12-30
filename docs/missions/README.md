# Missions • Start here

**29 December 2026** · [Meetings and French Suite](suite.md).
The organizer's repository is `meetings`. The installed app still says
**Missions**. A mission is a conversational goal. See the
[personal practice proposal](suite.md#personal-practice-proposal) for
the distinction between Meetings and Meeting Prep.
For the new lesson planner open **Open Missions trial.command** in
`~/src/missions`. Its imported trial has independent data and offline
packs. Continue development of planning and meetings in that repository.
The instructions below describe the preserved dictionary prototype.
The remaining acceptance checks still apply.

**26 December 2026** · [Phase 1 inventory and recovery](import.md),
[Phase 2 dictionary relationships](relationships.md),
[Phases 3–5 planning, handouts and follow-up](lesson.md),
[Phase 6 connector workshop](workshop.md),
[Phase 7 conversations](conversations.md) and the
[Phase 8 meeting console](console.md) passed their
automated checks on disposable copies. The live library remains unmigrated.
The next review is an independent paper lesson with a facilitator.

**27 December 2026** · [Gate A printing and trial launchers](lesson.md).
English handouts now keep French practice phrases inside English directions.
Export a fresh two-sided cut stack for duplex printers. The original
single-sided print files still require one-sided printing. Choose
**Back to Missions** at the bottom left to leave a [conversation](conversations.md)
at any time. The Mac checks covered 84 PDF combinations. Physical printing
and the independent lesson remain open.

**Planning trial** · Open **Plan a lesson.command** in
`exports/missions-phase-8-20261227-172853/` on the Mac. This is a separate copy
with [journal migration 0005](import.md#update-a-phase-8-trial).
Earlier windows keep saving to their own copy. [Text and rights review](lesson.md#optional-text-and-rights-review)
is off by default. **Publish** creates a local edition directly.
The [lesson planner](lesson.md#build-a-lesson) groups speaking goals by
context and previews the timed activities. Select a resource in Explorer
to [preview suggested activities](lesson.md#suggested-activities) and add
one with the resource attached. [Workshop](workshop.md#build-two-clauses)
groups connector uses by 16 objectives. Build two clauses, then compare
forms and word orders in private. In Lesson, [choose resources
and preview an activity](lesson.md#choose-resources-and-preview-an-activity)
before publishing. [Find links](lesson.md#find-links)
opens related material beside your selection in Explorer or Lesson.
Use **Lesson → Student handout** to choose expressions, difficulties,
nuances and grammar points. Rehearsal is in **Private practice**. New lessons
include a welcome, free conversation with A2, B1 and B2 questions and a
closing with feedback and the next topic. For an earlier draft, choose
**Add host activities**. After publishing, schedule the meeting in
**Meeting and journal**. In **Handouts**, send everyone the **Participant**
PDF and keep the **Animator** packet private. The
[meeting console](console.md) opens meetings paused, previews an agenda
or shows past timings. Schedule accepts a typed date or calendar selection
and defaults to 10:00 AM with quarter-hour choices.

Design handoff, 26 December 2026. Baseline Dictionnaire 99d3f71. The review edition predates
implementation. This document records context. Follow the user's current instruction about when to
begin and which milestone to tackle.

## Open the right workspace

For dictionary integrations or the original prototype, open ~/src/dictionnaire in Codex.
Read AGENTS.md and PROJECT_CONTEXT.md first. Check git status and
the current revision. The repository and live source schemas take precedence over assumptions about
existing code in the design. Keep the main library safe. Check the actual status of background jobs
before considering a live migration. No live migration, paid batch, participant deployment, commit,
push or Denver sync is implied by the design materials.

This folder is the versioned specification. The companion PDFs are in `exports/` on the Mac and
Denver. On a new machine, copy `exports/Missions - session handoff.zip` and extract the three PDFs
to `exports/` for the illustrated edition. The design package excludes databases, histories,
credentials and repositories.

For the offline import, check for `~/src/openai/atlas_codex` on the Mac. Denver did not have that
Atlas database at handoff. Use a local fixture for development there. The finished application
should have no runtime dependency on the Atlas checkout.

## Reading order

1. [Teaching model and worked lesson](teaching.md) · handbook pp. 4–20.
2. [Desktop and participant screens](screens.md) · pp. 21–39 and 65–66. For the workshop see plates 17, 20 and 21 of `Missions - proposed screens.pdf`.
3. [Connector design](connectors.md) · refinements after the handbook, including `Missions - connector design study.pdf`. Use these refinements where the earlier plates differ.
4. [Data model and behavioral contracts](specification.md) · pp. 40–57. Validate proposed fields against the real schema before migrating.
5. [Milestones, tests and review decisions](implementation.md) · pp. 58–64. The handoff assumes the teaching plan is under review. Follow the user's latest scope.

The page references use the December 2026 edition of `Missions - planning handbook.pdf`. The screen
counts and people in the mockups are illustrative.

## What changed after the handbook

The aim is spontaneous production. Start with what someone wants to say. A student supplies one
meaningful word, builds short propositions and practises connecting them. Later remove support and
try the same skill in a new situation. Keep the speaker's original ideas available while exploring
alternatives.

- Keep semantic role, grammatical fit and conversational intent separate. Use color plus words for role, a labeled shape for the requested form, an arrow for the logical direction, and reading order for the actual utterance. Use size for readability. Do not rely on color alone.
- Keep blocked choices visible and inspectable by pointer, focus and touch. Answer “Why can’t I use this here?” and “What would I have to change?” Distinguish ready, convertible, incompatible with this frame, and unknown. Show preferences as advice. A well-formed sentence may still miss the mission.
- A drag preview should show the joint that fails. Offer to change the verb, let the learner conjugate, explain or cancel. Hide the answer on an unaided attempt. Preserve the original and support undo. A keyboard path must reach the same choices. Match reviewed examples before attempting general inflection.
- In “Si je peux partir, je réserverai”, moving the condition leaves *peux* unchanged. With *je* in both clauses, disable *à condition que* and suggest *à condition de pouvoir partir*. Switch to *tu réserveras* to practise *à condition que je puisse partir*. Check subject, tense, complement and order for each construction. Keep valid shared-subject forms such as *bien que* available.
- Compare near alternatives. Given “Il pleut” and “On prend la voiture”, donc draws a conclusion, alors presents a reaction, si bien que reports an outcome, and c’est pour ça que points back to an explanation. With a broken convertible roof, pourtant can make sense. Ask what the speaker assumes, emphasizes or intends. Explain other natural choices. Allow several good answers.
- Do not collapse fixed si bien que into productive si + adjective/adverb + que. Compare “Il pleuvait, si bien qu’on a fait demi-tour” with “Il pleuvait si fort qu’on a fait demi-tour”. Distributed constructions need an attachment point inside a proposition. Treat these as transformations when they change the original words.
- Keep logical contrasts explicit. “Si A, B” is sufficient in the exercise. “B seulement si A” makes A necessary. “B sauf si A” introduces an exception. Natural-language context can add implications. Avoid teaching every relation as logical entailment.
- Proposed activity, Deux propositions, trente histoires. Partners receive the same facts and different private intentions. Each makes a sentence. Listeners infer the intention, then roles rotate. Fade support from labels and shapes to plain text to speech. Score task completion separately from target production. Treat this as a proposed extension.

## Original Phase 1 acceptance brief

Start with Phase 1 only, task 01 on page 59. Use the project virtual environment and a disposable
SQLite target. Read Atlas output/atlas.sqlite3 in read-only mode and inspect the data/handouts and
data/conversation formats. Inspect actual keys and status values before writing migrations. Prefix
new learning tables with lm_ to avoid collisions with existing learners and attempts. Separate
teacher overrides and review status from imported records.

Use the two missions 15.1 and 15.4 and conditional uses use-0088 and use-0090 as traceable examples.
Preserve connector use IDs, order variants, slot restrictions, review status and independent example
approvals. Observed baseline was 241 uses, 46 approved uses, 195 pending uses and 246 pending
examples. Recount at import. Never publish pending content on the strength of a parent approval.

Demonstrate a no-write dry run, explicit application to a disposable target, exact replay with zero
changes, rollback of invalid required references, preservation of local edits, foreign key integrity
and unchanged legacy data. Use small test fixtures under src/tests/. Report counts, checks and
unresolved source mappings. Defer the GUI, hosted service and live data changes to subsequent work.

If the user explicitly wants to try the workshop first, use a separate fixture-only prototype for
the two conditional uses and the three-page design study. Keep it independent of the full importer
and any production library.

## Phase 1 verification

On the Mac, the 14 fixture tests and the full offline suite passed. The
disposable trial imported 241 connector uses, 246 examples and 57 missions.
All 93 pattern row references resolved. The English label lookup omits
62 distinct French context labels. All 180 pattern sentences have both
languages. No resource was cleared for distribution. See the
[test and recovery instructions](import.md) to repeat the trial.

## Phase 2 verification

All 294 offline tests passed on macOS, including 10 dictionary relationship
tests and 15 importer tests. On a disposable copy, upgrading to migration
0002 and repeating the import left all 4,365 imported rows unchanged.
The schema and contents of 109 existing storage tables matched the original
backup. Both SQLite checks passed.

The French and English desktop trials covered standard and 800 × 560 windows,
two links for *assister* across a restart, and navigation from rule 1253
back to Larousse §1 for *malgré*. All test links were removed. The local
`exports/missions-phase-2-*` package contains the migration log, comparison
and eight screenshots. Ubuntu still needs a desktop check.

## Phases 3–5 verification

All 307 offline tests passed, including 13 for the new workflow. The Mac
desktop trial used both languages at 1120 × 740 and 800 × 560. It moved
five minutes between activities, published the 90-minute agenda locally
and reopened a closed meeting. A new lesson received only the rewritten
follow-up. Test approvals were simulated on private copies.

The local `exports/missions-phase-5-*` package contains sample packets,
screenshots and a verification report. All 30 role, layout and language
combinations passed text, navigation and ordering checks on the sample.
Ubuntu and the independent facilitator exercise remain open.

## Phase 6 verification

Choose **Workshop** in Missions on the same trial. The controls travel
with each block. Tests cover editing a marked phrase, requesting a
hint without revealing the answer, and moving a half-finished edit.
On a disposable Atlas import, all 24 changes across three uses, two
verb examples and both orders were reversible. The 800 × 560 English
and French mouse and keyboard trials left the database unchanged during rehearsal.
For *à condition de*, checking and showing a completion now precede
the shared-subject confirmation. The [recorder](workshop.md#listen-to-your-whole-sentence)
supports replay, comparison and optional local French transcription.
Two installed Mac voices supplied 36 synthetic tests. Verified the
transcript review flow in both languages with synthetic audio in place
of the microphone. Check real input, output and screen reader separately.

## Phase 7 verification

The private speaker window covers 15.1, 15.4 and a full hotel. The
English and French trials at 800 × 560 followed a revised answer into
15.4, restored 15.1 and found an alternative at reception without
writing to the library. The tests also check every scripted exit,
the six-turn limit, independent outcome and help reporting, opt-in
draft recovery and removal of drafts when leaving a shared device.
With the block controls and recorder included, all 365 offline tests and all 58
Missions tests at 2× passed on macOS. The four local English and
French launchers passed offscreen startup checks.

## Phase 8 verification

On macOS all 376 offline tests and 69 Missions tests at 2× passed.
In a separate real-time trial the app exited abruptly after 17 seconds
on step 6. Reopening in French recovered 15 seconds, paused on step 6,
with the private note saved after the checkpoint. Both database checks
passed. An independent run compared presenter images before, during and
after private note entry with simulated separate displays.

Native 800 × 560 English and French checks covered keyboard control,
single-display privacy and guided and independent conversation attempts.
The demo uses simulated clearances on its own copy. Check a physical
extended display, Ubuntu, real audio and the independent paper lesson
before group use. Participant delivery remains a separate decision.
