# Working on Dictionnaire

Read [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) at the start of a session.

Keep the standing preferences section of PROJECT_CONTEXT.md current when
the user gives or changes project preferences. Update the handoff in every
commit, including local commits. During precommit documentation review,
record new Dictionnaire preferences here and in the handoff. Update the
personal AGENTS.md with any new cross-project preferences.

Keep the dictionary focused on the selected word. Use Nuances as the
reference for resizable index and reading panes, and Voyelles for grouping
related controls. Keep toolbar actions available through menus, with
tooltips, visible shortcuts and a bottom status bar. Check narrow windows
in both interface languages.
Give dictionary example sentences their own speaker using the French
voice saved in Settings. Keep headword playback separate.
Separate non-pronominal and pronominal dictionary uses when present.
Label each tab with just the verb form and its sense count. Preserve
sense numbers and links. Use the matching example for playback and cards.
Let the user add expressions and edit any dictionary expression. Offer
an optional source link or written reference and show the expression
under each chosen word. Preserve the original when editing imported text.
Keep the `dictionnaire` command linked to the checkout through the root
`pyproject.toml`. Preserve direct launches with `python src/gui.py`.
Offer conjugation tables for dictionary verbs. Preload a bulk catalog
when available, cover the 1,000 most common verbs and load missing
tables on demand.

For Nuances, keep tags independent of the primary chapter. Show row and
group counts and copy active browser filters to the booklet dialog. In
the continuous TOC, indent groups under chapter headings and show all
members. Link every member in the dense alphabetical index to its group,
retaining distinct destinations when a word belongs to several groups.
Link reader chapter headers back to the exact TOC page listing the group.
Name the included collections on the cover and choose its illustration
from an exported group in those collections.
Default to a complete Nuances booklet. Offer a current-group handout
without cover, contents or index. Keep expression tables and comma-separated
collocations per member independently optional. Leave private sources out.

Before **every push to GitHub**, update PROJECT_CONTEXT.md and include the update
in the commits being pushed. Record the date, what changed, why, checks run,
and any remaining setup, migration or follow-up. Keep the current instructions
accurate and the history concise. Do not include credentials or private study data.
If the push is retried unchanged, reuse the same update.

Keep English support independent of sheet layout and print order.
Keep pages per sheet independent of cut-and-stack ordering. Support
consecutive 1-up, 2-up and 4-up readers with clickable headers and no cut marks.
Reader covers fill the entire first sheet. Start contents, each chapter
and the word index on fresh sheets without altering cut-and-stack order.
Use a consistent faint tint per chapter in TOC headings and page headers,
including continuation pages and filtered booklets.
Keep the Nuances definitions pane slightly wider than the index. Fit
word labels before shrinking them. Keep the Subcompact through High presets,
offer Maximum compression for smaller files and preserve original illustrations.

For Robert, verify ambiguous separators, superscript markers and italic
examples against the scan. Preserve OCR provenance and label generated
examples separately. Respect the pause recorded in PROJECT_CONTEXT.md.

Keep Missions connector controls on the movable blocks. Show a red X and
an editable phrase for a confirmed error. Offer hints and completions
separately on the block. Leave unknown wording ungraded.
Group connectors by the learner's objective. Offer starters, examples,
typing and dictation before the two-clause diagram. Keep the logical
direction when the order changes. Show grammatical fit in green and
required corrections in red, with text labels for both.
When clauses share a known subject, disable only the connectors that
need different subjects. Keep them visible and explain the infinitive
alternative. Preserve valid shared-subject subjunctives.
Let students record the whole sentence and compare it with the spoken
example. Keep recording opt-in and let them review a transcript before
checking the wording.

For Missions handouts with English enabled, print the instructions once
in English. Keep quoted words, examples and phrases to practise in French.
Keep the single-sided cut order available. In two-sided cut stacks pair
consecutive pages and reverse the columns on the back. Show the flip edge.
Keep a visible exit throughout Conversations, including the final review.

