# Dictionnaire

Build a French dictionary in SQLite, one spelling at a time.

[Project history, architecture and session handoff](PROJECT_CONTEXT.md)

[Missions design and handoff](docs/missions/README.md) · [Offline import](docs/missions/import.md) · [Dictionary links](docs/missions/relationships.md) · [Plan and print a Missions lesson on a copy](docs/missions/lesson.md) · [Connector workshop](docs/missions/workshop.md) · [Conversations](docs/missions/conversations.md) · [Meeting console](docs/missions/console.md)

[Ubuntu setup, voice selection and transfers](docs/ubuntu.md) · [Sync the Mac library to Denver](docs/ubuntu.md#send-the-mac-library-to-denver)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/load.py --budget 0
```

The first run imports book and film frequencies from a local FLDB database.
Use `--frequency-source /path/to/successor.db` if it is outside the default
location. Subsequent runs use only `data/dictionnaire.db`.

Under **Paramètres → Clé API OpenAI**, enter a key and click **Enregistrer**.
The masked field saves to the system keyring on this computer. Clear the
field and save to remove the stored key. The GUI and command-line tools
use `OPENAI_API_KEY` when the saved key is empty or the keyring is unavailable.
The environment key is never copied into the field. Configure each computer
separately. Backups and sync exclude the keyring.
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

The **Bibliothèque** / **Library** menu lists all the reference tools and
the backup command. Hover over an icon to see what it does. Narrow windows
keep the toolbar icons and hide their labels. **Navigation** shows the
shortcuts for switching tabs. The bottom status bar shows details about
the word, useful shortcuts and feedback on your last action.

| Action | Mac | Ubuntu |
| --- | --- | --- |
| Switch tabs from Dictionary through Settings | ⌘1 through ⌘6 | Ctrl+1 through Ctrl+6 |
| Search the dictionary or My cards | ⌘F | Ctrl+F |
| Return to the previous word and sense | Option+← | Alt+← |
| Stop playback | Esc | Esc |

At the bottom of **Paramètres** / **Settings**, copy the Git revision and
commit date, time and UTC offset captured at startup. Restart after pulling
new code. The revision identifies the base commit and excludes local edits.

Choose **Paramètres → Langue de l’interface** or **Settings → Interface
language**, select **Français** or **English**, and save. The app restarts automatically when idle. French
is the initial default. Use `python src/gui.py --language en` or
`--language fr` to override it for one launch. The preference is local to
this computer. French study material and your own content stay unchanged.

English summaries, English in the PDF booklet and English names in the
grammar hierarchy each default to on in English and off in French. The
app remembers manual choices separately for each language.

Search by spelling, lemma or recorded inflection. Accents are optional.
Press Return or click a suggestion. Below the list, the first number is the
number of matches and the second is the total. If the list is limited, a
third number tells you how many results are shown. The clock icon
**Mots récents** lists the ten most recent distinct words on this machine.
The dictionary reopens the last one at startup. Typing a partial search
leaves the history unchanged.

English translations appear below the French definition. Select a sense and
use **Relations**, **Combinaisons**, **Expressions** or **Grammaire** to view
one section at a time. When space is tight, pick a section from the
menu above the details. Empty tabs are disabled. The first three tabs show
tables with selectable text. **Difficultés** appears for matching book entries.
Above the definitions, synonyms appear in teal and antonyms in rust.
Bold labels with a dot apply to the selected sense. Click a word to follow
it and use Back to return. In [Usage / Difficultés](docs/reference.md#difficultés)
choose a PDF link or **Compare with a rule** (Alt+R). The comparison
window shows both marked PDFs side by side. Search **Rules** by number
or text, or switch to **Passages** to search all four grammar books.
Choose **Contents** (Ctrl+T, Command+T on Mac) for a book’s outline or
its printed table of contents. The Usage page stays visible on the left.
Drag the divider to give the definitions or details more room.
The circular arrows beside search refresh the dictionary after command-line
loads. Use **Mot** / **Word** for the selected word’s actions. The **+ Carte**
button beside the word prepares a study card from the selected sense.

Words in the frequency list and related terms marked **à charger** can be
loaded individually. Click **Charger** and confirm the estimated USD budget
(default $0.02 per lookup). Grammar questions also use OpenAI when submitted. The default
model is `gpt-6-luna`, subject to `OPENAI_MODEL`.

Right-click a field to hear it in French. Choose a voice under **Paramètres**.
On macOS, restart the app after downloading voices. With no saved choice,
the app prefers French (France) Premium voices, then Enhanced voices.
Use **Essayer la voix** to preview a voice and **Enregistrer** to keep it.
For part of a definition or example, highlight text in the details pane
and right-click **Écouter la sélection**. **Écouter** reads the headword.
Press Escape to stop playback. Use Command-F to focus search.

### Open a specific item at startup

Use one destination per launch. With no arguments the dictionary restores
your last word. Each command below can also be used in a desktop shortcut
with absolute paths to the virtual environment’s Python and `src/gui.py`.

```sh
python src/gui.py --definition faire --sense 2
python src/gui.py --nuance négliger
python src/gui.py --nuance 1
python src/gui.py --difficulty "après que"
python src/gui.py --collocation accord
python src/gui.py --grammar "accord du participe passé"
python src/gui.py --diagram "Elle y pense souvent."
python src/gui.py --questions "subjonctif"
python src/gui.py --tab review
```

`--word` is an alias for `--definition`. The optional `--sense` is the
displayed sense number. For exact database references use `--sense-id`,
`--lexeme-id` or `--article-id` (Robert). A numeric `--nuance` selects
a group ID. Text searches group titles and members. Omit the search
argument on any reference window to open the window itself. Tab choices
are `cards`, `learn`, `review`, `stats` and `settings`. See `--help` for
all options. Startup does not submit paid lookups or questions.

## Verb patterns, pronunciation and word families

- **Valence** groups verb constructions by sense. Click a definition to
  select it in the upper table. Transitivity and pronominal use describe
  the sense. A dash or *Non renseignée* means the data is missing.
- **Phonétique** compares loaded IPA transcriptions locally. Red marks the
  differing sounds. **A**, **B** and **A/B** play the words using the
  system voice, which may choose a different pronunciation. **A/B** pauses
  for 0.5 seconds between words. Escape cancels playback. **Quiz** picks
  a word at random. **★ Carte** opens a listening card with one possible
  answer per line. Each review chooses one word, and **P** repeats it.
  Homophones have playback only. Rhyme matching starts at the last vowel.
  Groups show up to 40 spellings each. **Actualiser** refreshes the index.
- **Famille** uses a private local export of Wiktionnaire material from FLDB.
  The consolidated library includes the records in `etymologies`. On a
  split installation run `python src/families.py` once or copy the private
  `exports/etymologies.json` from the other machine. The tab appears for matching records or incoming
  references. It shows up to 50 links. Shared references suggest possible
  relatives and require verification. The first local gloss may reflect another
  sense. Source links open Wiktionnaire in your browser.

## Nuances

Open **Nuances** on the toolbar to search groups, words and French examples.
Each row pairs a word with its distinguishing nuance and an example sentence.
When creating a group, choose collections and preview an illustration before
saving. AI prefill suggests a chapter if you have not assigned one.
Use **Image…** to attach an illustration below the table. Choose one of 12
thematic chapters in the editor. The footer counts matching rows and groups.
[Booklet export](docs/reference.md#nuances-booklets) copies the browser filters
and offers chapter or alphabetical ordering. The continuous contents list
all members together. The compact word index links to each group.
Choose one, two or four pages per sheet for a reader. Enable **Cut and
stack** separately for print ordering and cut marks.
Choose **Maximum compression** for the smallest illustrated export. The
original images remain unchanged.
A matching word also gets a **Nuances** tab in the dictionary. Click a term to
open it, or choose **Ouvrir dans Nuances** to see the group, make a card or
check the original scan. Explanations were generated by Astra from the index.
[Data files, provenance and regeneration](docs/reference.md#nuances)

## Reference windows

For local sentence diagrams, install the French model once with
`python -m spacy download fr_core_news_lg` in the activated environment.

Use **Grammaire**, **Diagrammeur**, **Difficultés**, **Collocations** or **Questions** on the
toolbar. You can keep these windows open alongside the dictionary.
[Reference books, local analysis and paid questions](docs/reference.md)

## Le Robert

Choose **Collocations** on the toolbar or use the chain icon beside the
current word to open its entry in Le Robert. Search for a noun
or a partner word, clear the search to browse everything, and click a PDF
page to compare the OCR with the scan. This works without paid lookups.

See [Import and searchable PDF](docs/ocr.md) to rebuild the local data.

To preview missing examples offline, run
`.venv/bin/python src/robert_examples.py --verbose`. The
[Luna example loader](docs/reference.md#missing-robert-examples) requires
both `--run` and a budget for paid requests. Generated sentences appear in
purple and retain their own source label.

## Visual dictionary and pronunciation practice

Use **Visual** beside a matching word or open the visual dictionary from
Tools. In the [visual editor](docs/reference.md#everyday-visual-guides),
select topics, edit vocabulary, choose pictures and preview labeled scenes.
Export a linked bilingual reader or a 2-up or 4-up cut-and-stack booklet.
The original reader remains available from the book icon.

Start [Voyelles](docs/vowel_lab.md) with `.venv/bin/python src/vowel_lab.py`
to use the dictionary voice preference. For an independent profile, install
the launcher once with `.venv/bin/python -m pip install -e ./src/voyelles`.
Type `voyelles` from any folder while that environment is active.
See the [standalone guide](src/voyelles/README.md).

## Grammar and flashcards

Launch `python src/gui.py` and choose **Mes cartes → Ajouter 10 dialogues**
to try the optional starter set. Choose **Apprendre ce filtre** to begin.
For a card from your reading, paste the passage under **Nouvelle carte**,
select your target and choose **Masquer la sélection**.
The editor accepts a clue picture and a recording for each side.
Press **P** to hear the visible side. Set autoplay for each side in **Paramètres**.

The consolidated library keeps dictionary entries, books, grammar, study
history, images and questions in **`data/dictionnaire.db`**. Use **Bibliothèque → Sauvegarder…** for a
[verified USB backup](docs/library.md#usb-backups) while the app is open.
The ZIP includes local PDFs, artwork, preferences, history and Voyelles
progress. Choose separate ZIPs for databases and supporting files if needed. See [library migration and
recovery](docs/library.md) before transferring data. Older split installations
continue to work. No API calls are required to study.

[Creating cards, grammar links and review settings](docs/study.md)
