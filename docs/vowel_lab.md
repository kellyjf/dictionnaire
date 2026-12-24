# French vowel practice

Click **?** in the upper right or press **F1** to open Help for the current
screen. On some Macs, press **Fn + F1**. Search the topics or open a PDF.
The **User manual** starts with an illustrated lesson. The **Installation
guide** covers setup and recovery. The **Practice reference** contains
the detailed notes below. Click a title or page number in the contents
to jump to it and the header to return.

Help and Settings show the Git commit date, time, UTC offset and revision
when available. **Local changes** means the Voyelles files differ from that
commit. A portable copy shows the revision recorded when the ZIP was built.

## Launch options

For the standalone shortcut, run `.venv/bin/python -m pip install -e ./src/voyelles`
once from the repository root. Activate the environment with
`source .venv/bin/activate`. Then type `voyelles` from any directory.

From the repository root, run one of these commands.

- `.venv/bin/python src/vowel_lab.py` keeps the Dictionnaire voice preference
  on macOS and Ubuntu and uses the existing `data/vowel_lab.db`.
- `.venv/bin/python src/voyelles` starts standalone with a separate
  per-user profile. No dictionary installation is required.
- `.venv/bin/python src/voyelles --profile data/vowel_lab.db` runs standalone
  with your existing trainer history. Close the other instance first.

**Settings** shows the active profile path. The standalone package has its
own [installation guide](../src/voyelles/README.md) and requirements.

Allow microphone access for the launching app if prompted. Use headphones.
The prototype requires Qt Multimedia and a 16-bit mono or stereo PCM
microphone. Stereo input is averaged for vowel analysis.

## Audio check and troubleshooting

Open **Audio…** from Practice or Calibration, including between workout
prompts. Choose the microphone and output, then **Test mic**. Speak for
two seconds and watch the level meter. **Play test** plays your recording
through the selected output. During **Test mic**, aim for green on the live microphone meter. Amber and
red warn of limited headroom. The vertical marker holds the loudest peak,
which remains visible after the test. **Test voice** says *Bonjour*. **Use devices**
saves your choices locally. Cancel restores your previous choices.
Test recordings stay in memory and do not affect scores or calibration.
Reopen Audio after connecting a device to refresh the list.

The output selection applies to recordings, WAV clips, macOS speech and
Piper. Ubuntu Speech Dispatcher uses its own system speech output.
If a saved device is disconnected, select System default or another device.

For an unstable reading, check the message after recording. A low signal,
repeated peaks near the input limit, very short speech, little periodic
voicing and changing resonances call for different adjustments. A steady
vowel can still fall between two references or far from both. These are
estimates from the microphone signal.

**Skip** moves past a drill or workout prompt without adding a score.
An earlier scored first attempt still counts. In Calibration, **Skip vowel** shows how many accepted takes it will discard. It drops
unfinished takes for this vowel and keeps any previous saved reference.

## Where to start

Choose an exercise, sound and listening prompt in the left sidebar.
The large IPA symbol shows the sound to practice. The example words and
mouth cue sit beside it. Check the feedback just above the recording controls.

After the audio check, choose **Start · tu / tout**. The two-round lesson
works without a vocabulary pack. Listen to *tu* and sustain /y/ alone.
Keep your tongue forward as in *si* and round your lips. Compare **Replay me**
and **Replay target**. After a match choose **Next**. For *tout* keep your
lips rounded and draw the tongue back for /u/. For whole-word repetition
choose **Minimal pairs**, search for *tu* and select **Listen and repeat**.

If the player reports a failure, listening answers stay disabled. Check
the French voice and output, then retry the target or skip. If playback
appears to work but you hear nothing, skip the question and test Audio.

Use Command on macOS or Ctrl elsewhere with **1–3** to switch tabs,
**D** for Audio, **T** for the first lesson, **R** for the target,
**E** to record, **M** for your take, **S** to accept or save, **N** for
Next and **K** to skip. Press **1–3** without a modifier to choose an
answer in a workout or nasal quiz.

