# Voyelles

A standalone French vowel trainer for oral and nasal contrasts, live F1/F2
targets, calibration, adaptive workouts and progress charts. No dictionary,
API key or cloud service is required. Practice runs offline.

Click **?** in the top right or press **F1** for searchable offline Help.
Use **User manual** for an illustrated first lesson, **Installation guide**
for setup and recovery, or **Practice reference** for detailed notes on each
activity. All three open in your PDF reader. Help and Settings show the
Git commit and its timestamp when available.

## Running from the Dictionnaire repository

From the repository root, install the launcher once per virtual environment.

```sh
source .venv/bin/activate
python -m pip install -e ./src/voyelles
voyelles
```

With this environment active, run `voyelles` from any directory. The launcher
uses your working copy. You can also run `.venv/bin/python src/voyelles`
directly from the repository root.
The PDF buttons can build missing guides with the root project dependencies.
To refresh existing PDFs, run `.venv/bin/python src/build_voyelles_guide.py --manuals-only`.

## Install from the extracted ZIP

Keep this folder named `voyelles` beside `docs` and `data`. Run the commands from its parent directory.
Use Python 3.12 or newer with a desktop environment and microphone access.

### macOS and Ubuntu

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ./voyelles
voyelles
```

In a new terminal, activate the same environment and type `voyelles`.
You can also run `.venv/bin/voyelles` from the extracted folder.

### Windows PowerShell (experimental)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ./voyelles
.\.venv\Scripts\voyelles.exe
```

Windows hardware and packaging have not been tested. Qt Multimedia needs
working system audio drivers. System voice playback requires Qt TextToSpeech
and an installed French voice exposed by the platform's speech engine.
If no French voices appear in Settings, you can use **Choose WAV** in free
practice or use the live chart without speech. System voices use the default
output. WAV playback and recorded attempts use the selected output.

## Start practicing

1. Open **Audio** to test the microphone and speakers. Use headphones.
2. Choose **Start · tu / tout** to hear each word and record just the vowel.
   Use **Replay me** to compare. Try **Activities → Live targets** for steady holds.
3. Record isolated vowels in **Calibration** for personal reference points.
4. Try **Daily workout** and **Weak spots**. **Progress** shows
   vowel clouds and separate listening and speaking confusion matrices.

The formant tracker estimates acoustic similarity. Pitch, noise and
consonants can affect it. Nasal production is for listening comparison.

## Profile and backups

Settings shows the active SQLite file. The standalone default is
`Voyelles/vowel_lab.db` under Qt's per-user data directory. Add
`--profile "path/to/vowel_lab.db"` to use an existing trainer profile or
create a new one. Choose the trainer database, never the dictionary database.
Close Voyelles before copying or moving the profile. Saved calibration audio
is unencrypted. Ordinary practice audio remains in memory.

Move the entire extracted folder and recreate the virtual environment. Transfer your profile
separately if you want your calibration and progress on another computer.

## Optional vocabulary pack

Open **Practice → Minimal pairs** for word identification, comparison and
listen-and-repeat practice. Keep `data/pronunciation_pack.db` beside the
`voyelles` directory as in the ZIP, or use **Open pack…** to select a
pack elsewhere. You can replace the pack independently of your profile.
The app includes built-in exercises for use without a pack.

Use **Listening assessment** for a balanced sample of up to 30 filtered
exercises. **Adaptive review** mixes missed and due words with fresh examples
of difficult contrasts. Progress is stored in the trainer profile.

## Pitch and rhythm

On Practice, choose **Activities → Pitch & rhythm**. Open a reference WAV or record a
speaker, then record yourself saying the same sentence. The two contours
show pitch relative to each speaker’s median. Turn off **Align sentence
lengths** to compare timing in seconds. An optional shared transcript
provides a rough speaking rate. On macOS, enter a French sentence and
click **Generate reference** to hear and analyze the selected system voice.
The temporary WAV is removed after processing. Recordings are discarded
when you close the window. On Ubuntu and Windows, use WAV or microphone
input for the standalone trainer.

Drag across the pitch chart to select a passage. Choose a playback speed,
then play either voice or **Reference → Me**. Turn on **Loop** to repeat.
Use **Whole sentence** to clear the selection. In Minimal pairs, choose
**Practice target sentence…** after answering to bring the example here.

## Consonants

Choose **Practice → Activities → Consonants** for a live voicing meter and spectrogram.
Listen to a word pair, start the microphone and sustain each consonant
alone. Try /s/ and /z/, /ʃ/ and /ʒ/, or /f/ and /v/. Green suggests
voicing and orange suggests little voicing. Stop to replay the last four
seconds. The meter provides an acoustic cue without grading your speech.

On the **Aspiration** tab, practice /p/, /t/ and /k/. Record a word and
compare the estimated gap between the consonant release and the onset of
voicing. Drag the two waveform markers to adjust them. Repeat the same
word to compare with your previous take. This is an experimental timing
aid. It does not assign a pronunciation score.

On **Fricatives**, compare /s/ with /ʃ/ or /z/ with /ʒ/. Start the
microphone and hold each consonant alone. Pin the two spectra to compare
their energy centers. The dashed markers show how far the sound shifts
along the frequency axis. This exercise is unscored.

**French R** offers five contexts with a side-view diagram, live
spectrogram and voicing meter. Choose a word and record it once for up
to four seconds. **Compare** opens your take in Pitch & rhythm so you can
add a reference and alternate between the two. These exercises are unscored.

## Connected speech

Choose **Activities → Connected speech** for 32 guided liaison and enchaînement examples.
Listen at the marked boundary, compare the IPA variants for optional links,
or try **Mixed quiz**. Retry missed phrases or open **Shadow phrase** to
record and compare your own version. These exercises work without a pack.

Select **Schwa & reductions** for another 24 examples. Compare full and
conversational pronunciations, identify the full phrase from reduced IPA,
or shadow either version. System voices may misread informal spellings.
