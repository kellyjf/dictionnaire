# Data model and behavior

[Missions design handoff](README.md)

## Library and data design

### 40. Preserve the library boundary

Keep lesson planning usable on a laptop with no network. Add a separate, optional delivery service
for participants who prepare at home.

> Teacher’s SQLite library → reviewed release → participant. Only assigned results return to the teacher.

**Local authority**

The PyQt5 desktop owns source material, teacher edits, course plans and private notes. Use the
consolidated SQLite library with additive migrations. Keep application settings and recent
selections in their existing local stores.

**Publication boundary**

The desktop pushes a reviewed snapshot over HTTPS. The service stores only the assigned content,
group membership and submitted outcomes. The desktop retrieves outcomes by cursor. No inbound access
to the teacher’s computer is needed.

**Desktop units**

Keep the proposed importer, repository queries, teaching rules, publication builder and PyQt views
separate. Pass IDs and immutable display values between them. Use one SQLite connection per worker
and return results to the GUI thread through signals.

**Ordering and recovery**

Serialize writes. A publish failure leaves a recoverable local draft. Store the last acknowledged
release ID with its digest and reconcile it with the service before retrying.

> Proposed deployment   •   One private teaching group, an invitation-only mobile site and a single service process. Hosting and release require a separate decision.

### 41. Inventory the sources

Checked against the local Atlas working copy. Use these counts as a reference snapshot. Future
imports can grow.

| Input | Observed inventory and use |
| --- | --- |
| output/atlas.sqlite3 | 16 families, 94 teaching contexts, 29 constructions, 230 senses and 241 connector uses. Read the normalized tables. Use atlas_usage for comparison. |
| Restrictions | 135 rows. 27 required, 51 typical and 57 inapplicable. A missing restriction is unknown. Inapplicable mood does not remove the complement requirement. |
| Review state | 46 approved uses and 195 pending. All 246 example sentences need review. Preserve independent status on every imported object. |
| data/handouts | 57 missions in 13 conversational contexts, with 57 reference exchanges and 57 variations. Join on the full page.quadrant identifier as text. |
| Starter material | 31 starter functions. The separate starter-sets file contains 25 stems and 100 goals. Avoid assuming that equal display words make these lists equivalent. |
| data/conversation | 18 pattern sets with 180 bilingual examples. Keep the mission row reference separate from the mission ID. |
| Additional material | Inventory the five-meeting, five-turns and conversation-exercises JSON files as candidate activities. Review overlaps before converting them to shared templates. |

> Source root   •   ~/src/openai/atlas_codex. Keep a relative source name, version digest and stable source key for every import. The deployed app must work without that checkout.

### 42. Import without losing edits

The import is repeatable. Read source files in place, compare in staging and report proposed changes
before changing a copy of the library.

| Step | Required behavior |
| --- | --- |
| 1   Inspect | Open Atlas read-only. Check required columns, primary keys and references. Calculate a digest over ordered source records and named text inputs. Abort on missing mandatory inputs. |
| 2   Parse | Skip blank lines and comment headers. Interpret @ as a section header only in declared formats. Parse vertical bars without stripping empty trailing fields. Preserve raw accents, ^ and ~ markers. |
| 3   Resolve | Join mission 15.1 to page group 15, both dialogs and its English goal. A row such as 15.1.3 retains the final component. Quarantine ambiguous links with filename and line number. |
| 4   Compare | Use source name and stable ID. An exact replay yields zero changes. Compare the prior digest and the new content. A changed source invalidates local approval until reviewed. |
| 5   Apply | Take a tested backup. Use one foreign-key-enabled transaction on the target copy. Upsert parents before children. Retire missing records only for a declared complete source. Preserve teacher additions. |
| 6   Verify | Run foreign_key_check and quick_check. Compare staged and applied counts by type. Any integrity failure rolls back the batch. Record rejected rows outside the transaction in a local report. |

> Proposed command   •   python src/import_atlas.py --source PATH --db COPY --dry-run. Require --apply to write. Print added, changed, unchanged, conflicted and retired counts.

### 43. Read the connector graph

Mirror the selected Atlas tables under the prefix lm_atlas_. Keep their source key types, column
names and composite keys. Rebuild the usage view locally.

