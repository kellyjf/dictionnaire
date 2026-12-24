# Voyelles | Project handoff · 2026-12-24

Voyelles is a French pronunciation trainer for learners who can read a word
but struggle to distinguish or produce its sounds. The central loop is to
hear a target, try it, replay both recordings, interpret a visual cue and
try again. The [user manual](../exports/voyelles_user_manual.pdf) starts
with an illustrated lesson. The [practice reference](vowel_lab.md) details
each activity. Help opens both PDFs and the installation guide in
[the standalone distribution](../exports/voyelles.zip).

## How the project evolved

1. **Close vowels.** The initial question was whether a learner could get
   useful guidance on contrasts like tu/tout and pré/prêt. An LPC tracker
   estimates the first two formants from stable voiced sound. F1 relates to
   openness and F2 to tongue position and rounding. The chart gives a direction
   to experiment with. Speaker anatomy, pitch and microphone quality affect
   the measurement. A match cannot establish native pronunciation.
2. **Personal references.** Adjustable male and pink female guides and personal
   targets can be shown independently. Three or five attempts reduce the effect
   of a poor sample. Recalibration and playback let learners question their own
   baseline. Carrier words help when synthesis reads a vowel as a letter name.
3. **Practice and recovery.** Separating Practice, Calibration and Progress made
   the growing feature set easier to navigate. Device selection, a level meter,
   replay, unstable-reading hints and skipping address failures during drills.
   Live targets, steady holds, glide feedback, articulation diagrams and
   vowel trails help connect a visible result with a physical adjustment.
4. **Adaptive listening.** Listening and speaking have separate confusion
   matrices. Guided workouts revisit weak contrasts. Minimal pairs use a
   portable vocabulary pack and spaced review after 1, 3, 7, 14 and 30 days.
   A miss returns a word to the review pool. Compare nasal vowels by ear.
5. **Beyond vowels.** Pitch and rhythm introduce sentence shadowing, looping
   and slow playback. Voicing, stop aspiration, fricative spectra and French R
   add consonant practice. Liaison, schwa and reductions connect isolated
   sounds to conversational speech. Treat visual comparisons as clues.
   Recorded production and scored identification are different tasks.
6. **Daily routine.** A timed plan brings six activities together. Time limits
   are advisory so a recording can finish. Only completed activities contribute
   time. The weekly view separates time spent from scored answers.

## Architecture and data ownership

- In the repository use `.venv/bin/python src/vowel_lab.py` for the dictionary
  voice adapter, or `.venv/bin/python src/voyelles` for the independent app.
  Install the standalone shortcut once per environment with
  `.venv/bin/python -m pip install -e ./src/voyelles` (use `./voyelles` in the ZIP).
  The activated environment then provides `voyelles` from any folder.
  Both use the same PyQt5 and NumPy implementation. Keep dictionary imports
  out of the standalone package. No API key or paid calls are needed.
- In `src/voyelles/`, `__main__.py` validates profile paths. `lab.py` owns
  the main UI, chart, acoustic analysis and recording lifecycle.
  `appearance.py` provides the shared styling, icons and responsive controls.
  `devices.py` and `system_voice.py` handle hardware and system speech.
  Voice availability and whether speech can be rendered to a waveform vary by OS.
- `workout.py`, `progress.py`, `routine.py` and `listening.py` handle planning
  and history. `pack.py` browses exercises. `articulation.py` and `nasal.py`
  provide vowel practice aids. `rhythm.py` uses `shadowing.py` for processing.
  Consonant work lives in `voicing.py`, `aspiration.py`, `fricatives.py` and
  `french_r.py`. See `connected.py` and `reductions.py` for phrase material.
- Settings shows the active SQLite profile. The adapter uses `data/vowel_lab.db`.
  Standalone uses the user's Qt data directory unless given `--profile`.
  For continuity close both apps and pass `--profile data/vowel_lab.db`
  from the repository. Back up the closed file before upgrades. Calibration
  includes unencrypted audio. Never distribute the profile. If history seems
  empty, check the path before recalibrating.
- `src/build_pronunciation_pack.py` reads the dictionary read-only and
  builds `data/pronunciation_pack.db`. Replace that pack independently.
  Generated pairs need linguistic review. Built-in activities survive a missing pack.

