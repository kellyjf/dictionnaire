# Dictionnaire

Build a French dictionary in SQLite, one spelling at a time.

[Project history, architecture and session handoff](PROJECT_CONTEXT.md)

[Ubuntu setup, voice selection and transfers](docs/ubuntu.md)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/load.py --budget 0
```

The first run imports book and film frequencies from a local FLDB database.
Use `--frequency-source /path/to/successor.db` if it is outside the default
location. Subsequent runs use only `data/dictionnaire.db`.

Set `OPENAI_API_KEY` in your environment before generating entries.
Each command below can incur API charges.

```sh
python src/load.py --budget 1 --verbose faire prendre permettre
python src/load.py --budget 5 --count 100 --workers 4 --verbose
# Add the new fields to five previously loaded queries
python src/load.py --enrich --budget 0.10 --count 5 --verbose
```

See [Loader and database](docs/loader.md) for ranking, budget rules and SQL examples.
Run offline tests with `PYTHONPATH=src python -m unittest discover -s src/tests`.

## Desktop dictionary

Run `python src/gui.py` in the activated environment. Browsing is offline.
Search by spelling, lemma or recorded inflection. Accents are optional.
Press Return or click a suggestion. Select a sense to see its relations,
examples, constructions and collocations. Enriched entries also show English
translations, estimated CEFR levels, grammar, usage notes and idioms. Click a related term to follow it.
Use **Retour** to return to the previous sense and **Actualiser** after CLI loads.

Words in the frequency list and related terms marked **à charger** can be
loaded individually. Click **Charger** and confirm the estimated USD budget
(default $0.02 per lookup). Grammar questions also use OpenAI when submitted. The default
model is `gpt-6-luna`, subject to `OPENAI_MODEL`.

Right-click a field to hear it in French. Choose a voice under **Paramètres**.
For part of a definition or example, highlight text in the details pane
and right-click **Écouter la sélection**. **Écouter** reads the headword.
Press Escape to stop playback. Use Command-F to focus search.

## Reference windows

For local sentence diagrams, install the French model once with
`python -m spacy download fr_core_news_lg` in the activated environment.

Use **Grammaire**, **Diagrammeur**, **Difficultés**, **Collocations** or **Questions** on the
toolbar. You can keep these windows open alongside the dictionary.
[Reference books, local analysis and paid questions](docs/reference.md)

## Le Robert

Choose **Collocations · Le Robert** in the desktop app. Search for a noun
or a partner word, clear the search to browse everything, and click a PDF
page to compare the OCR with the scan. This works without paid lookups.

See [Import and searchable PDF](docs/ocr.md) to rebuild the local data.

## Grammar and flashcards

Launch `python src/gui.py` and choose **Mes cartes → Ajouter 10 dialogues**
to try the optional starter set. Choose **Apprendre ce filtre** to begin.
For a card from your reading, paste the passage under **Nouvelle carte**,
select your target and choose **Masquer la sélection**.
The editor accepts a clue picture and a recording for each side.
Press **P** to hear the visible side. Set autoplay for each side in **Paramètres**.

The application opens `data/grammar.db` or `sources/grammar.db` read-only when present. Cards, media, questions,
reviews and settings live in `data/apprentissage.db`. Back up this file
when the app is closed. No API calls are required to study.

[Creating cards, grammar links and review settings](docs/study.md)