> Each arrow is one-to-many. Family → sense → use. Construction → context → use. Construction → slot → order positions. Use → example → segments. Use → restrictions on particular slots.

**A real path through the graph**

Conditional si is use-0088, sense sen-0084, family fam-007, construction con-004 and context ctx-use-0088. Its slot s requires the indicative. A lesson points to the use, even if another use has
the same spelling.

**Preserve the teaching detail**

Import family, context, sense, construction, slot, slot_order, use, restriction, example,
example_segment, translation, annotation, channel and tag. Store source JSON locally. Never send it
wholesale to a participant.

> The conceptual grouping “condition” is a teaching choice. Map it to reviewed uses explicitly. Do not classify a use by searching for si in the example.

### 44. Data dictionary · shared resources

Use lm_ for proposed tables. Existing tables remain unprefixed. The notation on the next pages
specifies the minimum fields for each migration.

| Notation or table | Fields and invariants |
| --- | --- |
| Conventions | id is a text UUID primary key except for mirrored sources. A suffix _id references the named parent. Other fields are required text unless marked ? optional, # integer, * real, JSON or flag 0/1. |
| lm_import | id, source, digest, imported_at#, counts_json. Unique (source, digest). UTC epoch seconds for timestamps. Store one row per successful source snapshot. |
| lm_resource | id, kind, origin, source_key, label_fr, label_en?, digest, state, release_ok flag, retired flag. Unique (kind, origin, source_key). State is pending, approved or rejected. Index (kind, state, retired). |
| lm_override | resource_id PK, base_digest, edits_json, reviewer?, checked_at#?. Keep the source separate. If the base changed, retain edits as a conflict and block publication. |
| lm_edge | from_id, relation, to_id, weight#, reason, state. Both ends reference resource. PK (from_id, relation, to_id). Index the reverse pair. Weight 1–3 is teacher-controlled. |
| lm_target | id, resource_id, skill, criterion, situation_id?. Skill is recognition, recall, production, form or pronunciation. Record transfer as evidence across situations. |
| lm_level | resource_id, scheme, value, evidence. PK (resource_id, scheme). Preserve CECR and Atlas priority as distinct schemes. An absent row means unknown. |

> Use resources for catalog references. Use typed tables for mutable activity and learner records. A resolver must verify every external source key before preview and publish.

### 45. Data dictionary · missions

Each mission belongs to a conversational context. Link situations and missions in both directions
through a relationship with a stated reason.

| Proposed object | Fields and relationships |
| --- | --- |
| Resource kinds | theme, situation, conversation_context, function, semantic_goal, use, example, starter, pattern, mission, activity, sense, expression, collocation, rule, visual, nuance, difficulty. Constrain both ends of each relation. |
| lm_mission | resource_id PK, context_id to resource, goal_fr, goal_en?, finish. One context has many missions. Source keys such as 15.4 remain strings. |
| lm_turn | mission_id, branch, position#, speaker, prompt_fr, prompt_en?, next_json. PK (mission_id, branch, position). Branches share opening 1. Validate every destination and require an exit. |
| lm_frame | resource_id PK, stem_fr, stem_en?, slot_kind, max_tokens#?. One row per starter or pattern. Preserve a separate function link when a stem has multiple purposes. |
| lm_ending | frame_id, position#, text_fr, text_en?, form, marker_json. PK (frame_id, position). Store emphasis offsets against the original text. A learner draft never becomes an ending automatically. |
| lm_activity | resource_id PK, minutes#, min_people#, max_people#?, roles_json, materials_json, steps_json, finish. Validate positive duration and a feasible range. |
| N to N via lm_edge | theme → situation, situation → mission or vocabulary, mission → function, function → goal or frame, goal → use, use → rule, activity → target resource. Reject unknown pairs. Add reverse queries without duplicate edges. |

> Use distinct relationships such as takes_place_in, practises and illustrated_by. The same situation can support a complaint, a request and an explanation.

### 46. Connect existing references

Use source-specific adapters. Each returns a display label, a preview, a stable lookup and an action
to open the original reference.