- **Practice** lets you choose Free practice or a six-round drill. Listen,
  record the vowel and check the feedback before choosing Next or Try again.
- **Calibration** lets you create or replace your own references. Visiting
  this tab pauses a drill. Starting calibration ends it and keeps the group.
- **Progress** shows first-try matches by local date, vowel and reference
  source. Closest misses lists which other reference was nearest. These
  are acoustic estimates. Visiting Progress preserves your current round.
- **Settings** opens a separate window with the chart controls, calibration count, voice override
  and WAV options. The voice override applies for this session.

Daily counts persist in the active profile. Only the first clear reading
per guided round counts. Ordinary attempts and retries add no audio files.

Start any guided drill immediately. **Guide** uses the Male guide
when personal references are unavailable. Choose Female for the other
guide. The profile remembers your choice. If the guide is hidden, use
**Show guide** to reveal it without restarting the set. These comparisons use the adjustable chart centers and give rough
feedback. Changing the comparison source starts a fresh drill. Visibility
checkboxes only affect the display.

1. Open **Calibration**. In **Settings** choose **Average 3** (default)
   or **Average 5**, then click **Calibrate**.
   Start saying /i/ as in *si* **before** pressing **Record**. Hold just
   the vowel for the full two seconds until the bar says **You can stop**.
   Choose **Replay me**, then **Accept take** or try again. The sidebar
   counts accepted takes. Retrying keeps them. On the last take, choose
   **Save average** and watch for confirmation that the vowel was saved.
2. Repeat with /y/ as in *su* and /u/ as in *sous*. Aim for the same pitch,
   volume and microphone distance. The references reload at startup.
3. Pick the sound you want to practice. Record again without setting a
   reference. Watch the orange dot and compare it with your green rings.
   Try alternating /y/ and /u/. If they overlap, return to /i/ and round
   your lips while keeping your tongue forward to practice /y/.

