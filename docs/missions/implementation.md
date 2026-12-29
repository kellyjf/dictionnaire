# Build sequence and acceptance

[Missions design handoff](README.md)

## Build order and acceptance

### 58. The first working lesson

Build one small path through the system before broadening the catalog. The teacher should be able to
run the first pilot with the network disconnected.

> 01–02 Import and link → 03–04 Plan a lesson → 05 Print and teach.

**The demonstration**

On a disposable library copy, import the two Atlas missions and the selected uses. Review an
example, attach a vocabulary item, construct the agenda and print the participant pages. Record an
anonymous difficulty. Reopen and find it in the next lesson’s queue.

**What to postpone**

Do not require online accounts, automatic scoring, generated feedback or an entire catalog review
for this demonstration. Simulate assigned outcomes with labeled fixtures. The teacher keeps full
control over publishing.

**People and artifacts**

Give one facilitator the sample agenda, one speaker a starter sheet and one listener a complication.
Have them run the mission without instructions from the developer. Keep marked-up sheets and a list
of places where the teacher hesitated.

**Technical starting point**

Use src/ for modules and src/tests/ for tests. Start with a fixture database under a temporary
directory. Store original inputs in sources/, local databases in data/ and generated packets in
exports/. Document setup and recovery before the first commit.

> Gate A   •   Complete steps 01–05 on the following pages. Demonstrate the paper lesson and its private follow-up before connecting the participant service.

### 59. 01–02 · import and link

Start from a clean branch, a project virtual environment and a disposable database. Keep the live
library and the Atlas checkout read-only during development.

**01   /   Source inventory and migrations**

Create a small fixture with the actual identifiers for use-0088 and use-0090, both missions, a
pending example, two word senses and one grammar rule. Include a changed record and a malformed line
in separate test cases.

**Importer tasks**

Add a versioned lm_migration table with version# PK, digest and applied_at#. Check expected columns
before applying ordered scripts. Build the dry-run report, reviewed apply step and rollback tests.
Mirror selected Atlas fields. Resolve the auxiliary text inputs after the core tables.

**Acceptance**

A second import reports zero changes. A malformed required reference rolls back. A local override
survives an upstream change and becomes a conflict. No legacy card or grammar row changes.

**02   /   Dictionary relationships**

Use src/gui.py and src/sense_view.py for presentation. Put match and link queries in a separate
repository. Add the all-synonyms strip, direct badges, member-to-sense checkboxes and reviewed
difficulty-to-rule links. Preserve browser history.

**Acceptance**

With assister, changing senses moves the highlight without changing the union. Link two senses,
reorder the nuance members and reopen. A changed or ambiguous source must request review. A word
without matches displays no empty badge.

> Deliver   •   Migration log, small synthetic fixtures, import comparison report and desktop screenshots in English and French. No paid requests.

### 60. 03–05 · plan and print

Deliver the first teacher workflow. Every operation should also have a keyboard path. Keep UI
rendering separate from selection and publication logic.

**03   /   Explorer**

Implement find_resources(filters, pins) returning IDs, localized labels, reasons, statuses and a
total. Bind results to a sortable Qt table. Show a preview and source action. Cache by catalog
revision and invalidate after import or review.

**Test 03**

Selecting travel and condition returns the reviewed pair with an explanation. Filter to zero
results, go Back and recover the previous selection. The same resource reached by two paths appears
once.

**04   /   Course and lesson**

Implement save_draft(expected_revision, steps, selections) as one transaction. Check optimistic
version and show a conflict instead of overwriting. Reorder with keyboard or drag. Save the meeting
journal even when offline.

**Test 04**

Build the eight steps totaling 90 minutes. Move five minutes between them. Publish a revision. Edit
the draft and verify that the published agenda and a closed meeting stay unchanged.

**05   /   Handouts**

Build separate speaker, partner and teacher packets. Resolve references against a frozen revision.
Reuse the booklet sheet planner and image quality presets. Offer high, standard, compact and
subcompact. Never modify originals.

**Test 05**

Extract participant text and verify absence of private examples, answer keys and English when
suppressed. Test all ten valid combinations of layout and language. Check every internal link and
pile order.

> Gate A review   •   Have a facilitator find a mission, print it, run it and capture a difficulty using only the handbook. Record every point requiring developer help.

### 61. 06–08 · rehearse and teach

Add interactive practice only after the teacher can run a complete lesson from paper. Keep the pilot
set small enough to verify every branch.

**06   /   Connector workshop**

Implement check_binding(use, variant, clauses) as a pure function. Return a reason per slot, with
source IDs. Author the forms ai / aie and peux / puisse. Do not infer a general French conjugation
engine from these fixtures.

**Test 06**

Verify both con-004 orders. Reject indicative after the selected à condition que use. Offer a
reviewed replacement and undo it. Verify that an unknown verb remains ungraded. Test keyboard-only
movement.

**07   /   Conversational missions**

