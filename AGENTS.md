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

For Nuances, keep tags independent of the primary chapter. Show row and
group counts and copy active browser filters to the booklet dialog. In
the continuous TOC, indent groups under chapter headings and show all
members. Link every member in the dense alphabetical index to its group,
retaining distinct destinations when a word belongs to several groups.
Link reader chapter headers back to the exact TOC page listing the group.
Name the included collections on the cover and choose its illustration
from an exported group in those collections.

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
Let students record the whole sentence and compare it with the spoken
example. Keep recording opt-in and let them review a transcript before
checking the wording.

Keep the visual reader and its catalog in sync. Use a full-page illustrated
cover, linked bilingual chapter dividers, IPA, and one bookmark for each
language index. Preserve both full and compact readers.
Group body vocabulary around the diagrams. Repeat a visual entry when it
adds vocabulary or a distinct context, as in the shops section. Set text-only
words in compact lists.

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
Preserve the distinction between grammatical fit and communicative intent.
Keep unavailable connectors inspectable and explain which change would
make them usable. Preserve the original clauses during transformations.
