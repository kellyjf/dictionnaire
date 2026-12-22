# Loader and database

The default seed is `../openai/fldb/databases/fldb-v56-semantic-s6/successor.db`
relative to the project root. The loader reads Lexique lemma frequencies marked
`unique`, sums grammatical categories per spelling in each corpus, and ranks
the mean occurrences per million across books and films. Ties use spelling order.
Existing databases need the source once more to build the load_priority table. Provisional campaign annotations are excluded.

Without positional words the loader selects ten missing spellings by default.
It ranks by mean book and film frequency for NOM, VER, ADJ and ADV only.
Other categories contribute no weight. Ties use the original frequency rank.
Each distinct local collocation containing the spelling adds 5% up to 50%.
This uses exact case-insensitive tokens, without inflection expansion, and
is recalculated at the start of each automatic run.

Only VER rows ending in -er, -ir, -ïr or -re count as infinitives. This
heuristic can omit defective verbs. Other readings of a spelling remain
eligible. Automatic loads discard verb analyses whose lemma differs from
the query. Explicit lookups retain all readings.
With words it processes all missing spellings in argument order, including words
outside the ranking. Quote multiword expressions. `--count` caps new queries
in either mode. Matching is case-sensitive and preserves accents.
Each completed query commits immediately, including a query with no lexemes for an
unknown form. Errors stop the run and leave the failed spelling available on retry.

## Spending

`--budget` is required in USD per run. Zero initializes the database offline.
For each new spelling the loader requests the input token count including the
schema and checks that the full input and 16,000 possible output tokens fit.
Only estimated usage after cache discounts is deducted. A run may stop early
with money left. Missing usage halts the run and the summary excludes unknown
charges. Estimates depend on the rates in `src/lexeme.py`. Check them before
large runs. Select a priced model with `--model` or `OPENAI_MODEL`.
The default is `gpt-6-luna`.

## Inspect entries

Run these queries in `sqlite3 data/dictionnaire.db`.
The loader automatically migrates older databases on startup, including with
`--budget 0`. It replaces the JSON column inside a transaction. All lexical
fields live in ordinary SQLite columns. Order by child `id` to recover list order.

| Table | One row represents |
|---|---|
| frequencies | One ranked spelling with book and film scores |
| load_priority | Eligible automatic spelling and unboosted content frequency |
| entries | One completed query, its model, estimated USD cost and UTC timestamp |
| lexemes | One returned lemma, category and optional gender, linked by `requete` to `entries.word` |
| sens | One sense with its original number, definition, example and register |
| formes_flechies | One feminine singular, general plural (null genre) or feminine plural form |
| prononciations | One IPA transcription per variant |
| collocations | One expression linked to either a lexeme or a sense |
| relations_lexicales | One synonym, antonym or near-synonym with its nuance when supplied |
| constructions | One valence pattern and its example for a sense |

Each lookup owns its lexemes. Homonyms and results from different input forms
remain separate. Join on `sens.id` because `numero` starts over for each lexeme.
Relation targets are text so they need no prior lookup.

```sql
SELECT count(*), sum(cost_usd) FROM entries;

SELECT rank, word, books, films FROM frequencies
LEFT JOIN entries USING(word) WHERE entries.word IS NULL ORDER BY rank LIMIT 10;

SELECT l.lemme, l.categorie, s.numero, s.definition, s.exemple
FROM lexemes l JOIN sens s ON s.lexeme_id = l.id
WHERE l.requete = 'faire' ORDER BY l.id, s.numero;

SELECT s.definition, r.terme_cible, r.nuance
FROM lexemes l JOIN sens s ON s.lexeme_id = l.id
JOIN relations_lexicales r ON r.sens_id = s.id
WHERE l.lemme = 'prendre' AND r.type_relation = 'quasi-synonyme';
```

For a standalone generated file use
`python src/lexeme.py faire -o exports/faire.json`. This separate command
makes a paid request outside the loader budget and does not update SQLite.