Build the finite branch graph, frame picker and completion picker. Store the active node and draft
separately from the published graph. Capture help level and task outcome independently.

**Test 07**

Complete 15.1 by describing a project. Change one answer, follow 15.4 and recover the original. At
the hotel, a full property must lead to an alternative. Ensure the partner script stays hidden.

**08   /   Meeting console**

Use a monotonic timer during activity. Persist elapsed time on pause, step change and every 15
seconds. Restore as paused. Write a private observation immediately. Promote a redacted copy only on
explicit action.

**Test 08**

Pause, quit, reopen and resume. Simulate a crash. Lose at most one timer checkpoint. Never lose a
confirmed observation. Check the projector output while the teacher edits a private note.

> Gate B   •   Run the session using a keyboard, a narrow window and a second display. A learner must be able to finish a guided and an unassisted attempt.

### 62. 09–10 · prepare and follow up

Introduce the hosted service with fictional participants before using any real group information.
Review privacy and hosting choices first.

**09   /   Participant delivery**

Implement the versioned packet and event contracts. Use a local mock transport first. Keep the
desktop database inaccessible from the web process. Create a separate release inventory with
recipient, digest, status and expiry.

**Test 09**

Invite participants A and B. A must never see B’s tasks or results. Redeem a token twice, revoke
access, retry a lost acknowledgement and replay an event cursor after a simulated network
interruption.

**10   /   Scheduling**

Implement next_prompts(person, meeting, now) and apply_result(event, now). Read configurable
defaults from the study settings. Keep group schedules separate from src/study.py personal cards.
Log the reason for each selected prompt.

**Test 10**

Use a frozen clock. Exercise the four-pass threshold, skips, interrupted streak, early answer, both
interval limits and duplicate delivery. Confirm a new context produces transfer evidence only for an
independent success.

**Pilot exit criteria**

A learner completes preparation at home. The teacher sees correct denominators and changes one
activity. Follow-up can revisit a previous difficulty without redistributing a private sentence. The
lesson still opens during a service outage.

> Gate C   •   Require sign-off on recipient access, privacy, deletion, restore, cost and the offline alternative before inviting a real group.

### 63. End-to-end acceptance script

Use a fresh profile and synthetic participants for each run. Record the release revision, input
snapshot and test clock with every result.

| Action | Expected evidence |
| --- | --- |
| 1   Import twice | The second dry run shows no additions. A pending example cannot appear in a participant packet until explicitly approved and cleared for distribution. |
| 2   Prepare | Eight assignments, two independent passes, three assisted passes, one retry and two unknown. Display 2 / 6 independent and suggest a five-minute adjustment. |
| 3   Deliver | Accept the change. The meeting remains 90 minutes. In 4-up cut order a 12-page packet starts with 1, 4, 7 and 10. The partner challenge never appears on the speaker sheet. |
| 4   Rehearse | With *je peux partir · je réserverai*, inspect the disabled *à condition que*. Switch to *je peux partir · tu réserveras*, select *si*, reorder the clauses and switch to *à condition que*. Confirm *puisse*. Undo restores *peux* and the previous bindings. A hint does not count as independent production. |
| 5   Capture | Save a private example, link its senses and queue only a revised prompt. Reopening restores the intended meeting. No private fields appear in public HTML or PDFs. |
| 6   Review | Four consecutive independent passes give 20 hours. At the due time one pass gives 25. A replay leaves 25 unchanged. Success with a new, known situation is marked separately. |
| 7   Recover | Restore a backup to a different directory. Check foreign keys, media references and counts. Open the old published lesson and compare its digest with the original. |

> Run on macOS and Ubuntu, in English and French, at 800 × 560 and a normal desktop size. Check participant layouts at 360 and 768 CSS pixels.

### 64. Decisions for the first review

Read the teaching pages before settling the implementation details. These choices have the largest
effect on the work that follows.

| Question | Proposed starting point |
| --- | --- |
| What is the first useful release? | A teacher can plan, print and run one lesson offline, then bring an observation into the next meeting. Use that demonstration to judge the value of the design. |
| How much guidance is right? | Start with one-word completions, then clauses and a connector. Offer an open response at every step. Keep an unassisted attempt available. |
| What should count as progress? | Distinguish recognizing a construction, producing it with support and using it independently in a new situation. Keep self-ratings visible as self-ratings. |
| What can leave the desktop? | Reviewed, distributable teaching prompts and assigned outcomes. Retain private notes and personal study data locally. Confirm the online hosting model separately. |
| What should the teacher control? | All changes to meeting order, time, released material and group follow-up. Recommendations remain suggestions. |
| What should remain configurable? | Learning thresholds, practice allocations, timing, English support, publication layout and print quality. Preserve defaults in personal settings outside Git. |

**How to annotate this draft**

Identify the page and name the action you expected. For a screen, mark what should be visible first,
what could be hidden and which information is missing. Use the build gates to indicate how soon a
change matters.

> Review edition   •   No classroom deployment, account creation, live import or application changes are part of this document.
