# Ubuntu desktop

On denver, open **Dictionnaire** from the application menu, or run the
following in a terminal. The launcher uses interactive Bash so it can use
the same API key as your terminal.

```sh
cd ~/src/dictionnaire
source .venv/bin/activate
python src/gui.py
```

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

This requires OPENAI_API_KEY in the terminal environment for paid runs.
Use **Actualiser** to see completed entries. A remote terminal disconnect
can interrupt a foreground batch. Use a persistent terminal such as tmux
if available. Each successfully loaded query is committed separately.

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
Use Python 3.10 or newer with venv and SQLite FTS5. A desktop session with
the Qt XCB libraries is required for the GUI.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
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