Check marks indicate saved vowels. **Ready** means the active personal
references are separated enough for scoring. Calibration then selects
Personal automatically. Exit calibration at any point and resume with
the first missing vowel. In Calibration use **Redo /i/** (or the
currently selected vowel) to replace just that vowel, or **Redo group**
to recalibrate the active group once its samples are saved. Each replacement takes
effect only after **Save average**. Exiting discards unfinished takes
and keeps previously completed vowels.

This experiment compares your own first two vocal tract resonances using
linear predictive coding. It cannot establish native accuracy or observe
tongue position. The feedback thresholds are provisional. High voices,
background noise and consonants can mislead the tracker. The words are
prompts only. Record isolated vowels. Nothing is uploaded or written to
the dictionary. Unsaved attempts stay in memory.

## Calibration and vowel trail

The lab keeps the five most recently saved recordings per vowel, their
measurements and your guide edits in the active profile. This local file
contains unencrypted voice data and is ignored by Git. **Hear latest**
plays your newest sample for the selected vowel. **Clear vowel** in
Calibration deletes all saved samples for that vowel after confirmation.
The green ring uses the arithmetic means of F1 and F2 across its saved
samples. This also applies to older recordings. **Save sample** in
Calibration adds one take to the current set, keeping up to five.

**Vowel trail** shows successive estimates from roughly one-third of a
second of audio, updated every 100 ms. The darker end is more recent.
Gaps indicate missing or unreliable measurements. The trail stays visible
until the next attempt or prompt change. The final dot and feedback use
the full attempt. A drifting trace may reflect movement or tracking error.

## Target playback

Choose a vowel, then select the isolated sound, one of three words or
a short sentence. **Replay target** (Cmd+R on Mac, Ctrl+R on Ubuntu) repeats the assigned prompt without scoring, even after comparing another word. The standalone app uses a local French voice through Qt and the default system output. The Dictionnaire launcher on macOS and Ubuntu uses the French voice selected in the
dictionary's preferences, falling back to an available local voice. The
lab reads that setting each time. For /i/, /y/ and /u/ it speaks the French
spellings *i*, *u* and *ou*. For closed /e/ and open /ɛ/ it uses *et*
and *haie* to avoid spoken accent names. A system voice may pronounce
these very briefly.

For a sustained example, **Choose WAV…** assigns a recording to the prompt
for this session and plays it immediately. Use a mono or stereo 16-bit PCM
WAV up to 30 seconds long in a format supported by your output device.
**Use voice** removes the override and plays the French voice again. If
speech is unavailable, the lab can replay your own calibration sample for
an isolated vowel and identifies it as yours.

Use **Record** followed by **Replay me** to compare. Words and
sentences allow five seconds and skip acoustic grading. Only isolated
vowels can set your acoustic references. Changing prompts clears the
current attempt.

## Chart guides

The vowel map fits the active contrast and its recordings. Check the
axis numbers when comparing different exercises. The full overview keeps
a common scale. The orange dot marks your voice. The selected guide has
a heavier outline. Choose **Mouth position** to see the tongue and lips.

Toggle **Male**, **Female** and **My targets** independently. The lab
remembers all three choices. Hiding the green rings leaves your saved
samples and scoring unchanged. Blue solid ellipses show male
speakers and pink dashed ellipses show female speakers. Select a vowel and group, then change F1 or
F2 in Hz to move that guide. Edits persist across sessions. Reset target restores just
that vowel and group. Your personal references and feedback stay unchanged.

The starting centers are medians for 10 male and 9 female French speakers
in [Table III.1](https://lig-membres.imag.fr/blanchon/SitesEns/NLSP/resources/SpeechTechnos%2BHMMs.pdf#page=39).
The ellipse radii use one reported standard deviation per axis. The shapes
are visual guides, with no implied pass threshold or confidence level.
The study used vowels in consonant contexts, so your sustained vowels
may differ. The male /i/ and female /y/ regions overlap substantially.

## Guided vowel drills

The chart focuses on the active contrast. **All vowels** shows all ten
oral vowels without changing scoring. The original /i y u/ drills still
use all three references. Other drills compare only the two selected
vowels. Choose a drill before **Calibrate** to record its specific group.
Free practice uses /i y u/, /e ɛ/, /ø œ/, /o ɔ/ and /a ɔ/ groups, with
/ɔ/ defaulting to /o ɔ/. A saved reference is shared across groups.

Select a contrast in the **Exercise** menu in the sidebar. Each six-round set covers both sides
of three pairs in random order.

| Contrast | Pair 1 | Pair 2 | Pair 3 |
| --- | --- | --- | --- |
| /y/ and /u/ | su – sous | lu – loup | rue – roue |
| /i/ and /y/ | si – su | lit – lu | riz – rue |
| /i/ and /u/ | si – sous | lit – loup | riz – roue |
| /e/ and /ɛ/ | épée – épais | fée – fait | été – était |
| /ø/ and /œ/ | jeûne – jeune | deux – sœur | feu – peur |
| /o/ and /ɔ/ | paume – pomme | saute – sotte | côte – cote |
| /ɛ/ and /œ/ | père – peur | serre – sœur | air – heure |
| /ø/ and /o/ | deux – dos | feu – faux | peu – peau |
| /a/ and /ɔ/ | patte – pote | balle – bol | lac – loque |

Some pairs also differ in consonants. Pronunciation varies with accent
and system voice. The vowel buttons for /œ/ and /ɔ/ play *heure* and
*or* as cues. Sustain only the vowel, leaving off the final /ʁ/.

The target word plays automatically. Use the two word buttons to
compare the sounds, then **Replay target** to repeat the prompt. Click
**Record** and sustain only the vowel. For *rue*, say /y/ alone.
The drill compares your recording with the selected reference points.
A clear mismatch gives a cue to try again. An uncertain or unstable
reading has no effect on the first-try count.

After a match, choose **Next**. The last round shows how many of the six
words you matched on the first clear attempt. **New set** reshuffles the
rounds. Switching modes ends the set. Daily totals survive restarts.
The result measures consistency with the selected guides. It cannot
confirm how a French listener would hear a whole word.

## Articulation

Turn on **Mouth position** in Practice or Calibration. The upper
drawing faces left. The teal dot highlights the tongue position to aim
for. The lower drawing shows the lips from the front. These are schematic
cues for the [dimensions of French vowels](https://www.lawlessfrench.com/pronounciation/vowels/).
The microphone cannot observe your tongue, jaw or lips.

In a drill, select either word to hear it and preview its position.
**Compare** marks the other vowel. **Replay target** or **Record** restores the
assigned target. Previewing leaves the round and scoring unchanged.
The display preference is saved locally and defaults to off.

## Daily routine

Choose **Practice → Daily routine** for a 10, 20 or 30 minute plan. Pick the
activities you want. The time is divided among the selected activities.
A full routine moves from a vowel warm-up and minimal pairs to consonants,
connected speech, shadowing and weak-spot review. Without a pack, the pairs
step uses a listening workout. The separate **Daily workout** is for vowels.

Start each step when ready. The countdown is a guide. **Finish activity**
records time for completed activities. In the main vowel exercise a finish
without any scored answers offers retry or skip. **Skip activity** adds no
time. Closing an activity window returns to the planner without logging
time. Scored word and workout answers stay in their own histories. Ending
early keeps completed steps.
**Progress → Routine** shows seven days of time, results by activity and
recurring vowel confusions. The streak includes yesterday if you have yet
to practice today. Only time within the routine counts toward the streak.

## Daily workout

In **Practice**, choose a comparison source, then **Daily workout**.
When Personal has no usable calibration for a pair, the displayed source
falls back to Male. Choose Female before starting if you prefer that guide.

- Warm up on three contrasts, then focus on weaker pairs, revisit a mix
  of contrasts and finish with an assessment without hints.
- For Listen, choose the word you heard. For Speak, record only its vowel.
  **Replay target** repeats the prompt. Uncertain readings can be retried.
- **Next** advances after a clear answer. **End workout** stops early.
  Each scored answer updates local totals, even for partial sessions.
  Assessment scores are included in the two skill totals.
- The summary compares accuracy with your last workout and suggests a
  contrast to revisit. Session lengths and difficulty can differ. Progress
  shows separate overall listening and speaking scores.

In **Settings**, duration defaults to 10 minutes at an estimated four
prompts per minute. You control the pace. Mastery defaults to 80% for
three consecutive sessions testing the same skill and pair. Each such
streak doubles the review interval up to 32 days. Recently mastered pairs
get less weight during that interval and can still appear in mixed review.
When a pair has no workout history, prior guided drill confusions help
choose speaking practice. Scores are stored locally without audio.

## Nasal vowels

Open **Practice**, then choose **Nasal vowels** from the menu that starts
with Free practice. Try **Listen and repeat** with *vin, vent, vont* first.
Click a word to compare its vowel. **Replay target** returns to the assigned
word. Record the whole word and choose **Replay me**. Keep the nasal
vowel continuous and avoid an extra consonant at the end of these words.

Switch to **Identify the word** to practise without seeing the answer.
Only the first choice counts. After answering, click either word to hear
it again. **Skip** moves on without changing your score. Progress reports
nasal listening separately from oral production.

The eight sets include three nasal vowels together, pairwise contrasts,
oral versus nasal contrasts and optional *brin–brun*. Many speakers
[merge these last two vowels](https://frenchgrammarstudio.ca/un-4-2-pronunciation-nasal-vowels).
If your voice does too, skip that set. To change the voice, return to
Free practice and open Settings.

Nasal exercises are separate from the daily workout. The oral F1/F2
classifier does not measure nasal airflow. Production practice uses
listening comparisons without a numerical grade or stored recordings.

## Practice my weak spots

On the Practice tab, choose **Weak spots** for eight oral-vowel
prompts. Listening and speaking each get two directions of a focus contrast,
a second difficult contrast and a review. The trainer uses workout scores,
guided drill confusions and recent attempts. With no history it samples
contrasts to establish a baseline. Skip and uncertain readings do not count.

**Past attempts** adds purple rings to the chart for the last ten scored
first attempts at this vowel with the selected reference. Darker rings are
newer. Compare their positions with the target. The orange trail tracks the
current recording. The Progress tab lists repeated confusions among the
last 50 scored attempts per skill. The arrow goes from the target to the
chosen or detected vowel.

New scored attempts store the date, skill, target and result locally, plus
the reference and F1/F2 for speech. No practice recording is saved.
Older workout totals remain useful for ranking pairs. Detailed history starts
with the first session after this update. Corrective cues are suggestions
based on acoustic differences. The microphone cannot measure tongue position.

## Live targets

In **Practice**, choose **Activities → Live targets**. Choose a sequence such as
/i/ → /y/ → /u/ and a reference. **Personal** is available once you have
calibrated all the vowels in that sequence. Use **Hear target** before
starting the microphone.

Click **Start microphone** and sustain the displayed vowel. Move the orange
dot into the green ring and hold it there for one second. The bar resets
when you move outside the ring or lose a stable reading. The next target
appears automatically. Breathe between sounds as needed. **Skip** advances
without credit. The microphone stops at the end, on **Stop microphone** or
when you close the game. Starting again restarts the sequence.

The game uses a rolling third of a second of input. Audio and game results
are kept out of the practice history. Reaching the ring measures acoustic
proximity to a guide and does not establish pronunciation accuracy.

### Steady vowel challenge and glide feedback

Select **Steady vowel · 2 s** before starting Live targets. Stay inside the
ring and keep the dot near its starting position for two seconds. A sustained
shift resets the hold even when the dot stays inside the ring. Leave the
box unchecked for the usual one-second game.

After recording a sustained oral vowel in Practice, look below the chart
for **Steady vowel**, **Variable vowel** or **Possible glide**. With **Vowel
trail** enabled, the path runs from green to orange. The solid orange dot
marks the overall reading. A steady sound can still miss the target.

The trainer compares median F1 and F2 across five parts of the recording.
It names a possible destination when the movement aligns with a reference
vowel. These cues are estimates. Try repeating a suspected glide a few times
before adjusting your pronunciation. Short or interrupted readings may
give no stability feedback. This analysis leaves scoring unchanged.

## Exploring Progress

**Summary** separates guided drills, nasal identification, workouts and
minimal pairs. **Review words** opens adaptive review. Due words include
misses and scheduled reviews across the profile. The active vocabulary
pack determines which ones are available. **Vowel clouds**
plots the last 50 scored speaking attempts per vowel by default. Choose a
contrast, reference and sample count to compare the groups. Each dot takes
the color of the requested vowel, even on a miss. Crosses show the median
F1 and F2. For example, if your /y/ dots cluster around your /u/ cross,
try that pair in Live targets.

In **Confusion matrix**, read across a row from the target to the measured
vowel (Speaking) or your chosen answer (Listening and Nasal listening).
Numbers are attempt counts. Hover for the percentage within the row.
Choose all dates, seven days or thirty days. The far-right column shows
the match rate. A dash means no attempts.

Oral charts use detailed scored attempts from guided drills and workouts.
Earlier aggregate scores remain in Summary. The nasal matrix uses the
separate nasal identification history. Free practice, calibration and Live
targets are excluded.

## Consonants and voicing

Open **Practice → Activities → Consonants**. Choose /s/ versus /z/, /ʃ/ versus /ʒ/
or /f/ versus /v/. Listen to both words before starting the microphone.
The trainer includes three built-in pairs for each contrast and adds
examples from the current vocabulary pack when available.

Start with *fou* and *vous*. Sustain /f/ alone and watch the strip turn
orange. Keep the same lip position and add a buzz for /v/. Look for green.
Now try the words. Vowels usually show voicing too, so pay attention to
the consonant. Use **Next pair** to change the example.

The chart shows the latest four seconds with the newest sound on the
right. Higher frequencies appear at the top and brighter areas indicate
stronger sound. The strip beneath it shows estimated voicing. Gray
means uncertain. Quiet and clipped frames have no rating. Stop the
microphone to freeze the chart and replay up to four seconds of audio.
The recording stays in memory only.

The meter estimates periodic vibration in short windows of microphone
audio. Room noise, hum, breathiness and microphone processing can affect
it. It cannot identify the consonant or directly observe vocal folds.
The exercise is unscored and leaves calibration and progress unchanged.

### Aspiration and voice onset time

Choose **Practice → Activities → Consonants → Aspiration**. Try *pas*, *tas* and *cas*.
Listen to a word, press **Record 2 s**, pause briefly, then say the word
once at a comfortable pace. Leave some silence at the start so the app
can estimate the background level. Use **Replay me** to listen back.

The blue line marks the estimated burst when the consonant releases.
Orange marks the beginning of the repeating vowel waveform. The shaded
gap is the estimated voice onset time in milliseconds. Drag either marker
or use the numeric controls. **Reset markers** restores the estimate.

Repeat the same word at the same pace to compare with the previous
successful take, including any adjustments. Try a gentler puff of air.
A shorter interval alone does not establish better pronunciation. The
detector looks for a distinct release followed by voicing within 180 ms.
Very short gaps, background clicks and irregular voicing can confuse it.
If a reading is unclear, try another take. These measurements are
experimental, unscored and kept only while the window is open.

### Fricatives and the energy center

Open **Practice → Activities → Consonants → Fricatives**. Try *sous* and *chou*.
Listen to both words, start the microphone, sustain /s/ by itself and
click **Pin /s/**. Then hold /ʃ/ and click **Pin /ʃ/**. Try the same
exercise with /z/ and /ʒ/ in *case* and *cage*, keeping a gentle buzz.

Green shows the live spectrum, blue the first pinned sound and orange
the second. Each curve is scaled to its own peak. A dashed line marks
the energy-weighted average frequency between 1 and 8 kHz. A negative
shift means that the second sound's center is lower. Look for this
shift as you move from /s/ to /ʃ/ or /z/ to /ʒ/. Use the same microphone
and distance. Microphone processing, room noise and nearby vowels can
change the result. The display cannot identify the consonant for you.

Pinning requires several consecutive usable frames. Replace either curve
by holding the sound again and clicking its button. Stop to replay the last
four seconds. Changing contrasts clears the comparison. Pinned curves and
practice audio stay in memory only and do not change your scores.

### French R

Choose **Practice → Activities → Consonants → French R**. Try *rue* at the start of a
word, *Paris* between vowels, *mer* in final position, *très* after a
voiceless consonant and *bras* after a voiced consonant. Each context
includes three built-in words. The vocabulary pack adds examples selected
from IPA readings with a single /ʁ/.

**Hear word** uses the selected French voice. The side view shows one
common uvular articulation. Keep the tongue tip relaxed and let air flow
through the gap near the back of the tongue. French R varies across speakers
and contexts. The voicing strip covers the whole recording, including
vowels. It does not identify or grade the R.

Start the microphone, say the word once, then stop. Recording ends
automatically after four seconds. **Replay me** plays your take.
**Compare** carries the word and recording into Pitch & rhythm. Generate
a reference where supported, record a speaker or open a WAV. Choose
**Reference → Me** and try looping the consonant with its neighboring
vowel. A take without enough trackable pitch may need to be recorded
again. Changing words clears the current take. Nothing is saved.

## Connected speech

Open **Practice → Activities → Connected speech**. **Liaison & enchaînement** has 32 phrases.
Filter by the rule you want to hear. The vertical line marks the boundary
to study. Keep speaking smoothly across it. Dots in the IPA show syllables.

- **Required liaison** makes a normally silent consonant audible.
- **Optional liaison** shows both IPA forms. The installed voice may select either.
- **Forbidden liaison** keeps the silent consonant silent.
- **Enchaînement** carries an already audible consonant into the next syllable.

For a fuller explanation, see the [French liaison guide](https://grammaire.org/liaisons/)
and [Le laboratoire de la prononciation française on enchaînement](https://sites.google.com/correounivalle.edu.co/laboratoire-dannamunoz/lencha%C3%AEnement).

**Mixed quiz** shuffles all 32 phrases. Choose the rule at the marked
boundary. Only the first choice counts. Replay and Skip are unscored.
**Retry missed** offers another round of the phrases you answered incorrectly.
Changing modes or closing the window clears the session score.

**Shadow phrase** opens Pitch & rhythm with the sentence filled in. In a
quiz it becomes available after answering. Generate a reference on a
supported system, record a speaker or load a WAV. The quiz checks the
rule and does not grade your recording or transcribe the installed voice.

### Schwa and conversational reductions

Choose **Schwa & reductions** in the topic menu. Its 24 examples cover
variable /ə/, omitted *ne*, shortened *tu*, shortened *il y a*, and merged
sounds in *je suis* and *je sais*. Compare the full and reduced IPA in
guided practice. Register notes distinguish variable pronunciation from
informal wording. The shortened spellings are listening aids. Pronunciation
varies by speaker, region and context.

**Hear full** and **Try reduced** send the two spellings to the selected
voice. Some voices restore a missing vowel or misread the short form.
Use the IPA as the intended sound. **Shadow full** and **Shadow reduced**
open the corresponding text in Pitch & rhythm. You can load a speaker’s
WAV for a more reliable reference.

**Mixed quiz** asks which full phrase matches a reduced IPA transcription.
You can replay the shortened spelling. The full reading and both shadowing
buttons unlock after your answer. Use **Retry missed** for another round.

Background reading includes [FLORAL-PFC on schwa](https://www.projet-pfc.net/le-projet-pfc-ef/le-francais-explique/le-e-muet-2/)
and [UBC’s oral French handout](https://blogs.ubc.ca/isabelle/files/2019/03/raccourcis-et-de-contractions-de-prononciation-en-langue-fran%C3%A7aise.pdf).

## Pitch and rhythm

Choose **Practice → Activities → Pitch & rhythm**. Use **Open WAV** or **Record** for
each speaker. Try a short question such as *Vous avez réservé une chambre
pour deux personnes ?* Stop when finished. The limit is 20 seconds.
Files must be 16-bit PCM WAV, mono or stereo, at 8–96 kHz.

To create a reference, enter a short French sentence and click **Generate
reference**. It uses the voice selected under Settings on macOS or a
configured Piper voice in the Dictionnaire launcher. The app analyzes the
result and plays it on the selected output. Use **My voice → Record** to
compare your reading. Change the text and click the button again to
regenerate. Keep the sentence under 20 seconds and at most 400 characters.

Speech Dispatcher and standalone Qt speech on other platforms support
playback only in this workflow. Use WAV or microphone input there. Voice
generation runs locally and uses a temporary WAV removed after analysis
or cancellation. Recordings in memory disappear when the dialog closes.

Blue shows the reference and orange shows your voice. Each speaker’s median
pitch is zero semitones. Positive values are above that median. Compare
where the pitch rises or falls. Gaps indicate untracked or unvoiced frames.
The two colored rows mark quiet pauses lasting at least 180 ms.

The chart trims quiet edges. **Align sentence lengths** scales both
recordings to 0–100% for shape comparison. Uncheck it for elapsed seconds.
Alignment also controls how a selected passage maps to the two recordings.
The app does not align individual words.
Type the shared sentence for an estimated speaking rate based on
whitespace-separated words and elapsed time including pauses.

The final voiced stretch measures the last continuous run of detected pitch.
It can include several syllables or end before a final consonant. Background
noise and pitch tracking errors can distort these measurements. Use them
for comparison. They have no effect on practice scores.

### Guided shadowing

In **Minimal pairs**, answer a question or switch to **Listen and repeat**.
Choose **Practice target sentence…** to open the target word’s example in
Pitch & rhythm. Generate a reference where supported or load a recording
of the sentence. Record your own reading.

- Drag horizontally across the chart to highlight a passage. With aligned
  sentence lengths, the same fraction of each recording is selected. With
  alignment off, the selection uses seconds from each speech onset.
  Select at least 80 ms on each track. Click the chart or choose **Whole
  sentence** to clear the passage. Changing alignment or replacing a
  recording clears it too.
- Choose **100%, 90%, 75% or 50%** and press **Play** beside either voice.
  Playback uses overlapping audio frames to preserve pitch. Slower speeds
  may sound less smooth. Original recordings and measurements are unchanged.
- **Reference → Me** plays both in sequence. **Loop** repeats either a
  single track or the whole comparison. Follow the moving line on the
  chart. **Stop playback** ends the sequence. Changing speed stops playback
  so you can restart at the new speed.

## Portable minimal pairs

Open **Practice → Minimal pairs**. The browser uses the most recently chosen
pack, then checks beside the trainer profile and in the distribution's
`data` folder. **Open pack…** chooses another SQLite pack. Without a pack,
all built-in exercises still work.

Use the sound family, IPA contrast, CECR ceiling, frequency rank, part of
speech and word search to narrow the list. A CECR or frequency ceiling
requires every word to have a known value within the limit. The part of
speech and text search each match at least one member. Exercises start
with the most frequent groups, ranked by the least frequent member.

- **Identify the word** plays a randomly selected member when you press
  **Hear target**. Choose a word to reveal IPA, English and example sentences.
  Click a word again to compare. Only your first choice counts. The score
  counter resets for each assessment or review. Word history is saved locally.
- **Listen and repeat** lets you hear each word and record three seconds
  for comparison. The recording stays in memory and receives no automatic
  pronunciation score. **Next exercise** moves on and plays a new target.

The pack contains dictionary text, not audio. System voices may merge
contrasts or pronounce a word differently from the listed IPA. Skip such
items. Pack results stay separate from vowel production scores.

### Listening assessment and adaptive review

Choose **Listening assessment** for up to 30 exercises from the filtered
list. For a broad baseline, clear the filters first. The assessment balances
the available families and samples different contrasts within each family.
The full pack gives six prompts each for oral vowels, nasal vowels, voicing,
other consonants and three-way sets. Replay freely or skip an unclear prompt.
Finish or end early for results by family and up to three missed contrasts.

**Adaptive review** selects up to ten exercises. It prioritizes missed and
due targets and mixes in unfamiliar words from difficult contrasts. A miss
makes the word eligible for the next set. Consecutive correct identifications
schedule that target after 1, 3, 7, 14 and then 30 days. The assessment and
manual practice can still test any target at any time. Small filtered sets
can run out of eligible questions.

The trainer profile keeps attempts, matches, streak and next review time
by contrast, target word and IPA. Replacing the pack preserves progress for
matching entries. Skips, repeated playback and unscored repetition exercises
do not change the schedule.

### Rebuild from a Dictionnaire checkout

Run `.venv/bin/python src/build_pronunciation_pack.py` from the repository
root. It reads `data/dictionnaire.db` in read-only mode, then replaces
`data/pronunciation_pack.db` after building a complete temporary file.
Use `--source` and `--output` for other locations. Reopen the browser after
rebuilding. Transfer only the pack for new exercises.

The generator uses lowercase, single-word lemmas with one unambiguous
normalized IPA reading. It ignores syllable boundaries and treats nasal
vowels as one sound. Groups differ at one position in a supported
contrast. Each word shows one representative first sense, preferring the
lowest available CECR among those senses. Translations and examples refer
to that sense. Generated contrasts have not been individually reviewed.
