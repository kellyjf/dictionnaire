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

-- Automatic loading only. Keep the original corpus rankings intact.
CREATE TABLE IF NOT EXISTS load_priority (
    word TEXT PRIMARY KEY REFERENCES frequencies(word),
    content_frequency REAL NOT NULL
);

-- Le Robert is independent of generated senses. Pages are numbered from 1.
CREATE TABLE IF NOT EXISTS pages_robert (
    page_pdf INTEGER PRIMARY KEY,
    texte_ocr TEXT NOT NULL,
    sha256_pdf TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS articles_robert (
    id INTEGER PRIMARY KEY,
    lemme TEXT NOT NULL,
    entete TEXT NOT NULL,
    page_pdf INTEGER NOT NULL REFERENCES pages_robert
);
CREATE INDEX IF NOT EXISTS idx_robert_lemme ON articles_robert(lemme);
CREATE TABLE IF NOT EXISTS collocations_robert (
    id INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles_robert,
    page_pdf INTEGER NOT NULL REFERENCES pages_robert,
    construction TEXT NOT NULL,
    expression TEXT NOT NULL,
    exemple TEXT,
    confiance REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_robert_article ON collocations_robert(article_id);
CREATE VIRTUAL TABLE IF NOT EXISTS recherche_robert USING fts5(
    expression, content='collocations_robert', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

-- One-to-one extensions keep the original lexeme and sense IDs intact.
CREATE TABLE IF NOT EXISTS details_lexemes (
    lexeme_id INTEGER PRIMARY KEY REFERENCES lexemes ON DELETE CASCADE,
    groupe TEXT, auxiliaire TEXT, participe_passe TEXT,
    empreinte TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS details_sens (
    sens_id INTEGER PRIMARY KEY REFERENCES sens ON DELETE CASCADE,
    niveau_cecr TEXT, transitivite TEXT, usage TEXT, region TEXT,
    pronominal INTEGER CHECK(pronominal IN (0,1))
);
CREATE TABLE IF NOT EXISTS traductions (
    id INTEGER PRIMARY KEY,
    sens_id INTEGER NOT NULL REFERENCES sens ON DELETE CASCADE,
    anglais TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_traductions ON traductions(sens_id);
CREATE TABLE IF NOT EXISTS expressions (
    id INTEGER PRIMARY KEY,
    lexeme_id INTEGER NOT NULL REFERENCES lexemes ON DELETE CASCADE,
    expression TEXT NOT NULL, definition TEXT NOT NULL, exemple TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expressions ON expressions(lexeme_id);
CREATE TABLE IF NOT EXISTS variantes_requetes (
    requete TEXT NOT NULL REFERENCES entries(word) ON DELETE CASCADE,
    lexeme_id INTEGER NOT NULL REFERENCES lexemes,
    PRIMARY KEY(requete,lexeme_id)
);
CREATE TABLE IF NOT EXISTS generations (
    id INTEGER PRIMARY KEY,
    requete TEXT NOT NULL REFERENCES entries(word),
    modele TEXT NOT NULL, version_prompt TEXT NOT NULL, reponse_id TEXT,
    duree_s REAL NOT NULL, cout_usd REAL NOT NULL,
    tokens_entree INTEGER, tokens_cache INTEGER, tokens_sortie INTEGER, tokens_raisonnement INTEGER,
    date_creation TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Generated from visuals.txt. Images are cells in external sheets.
CREATE TABLE IF NOT EXISTS categories_visuelles (
    id INTEGER PRIMARY KEY, titre TEXT NOT NULL, anglais TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS images_visuelles (
    id INTEGER PRIMARY KEY,
    categorie_id INTEGER NOT NULL REFERENCES categories_visuelles(id) ON DELETE CASCADE,
    fichier TEXT NOT NULL, cellule INTEGER NOT NULL, rubrique TEXT NOT NULL,
    page_pdf INTEGER NOT NULL, exemple TEXT NOT NULL, api TEXT NOT NULL,
    UNIQUE(fichier, cellule)
);
CREATE TABLE IF NOT EXISTS mots_visuels (
    image_id INTEGER NOT NULL REFERENCES images_visuelles(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, mot TEXT NOT NULL, anglais TEXT NOT NULL,
    cle TEXT NOT NULL, PRIMARY KEY(image_id, position)
);
CREATE INDEX IF NOT EXISTS idx_mots_visuels_cle ON mots_visuels(cle);
