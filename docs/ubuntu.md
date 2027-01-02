# Ubuntu desktop

On a Wayland desktop the GUI selects Wayland automatically, with XCB as a fallback. An explicit `QT_QPA_PLATFORM` still takes precedence.

On denver, open **Dictionnaire** from the application menu, or run the
following in a terminal. The launcher uses interactive Bash so it can use
the same API key as your terminal.

```sh
cd ~/src/dictionnaire
source .venv/bin/activate
dictionnaire
```

To add the command to an existing environment, run
`.venv/bin/python -m pip install -e .` once in the project root. The
activated environment then provides `dictionnaire` from any directory.
The original `python src/gui.py` command also works from the checkout.

Use **Ctrl+1** through **Ctrl+6** to switch tabs. **Ctrl+F** focuses the
search field in the dictionary or **Mes cartes**. In a narrow window,
hover over the toolbar icons or open **Bibliothèque** to see the tool names.

The **Paramètres** tab lets you select a French voice, preview it with
**Essayer la voix**, then save it with **Enregistrer**. The default Ubuntu
voice is local Piper SIWIS when installed. The system voices use Speech
Dispatcher. macOS uses its own list of installed French voices.

## Load on Ubuntu

In a separate terminal, from the project root, check the loader offline
and then run a paid batch when ready.

```sh
.venv/bin/python src/load.py --budget 0
.venv/bin/python src/load.py --count 1000 --budget 2 --workers 8 --verbose
```

For paid runs, use **Paramètres → Clé API OpenAI** in the desktop app or
set `OPENAI_API_KEY` in the loader environment. The saved key takes priority.
After updating, install the current requirements in the local virtual
environment. Saving needs an unlocked Secret Service keyring. SSH and tmux
sessions without desktop keyring access fall back to the environment.
Click the circular arrows beside search (**Actualiser**) to see completed
entries. A remote terminal disconnect
can interrupt a foreground batch. Use a persistent terminal such as tmux
if available. Each successfully loaded query is committed separately.

## Send the Mac library to Denver

Close the GUI and loader on Denver and keep them closed until the script
finishes. From the Mac project root run

```sh
.venv/bin/python src/sync_denver.py --check
.venv/bin/python src/sync_denver.py
```

To pull code and sync supporting files while keeping Denver’s database,
use `--skip-db`. This bypasses comparison, snapshots and transfer of
`data/dictionnaire.db`. The read-only pronunciation exercise pack is
a supporting file and still syncs. The clean checkout and main branch checks still apply.
Use the first command to preview and the second to sync.

```sh
.venv/bin/python src/sync_denver.py --skip-db --check
.venv/bin/python src/sync_denver.py --skip-db
```

Both computers need `rsync`. The optional `--check` compares the libraries
and lists pending supporting files without uploading or pulling.
Normal sync skips database transfer and backup when the SHA-256 hashes match, and still
runs `git pull --ff-only origin main` in `~/src/dictionnaire` on Denver.
SQLite can change the header during backup, so the script may need to
create and compare a temporary snapshot even when no upload is needed.

After the pull, even when the library matches, rsync checks these paths
relative to the project root on both computers.

- Source PDFs under `sources/`.
- Searchable `* - OCR.pdf` files under `exports/` and the legacy grammar
  PDFs named `etudiant.pdf`, `enseignant.pdf`, `precis.pdf` and `pbu.pdf`.
- Images, audio and videos under `exports/nuances/`, `exports/media/`,
  `exports/flashcards/`, `exports/audio/`, `exports/video/`, `exports/videos/`,
  `exports/visuals/` and `exports/cycling/`.
- All `exports/Visuel - *.pdf` guides and the three Voyelles help PDFs.
- The generated exercise pack `data/pronunciation_pack.db`, local Piper
  models and their configurations under `data/voices/`, and OCR trained
  data under `data/tessdata/`. Finish rebuilding the pack before syncing.

