CREATE TABLE IF NOT EXISTS frequencies (
    rank INTEGER PRIMARY KEY,
    word TEXT NOT NULL UNIQUE,
    books REAL NOT NULL,
    films REAL NOT NULL,
    frequency REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
    word TEXT PRIMARY KEY NOT NULL,
    model TEXT NOT NULL,
    cost_usd REAL NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lexemes (
    id INTEGER PRIMARY KEY,
    requete TEXT NOT NULL REFERENCES entries(word) ON DELETE CASCADE,
    lemme TEXT NOT NULL,
    categorie TEXT NOT NULL,
    genre TEXT
);
CREATE INDEX IF NOT EXISTS idx_lemme ON lexemes(lemme);
CREATE INDEX IF NOT EXISTS idx_requete ON lexemes(requete);

CREATE TABLE IF NOT EXISTS sens (
    id INTEGER PRIMARY KEY,
    lexeme_id INTEGER NOT NULL REFERENCES lexemes ON DELETE CASCADE,
    numero INTEGER NOT NULL,
    definition TEXT NOT NULL,
    exemple TEXT NOT NULL,
    registre TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sens ON sens(lexeme_id);

CREATE TABLE IF NOT EXISTS formes_flechies (
    id INTEGER PRIMARY KEY,
    lexeme_id INTEGER NOT NULL REFERENCES lexemes ON DELETE CASCADE,
    forme TEXT NOT NULL,
    genre TEXT,
    nombre TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prononciations (
    id INTEGER PRIMARY KEY,
    lexeme_id INTEGER NOT NULL REFERENCES lexemes ON DELETE CASCADE,
    api TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collocations (
    id INTEGER PRIMARY KEY,
    lexeme_id INTEGER REFERENCES lexemes ON DELETE CASCADE,
    sens_id INTEGER REFERENCES sens ON DELETE CASCADE,
    expression TEXT NOT NULL,
    CHECK ((lexeme_id IS NULL) <> (sens_id IS NULL))
);
CREATE TABLE IF NOT EXISTS relations_lexicales (
    id INTEGER PRIMARY KEY,
    sens_id INTEGER NOT NULL REFERENCES sens ON DELETE CASCADE,
    type_relation TEXT NOT NULL CHECK(type_relation IN ('synonyme','antonyme','quasi-synonyme')),
    terme_cible TEXT NOT NULL,
    nuance TEXT
);
CREATE TABLE IF NOT EXISTS constructions (
    id INTEGER PRIMARY KEY,
    sens_id INTEGER NOT NULL REFERENCES sens ON DELETE CASCADE,
    construction TEXT NOT NULL,
    exemple TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_formes ON formes_flechies(lexeme_id);
CREATE INDEX IF NOT EXISTS idx_api ON prononciations(lexeme_id);
CREATE INDEX IF NOT EXISTS idx_coll_lex ON collocations(lexeme_id);
CREATE INDEX IF NOT EXISTS idx_coll_sens ON collocations(sens_id);
CREATE INDEX IF NOT EXISTS idx_relations ON relations_lexicales(sens_id);
CREATE INDEX IF NOT EXISTS idx_constructions ON constructions(sens_id);