## Reproduce and verify

Run from the project root with the project environment. PDF generation uses
ReportLab, PyMuPDF and Arial/Georgia on macOS or DejaVu on Ubuntu. The
full build uses the existing vocabulary pack. Use `--manuals-only` to
refresh just the PDFs without the pack.

```sh
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -B -m unittest discover -s src/tests -p 'test_vowel*.py'
.venv/bin/python src/build_voyelles_guide.py
```

The build writes three PDFs and a ZIP containing the Python package, requirements,
version stamp, guides and exercise pack. Keep these generated files in exports.
Test an extracted copy away from the repository. Offscreen checks do not validate
sound, microphone permissions or native window layout. Repeat the audio check
on macOS, Ubuntu and Windows. Windows support remains experimental.

### Learner review and update · 2026-12-24

The pre-change screenshot report is in exports/voyelles-review-20261224-104237.html.
The first lesson now covers tu and tout without a pack. Use Activities for
Live targets, consonants, connected speech and rhythm. Settings has its own
scrollable dialog. Visiting Calibration during a drill pauses it until the
learner starts calibration. See the manual for keyboard shortcuts.

Listening answers require successful playback dispatch. External dictionary
voice commands report completion asynchronously. Skip an inaudible prompt
if the player reports success. The profile now creates comparison_preference
on open. Visibility stays independent and a hidden comparison guide is
flagged. Progress includes word review counts. Routine steps have explicit
finish and skip actions. The no-pack fallback logs as listening. Use the
updated app when reading that history. Keep a closed backup before upgrading.

The sidebar now groups the exercise choices and practice library. The target
word, IPA, physical cue and vowel map share the main area. The recording
controls wrap at smaller widths. Progress separates summaries from details.
Compare six Mac screens with the previous layout in
`exports/voyelles-layout-20261224-111052.html`. The user is trying the
sidebar version. Leave the recording controls in place for now.

For calibration, show the timing beside the vowel. Start the sound before
pressing Record and hold for both seconds until the feedback bar says
“You can stop”. The sidebar counts accepted takes for the current vowel.
Only **Save average** commits the guided set. A retry preserves accepted
takes, while exiting discards the unfinished set. The learner confirmed
the timing works. All 102 Voyelles tests passed with simulated audio.

Native Mac checks covered an
800-pixel-wide window, Settings, Tab traversal, shortcuts, silent input,
calibration and preserving the round across Progress.
A clean ZIP extraction with the existing interpreter loaded 5,504 exercises
and passed simulated failure, replay, scoring, first lesson and profile
reopen checks. Tests used temporary profiles and simulated audio.

### Help and PDF manuals · 2026-12-24

The question mark and F1 open searchable offline Help. `manual.py` supplies
the topics for Help and the illustrated reader. `build_voyelles_manual.py`
also formats the detailed Markdown notes. Help builds missing PDFs in a
checkout and opens the packaged copies from docs in an extracted ZIP.
Help and Settings use `version.py` for the Git revision, commit timestamp,
UTC offset and local change indicator. Rebuild the ZIP after committing to
refresh its version stamp.

101 Voyelles tests passed on macOS. Checked native Help, Settings, F1,
PDF dispatch, a fresh PDF build without a pack, and ZIP lookup without Git.
Rendered the guides and verified the printed page destinations, bookmarks
and internal links. Native Ubuntu and Windows checks remain open.

Added the pip entry point in `src/voyelles/pyproject.toml` for one-word
launches. Verified `voyelles --help` and offscreen startup from another
directory with temporary profiles in the checkout and an extracted ZIP.

## Repository integration · 2026-12-24

The [dictionary handoff](../PROJECT_CONTEXT.md) covers the full repository.
The integrated offline suite passed 248 tests, including 101 for Voyelles.
See [Ubuntu deployment](ubuntu.md#visual-reader-and-voyelles) for the
separate pack and profile. Keep generated distributions out of Git.

## Next checks

Test real microphone permissions, input, audible French speech and device
switching on macOS and Ubuntu. Check Windows separately. Repeat installation
with a fresh environment. Confirm a learner can find the first lesson, use
the chart and interpret Progress. Generated pairs still need linguistic review.