Rsync compares size and modification time. It skips newer Denver copies
even with `--force`, leaves Denver-only files in place and excludes logs,
booklets and backup archives. Rerun sync to pick up illustrations completed
after the file list was built. If media transfer fails, the database and
code may already be updated. Rerun the same command to finish.

If the databases differ and Denver’s modification time is newer, sync stops
before pulling. Timestamps depend on both clocks and cannot detect every
independent edit. Review Denver’s changes first. Use `--force` to copy
even if Denver is newer or identical. Combine it with `--check` to preview.
Open database and Git checks still apply.

For a transfer, rsync uses Denver’s current database as a read-only
reference to reconstruct a consistent SQLite snapshot in a staging
directory. It compresses changed blocks and shows progress. The progress
rate includes reused data. Look at **Literal data** for unmatched bytes
before compression and **Total bytes sent** for the rsync upload size.
Both machines still read the database and Denver needs room for a full copy.

The script checks SHA-256 and SQLite integrity, then pulls the code. It keeps the
previous database under `data/dictionnaire.db.before-sync-*`
and atomically replaces the working file. Backups accumulate on Denver.
If a check fails after the pull, the code may already have advanced.

This is a one-way replacement. Denver will use the Mac’s cards, reviews,
questions and embedded books. Separate legacy files stay on disk. Denver-only
changes are not merged. Only pushed code arrives through Git. Existing
viewer files take precedence over embedded copies, as described in
[library recovery](library.md).

## Transfer an updated dictionary

Use one authoritative library for loads and reviews. The consolidated
`data/dictionnaire.db` includes personal history and the books. Close the
app and all writers before copying it. Back up the receiving computer
first and check for independent edits. Replacing a database discards
changes unique to that computer.

See [library migration and recovery](library.md). The lexical export from
`python src/transfer.py --dictionary-only` extracts to
`exports/dictionary-only.db`. Keep it separate from the working library.

## Recreate on a fresh Ubuntu desktop

Use `python src/transfer.py` without flags to build a full private archive
on a working machine. It includes source, database snapshots, grammar and
the four grammar viewer PDFs and original Le Robert PDF when present. It excludes credentials, virtual environments,
Git history, OCR caches and downloaded voices. Extract into an empty directory.
Use Python 3.12 or newer with venv and SQLite FTS5. A desktop session with
the Qt XCB libraries is required for the GUI.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m spacy download fr_core_news_lg
.venv/bin/python src/load.py --budget 0
PYTHONPATH=src .venv/bin/python -m unittest discover -s src/tests
```

For optional neural speech, install ALSA utilities for aplay, then run:

```sh
.venv/bin/python -m pip install piper-tts
mkdir -p data/voices
.venv/bin/python -m piper.download_voices --download-dir data/voices fr_FR-siwis-medium
```

Restart the GUI after installing voices. To add other French Piper voices,
download their model and configuration into the same directory.

## Visual reader and Voyelles

Both sync modes include the full and compact visual readers, individual
guides and source artwork. The visual catalog lives in the main library.
When the page order changes, sync the corresponding library as well.
Neither mode replaces either Voyelles profile, grammar search history
or Qt preferences. Back up these files on each computer.

Open **Visual** on a matching word to verify the page. The compact PDF is
for independent reading. See [rebuilding the catalog](reference.md#everyday-visual-guides).

Launch [Voyelles](vowel_lab.md) with `.venv/bin/python src/vowel_lab.py`
for dictionary voice preferences. For the independent trainer, install
`.venv/bin/python -m pip install -e ./src/voyelles` once from the repository
root. With the environment active, type `voyelles` from any directory.
Press **F1** for searchable Help and the three PDF guides. With the project
dependencies installed, Help builds missing guides locally.
Built-in practice works without a vocabulary pack. To rebuild the optional
pack locally, run `.venv/bin/python src/build_pronunciation_pack.py`.
The [USB backup](library.md#usb-backups) includes both default trainer
profiles on this computer. Add `--profile /path/to/profile.db` for a custom
profile. Denver sync leaves trainer progress and preferences local, so
back up each computer where you practice.