Keep the visual reader and its catalog in sync. Use a full-page illustrated
cover, linked bilingual chapter dividers, IPA, and one bookmark for each
language index. Preserve both full and compact readers.
Group body vocabulary around the diagrams. Repeat a visual entry when it
adds vocabulary or a distinct context, as in the shops section. Set text-only
words in compact lists.
Use portrait sheets for all visual dictionary printouts on Letter and A4.
Stack the two half pages vertically for 2-up printing.
Keep visual dictionary PDFs free of embedded audio. Include the cover,
contents and both indexes by default and let users omit them for handouts.

Consult docs/VOYELLES_HANDOFF.md for the trainer. Keep the sidebar and
recording controls in place during the user's trial. Show calibration timing
in the sidebar and guide each take through saving in the feedback bar.
Preserve the standalone `voyelles` command in activated environments. Offer
every PDF guide through Help and show the Git revision, commit time and UTC
offset in Help and Settings.

Keep USB backups independent of Denver sync. Include both default Voyelles
profiles, grammar history, Qt preferences, local media and reference PDFs.
Support separate database and file ZIPs. Preserve newer Denver study data
and generated examples when deploying code.

Keep dictionary combinations tied to their sense or lexeme. Show Robert
articles separately in the same tab and label Luna examples in purple.
Show synonyms and antonyms together above the definitions in distinct
colors. Keep Usage focused on PDF links and make rule comparison easy
to find from the dictionary and the marked source page. In the comparison
pane, use grammar OCR for search and show the marked PDF for reading.
Keep book contents and page browsing available without crowding the
comparison. Let the outline and the grammar PDF share the same space.
Support Mac Control-click and secondary click on grammar PDFs in both
the full browser and the comparison pane.
Denver sync includes reference artwork, manuals and the exercise pack
even with --skip-db. Leave personal practice profiles and preferences local.

For Missions, read docs/missions/README.md before starting a milestone.
Keep the Phase 8 prototype available on disposable copies. A mission is
a conversational goal. Use Meetings for the organizer's app in new
designs and Meeting Prep for learner practice. New planning, handout,
meeting and journal work belongs in the sibling `missions` checkout.
Use versioned offline packs for exchange. Snapshot selected wording in
lessons. Keep specialist practice in Connecteurs and Phonique, and shared
desktop and PDF components in the sibling French Suite repository.
Preserve the distinction between grammatical fit and communicative intent.
Keep unavailable connectors inspectable and explain which change would
make them usable. Preserve the original clauses during transformations.
Make lesson creation understandable on screen. Explain the controls on
hover and apply Explorer filters immediately. Suggest activities from
chosen contexts and missions. Reserve 5–10 minutes for discussion of a
useful spoken difficulty, nuance, grammar point and selected dictionary
expression. Avoid literary tenses such as the passé simple. Keep sample
topics out of the main filters. Save the chosen expressions, difficulties,
nuances and grammar points with the lesson for the participant handout.
Let teachers follow links from Explorer or Lesson without losing their
place or checked items. Attach only the link they choose.
In Explorer, show which activities can use the highlighted resource.
Let teachers add an activity with that resource already attached.
Guide resource selection from the selected activity. Distinguish required
items, optional examples and private cues. Let teachers preview a template
before adding it and both handouts for one draft activity before publishing.
Keep Edit activity compact. Put French and English side by side and give
extra space to the writing fields when the window grows.
Give each lesson a scripted welcome and closing for the host. Ask for
feedback and choose the next topic together. Include 30 minutes of free
conversation by default with topical questions at A2, B1 and B2.
Provide one participant handout suitable for emailing to everyone and
one private animator packet with live cues, scripts and keys. Keep
linked contents and omit the alphabetical index. Print each meeting's
date, time, duration and location on both covers. Edit the schedule in
Meeting and journal and keep the console separate.
Allow typing a date or choosing it from a calendar. Default new meetings
to 10:00 AM and offer quarter-hour start times.
Keep private notes visible and editable by activity. Default text and
rights review to off in Missions preferences. Only show review states,
the master checkbox and checklist when enabled. Give PDF
previews a contents pane, page controls, arrow keys, pinch and wheel zoom
and drag to pan. Hide print layout options at 1-up and default to two-sided
printing at 2-up and 4-up.