| Existing source | Resolution and editing contract |
| --- | --- |
| lexemes / sens | Resolve by sens.id and verify lemma, category and definition digest after a reload. Query relations_lexicales by sens_id and synonym type. Group equal labels while retaining every contributing sense. |
| groupes / mots | lm_sense_nuance(sense_id#, group_id#, member_key, evidence) uses the first three fields as PK. Reference sens.id and groupes.id. Verify member_key against mots.cle within that group after each edit. |
| outline / rules | lm_difficulty_rule(book, heading, section#, excerpt_digest, rule_id#, state) uses all but state as PK. Reference rules.id. Use 0 for an unnumbered entry. Re-resolve against outline before opening. Require a unique match. |
| Expressions and examples | Keep expressions.id distinct from collocations.id and collocations_robert.id. Retain the sense link where present. Display generated example provenance and avoid silently substituting it for printed material. |
| Visual vocabulary | Resolve images_visuelles.id and mots_visuels.position against a stored term and image fingerprint. Apply editions_visuelles overrides. If a term moved, require an unambiguous match before relinking. |
| Review example | Look up malgré, inspect the numbered entry about malgré que and compare rule 1253. It records a disputed usage. Show the source wording and require a teacher to approve the precise relationship. |

> Normalize Unicode to NFC, case and typographic apostrophes for comparison. Keep accents. A changed fingerprint suspends a link for review. Never select the first ambiguous result.

### 47. Data dictionary · course and meeting

A lesson is reusable. Publish a frozen revision for each meeting. Store the actual timing and
observations on that occurrence.

> Lesson → frozen revision → meeting. One lesson can have many revisions, each with many meetings.

| Proposed table | Required fields |
| --- | --- |
| lm_course / lm_lesson | course(id, title, zone) uses an IANA time zone. lesson(id, theme_id, title, minutes#) has a positive target duration. Themes use resource IDs. |
| lm_plan | course_id, position#, lesson_id. PK (course_id, position). Allow the same lesson at multiple positions. Reorder in one transaction. |
| lm_revision | id, lesson_id, number#, status, version#, digest, packet_json. Unique (lesson_id, number). At most one draft per lesson. A published revision is immutable. |
| lm_step | revision_id, position#, activity_id, minutes#, prompt, notes?. PK (revision_id, position). Positive minutes. Exclude private notes from public packets. |
| lm_selection | revision_id, position#, resource_id, role, rank#. Reference step by the first pair. PK first four. Order by rank then resource_id. Roles include prompt, partner, key and reference. |
| lm_objective | revision_id, target_id, required flag. PK pair. One target can be revisited across many lessons. |

> The draft uses normalized rows. Generate packet_json and digest at publication. Freeze all child rows at that point. New edits copy to a new draft.

### 48. Data dictionary · evidence

Existing grammar tables already use learners and attempts. Keep new group work separate and link to
personal study only by explicit action.

| Proposed table | Fields and checks |
| --- | --- |
| lm_meeting | id, course_id, revision_id, starts_at#, state, position#, remaining_sec#. States scheduled, running, paused, closed. Index (course_id, starts_at). Store actual step times in lm_run(meeting_id, position#, seconds#, status), PK pair. |
| lm_note | id, meeting_id, target_id?, private_text, public_prompt?, status. Require explicit selection of a public prompt. Use lm_note_link(note_id, resource_id) with PK pair. |
| lm_person / lm_member | person(id, alias). member(course_id, person_id, active flag), PK pair. Local alias is optional in public delivery. Retire membership independently of records required for other groups. |
| lm_assignment | id, meeting_id, person_id, target_id, phase, due_at#?, digest, state. Phase prep or follow_up. Unique (meeting_id, person_id, target_id, phase). Only active members may receive new work. |
| lm_attempt | id, assignment_id, situation_id?, outcome, aid, judge, elapsed_ms#?, occurred_at#, received_at#, shared_text?. Outcome pass, retry or skip. Judge self, teacher or key. Index (assignment_id, received_at, id). |
| lm_item | id, person_id, target_id, prompt_key, phase, streak#, hours*, due_at#?, suspended flag. Unique (person_id, target_id, prompt_key). Index (person_id, suspended, due_at). |
| lm_review | attempt_id PK, item_id, before_json, after_json. At most one scheduling effect per attempt. Apply and log together. Retain the evidence even if a schedule is reset. |

> Default foreign-key action is RESTRICT. Delete draft children in one explicit transaction. Never cascade deletion from a catalog refresh into learning records.

## Behavioral contracts

### 49. Recommend a manageable set

Start with explicit teaching relationships. Give a reason for each result so a teacher can correct
the connection rather than guessing how a score was calculated.

| Operation | Proposed deterministic rule |
| --- | --- |
| Filter | Start from the selected situation, mission and target. Exclude retired and rejected resources. Allow pending items in a distinctly marked teacher preview only. |
| Traverse | Follow approved edges in either direction up to three hops. Keep a visited set per path. Skip cycles. Reverse traversal keeps the original reason visible. |
| Rank | For each candidate take the strongest path. Score = sum of edge weights minus 3 per extra hop. Add 2 for an unpractised required target and 1 for a reviewed carry-over. Show both bonuses. |
| Select | Keep pinned items first, then sort by descending score, French display key and stable ID. Initial shortlist per type is five. Show all results on request. Warn if a pin no longer resolves. |
| Explain | A direct weight-3 match plus a coverage gap scores 5. Two weight-3 edges without bonuses score 3. Show each path and allow a teacher to replace a suggested item. |
| Fallback | If no reviewed match exists, offer a broader search or a new local relationship. Search never manufactures evidence. Only explicit selection changes the lesson. |

> A rank orders a short list. It is never a judgment about a learner. Log a teacher’s choice without silently changing global weights.

### 50. Match connector slots

The tile carries two independent facts. Its role describes the logic. Its socket describes the
grammatical form that can fill the position.

> Main clause (m) **Tu réserveras** → connector (c) **à condition que** → dependent clause (s) **je puisse partir**.

| Decision | Behavior |
| --- | --- |
| Look up the use | Resolve the exact use. Read its construction slots, valid order variants and restrictions. Keep connector c attached to dependent slot s. con-004 allows m c s or c s m. |
| Check complement | Reject a known wrong slot type. Mood marked inapplicable still requires the correct noun or infinitive. A required mismatch blocks this exercise choice. Typical creates a hint. |
| Check meaning | Match role and intended subject using reviewed frames. For the pilot condition use si + present and future result. Label this as the exercise pattern. Other legitimate tense pairs exist. |
| Transform | Offer only reviewed form pairs. Keep the original clause, preview the replacement and ask for acceptance. Unknown inflection goes to manual review. Never rewrite free text silently. |

**A subject check**

Compare Je travaille pour partir with Je travaille pour que tu puisses partir. In this exercise the
first frame shares its subject. The second names a new subject. When both subjects are known
to be the same, disable *pour que* and suggest *pour* with the infinitive. Apply this check
only to paired constructions. Where the subject is uncertain, keep the learner’s words ungraded.

> Return one of compatible, needs_change, blocked, advisory or unknown, plus the slot, reason and optional replacement or alternative connector. A more serious mismatch always takes precedence.

### 51. Personal clauses and conversation

Separate what the student wrote from the role it plays in a particular sentence. A saved draft can
be rearranged without losing its original words.

| Contract | State and transitions |
| --- | --- |
| Proposition | Local draft {id, surface, subject, verb, form, origin}. Unknown attributes are null. Keep the original text. Offer a new version when a transformation is accepted. |
| Connection | {use_id, variant, bindings}. Bind slot IDs to proposition IDs. An order change selects another Atlas variant without swapping the logic. Undo restores the entire previous binding. |
| Guided mission | Load the assigned situation and goal. Filter frames by the active function and compatible endings by the selected frame. Recompute after each choice. Require confirmation to discard an incompatible draft. |
| Example branch | Reception → report noise → request a change → no room tonight → ask for tomorrow or request a quieter solution. End with partner confirmation or an unresolved outcome. |
| Free response | Offer “say it myself” at every turn. Unknown text receives no automatic fail. A learner can rate the attempt or leave it unjudged. A partner confirms task completion independently. |
| Exit and return | Keep unfinished text in memory for the current session. On closing, offer an explicit local save on a personal device. On shared devices discard drafts at sign-out. Never submit text by default. |

> An authored branch graph must have a reachable finish. Reject missing destinations. After six guided turns offer a free exchange or restart, preserving evidence already submitted.

### 52. From repetition to retention

Follow the existing personal study defaults. The group model adds evidence about assistance and
context while keeping its own schedule.

> Learning → four independent passes → active at 20 hours → success at due time → 25 hours.

| Event | Effect on the production item |
| --- | --- |
| New batch | Admit up to 10 new items. Cycle through the batch before repeating an item. End a session at the learner’s request and preserve the streak. |
| Learning | An independent pass adds one. Retry resets to zero. Assisted success gives practice and resets the independent streak. A skip changes nothing. Four consecutive passes graduate the item. |
| Active and due | Start at 20 hours. An independent pass multiplies by 1.25. Retry or assisted recall multiplies by 0.75. Clamp to 20–2,000 hours. Compute due_at from the accepted review time. |
| Examples | 20 → 25 → 31.25 hours after two successes. A retry then gives 23.4375 hours. Keep precision until display. Early practice is evidence only and does not move the due date. |

**How to reuse earlier work**

A teacher can link an existing personal card to a target by copying an approved prompt. Keep the
owner’s schedule and review history private. A second participant begins with a new schedule.

> Validate positive batch and streak sizes, 0 < decrease < 100, increase > 0 and minimum ≤ initial ≤ maximum. Keep all thresholds adjustable. Use a fixed clock in tests.

### 53. Balance the practice queue

A learner preparing for a meeting still needs due reviews. The first version uses a visible
allocation with adjustable priorities.

| 10-prompt example | Selection inside each category |
| --- | --- |
| 4   Upcoming | Pick unfinished required objectives for the next scheduled meeting within seven days. Earliest meeting first, then step order. Exclude completed assignments. |
| 3   Due | Oldest due item first. Do not displace an overdue item already chosen for preparation. Count a duplicate once and refill its second slot. |
| 2   Remediation | Select latest independent retries or assisted answers without a later independent pass. Prefer repeated misses. Keep the same target and vary the prompt. |
| 1   Coverage | Choose the least recently practiced planned objective, with never-seen first. Prefer a situation different from the previous attempt. |

**When a category is empty**

Refill from overdue, then upcoming, remediation and coverage. Break ties by stable ID. Exclude
suspended items. Stop early rather than inventing tasks. A ten-prompt session is distinct from the
ten-item learning batch.

**Interpret the evidence**

Recognition, recall and production retain separate targets. Record optional response time for
comparison within a task. Pronunciation feedback stays with an explicitly chosen pronunciation
exercise. Infer no global CECR level from these responses.

> Deduplicate by person, target and prompt. When an active item is due, exactly one accepted response may update its schedule, even if it met several selection criteria.

### 54. Calculate group readiness

Summaries describe a particular task at a particular moment. Let the teacher inspect how the
numerator and denominator were obtained.

| Measure | Definition for one meeting and target |
| --- | --- |
| Invited | Count distinct people assigned the task at release. Show withdrawn assignments separately and exclude them from the active denominator. |
| Responded | Use the latest non-skipped attempt per active participant, ordered by server receipt and then ID. Keep the historical attempts. A skipped-only participant has no evidence. |
| Independent | Count passes with aid = none. Show the judgment source. A revealed answer cannot be scored as independent. Show assisted passes and retries separately. |
| Transfer | Require a prior independent success in a known situation and a later independent success with the same target in a different known situation. Label self-reported evidence. |
| Recommendation | If responses ≥ 4 and independent / responses < 0.5, suggest five extra minutes. Without enough responses show “insufficient evidence”. Do not change the schedule until the teacher accepts. |

**Worked calculation**

Eight active assignments. Two independent, three assisted and one retry yield six responses. Two are
unknown. The ratio is 2 / 6. Offer the change. At 3 / 6 the threshold is no longer crossed.

> In the coverage matrix, keep planned, delivered, demonstrated and transferred as distinct flags. Show the strongest evidence and let the teacher open its underlying records.

### 55. Publish the minimum needed

Proposed service contract for a later phase. The offline pilot uses the same packet format with
synthetic recipients and a local test transport.

| Operation | Request, response and failure handling |
| --- | --- |
| PUT /v1/releases/{id} | Teacher sends schema_version, revision, digest, reviewed prompts, permitted media and pseudonymous assignment IDs. Return 201 on creation, 200 on identical replay and 409 if the same ID has a different body. |
| POST /v1/invitations | Teacher selects one recipient and release. Return an opaque, one-use invitation valid for 72 hours. Redeem via POST /v1/session. Rotate the session after redemption. Permit revocation and reissue. |
| GET /v1/me/tasks | Return only the signed-in person’s released tasks, due times and completed status. Never expose a group roster, correction key or other role’s private prompt. |
| POST /v1/attempts | Submit event UUID, assignment, digest, aid, judge, result, elapsed_ms and optional consented text. Validate membership and version. Return receipt sequence. Reject altered replays with 409. |
| GET /v1/events?after=N | Teacher-only ordered pages of up to 100 events plus next cursor. Apply attempts and the cursor in one local transaction. On failure reuse the prior cursor. Duplicate event IDs must be harmless. |
| DELETE /v1/session | Invalidate the current session and clear local drafts on a shared device. Use 401 for expired sessions, 403 for wrong roles, 404 for inaccessible objects and 422 for malformed payloads. |

> HTTPS only. Use maintained session and CSRF libraries, secure HttpOnly cookies and server-side ownership checks on every request. Keep teacher credentials in the OS keyring.

### 56. Keep private material private

Preview exactly what a participant will receive. A checklist should catch the most consequential
mistakes before any release.

| Boundary | Rule and recovery |
| --- | --- |
| Allowed content | Build from an allowlist of approved prompt fields. Validate release rights for each text and image independently of linguistic review. Offer original teacher prompts when a reference may not be distributed. |
| Teacher-only material | Keep books, source scans, private notes, APIs, internal source paths, answer keys and study history out of participant packets. Generate partner sheets separately. Inspect extracted PDF text and attachments. |
| Learner control | Explain outcome reporting before participation. Send only the result by default. Never record audio automatically. Support withdrawal, review of saved work and deletion of identifiable submissions. |
| Service storage | Use a separate server data store. Keep publication, membership, receipt and access records under scoped IDs. Expire unredeemed invitations. Proposed retention is 90 days after course end, subject to teacher review before launch. |
| Offline failure | A failed submission remains visibly unsent in the current session. Retry with the same ID. Offer to copy the learner’s own answer before closing. A revoked or obsolete release needs a fresh assignment. |
| Recovery | Back up the local library, media, preferences and histories without credentials. Test restore to an isolated copy. Keep service backups separate. Apply deletions after restore before reopening access. |

> No online rollout until access tests, retention, deletion, rights review and a real restore rehearsal pass. The full desktop workflow must still run offline.

### 57. Print a packet that works on paper

Use the existing booklet conventions. Generate the logical pages first, then impose those pages on
physical sheets.

> For 12 logical pages, print 1, 4, 7, 10 on sheet one. Then 2, 5, 8, 11. Then 3, 6, 9, 12.

| Mode | Behavior |
| --- | --- |
| Consecutive reader | 1, 2 or 4 per sheet. Full-sheet cover. Start the contents, each chapter and the index on fresh sheets. No cut marks. Rebuild links to the destination sheet and rectangle. |
| Cut and stack | 2 or 4 per sheet, single-sided. For N pages and K slots, depth D = ceil(N / K). Sheet i, slot j gets page i + jD, i starting at 1 and j at 0. Leave excess slots blank. Mark cuts and supply pile order. |
| English | Independent checkbox. Initialize from interface language and remember an explicit choice per export type. Suppress English headings, hints and answers on French-only participant sheets. Reflow before imposition. |

**Artwork and navigation**

Use an included illustration and the selected collections on the cover. Keep chapter tints and
nested bookmarks. A dense alphabetical index should lead to every occurrence. Include a link from
each reader header to its exact contents listing.

> Test 12 pages on three 4-up sheets. Read down each pile, then stack in row-major slot order. Also test 13 pages, 2-up, oversized labels, French accents and empty selections.
