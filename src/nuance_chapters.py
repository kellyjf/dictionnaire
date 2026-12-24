"""Stable chapter IDs. Zero represents groups awaiting classification."""
CHAPTERS = (
    'À classer', 'Émotions et sentiments', 'Caractère et comportement',
    'Pensée et connaissance', 'Parole et communication', 'Relations humaines',
    'Actions et changements', 'Perception et apparence', 'Corps et santé',
    'Société, travail et institutions', 'Nature et environnement',
    'Objets et vie quotidienne', 'Temps, espace et quantité',
)

SCHEMA = """CREATE TABLE IF NOT EXISTS chapitres_nuances(
    groupe_id INTEGER PRIMARY KEY REFERENCES groupes(id) ON DELETE CASCADE,
    chapitre INTEGER NOT NULL CHECK(chapitre BETWEEN 0 AND 12))"""


def assign(db, gid, chapter):
    db.execute(SCHEMA)
    db.execute('INSERT OR REPLACE INTO chapitres_nuances VALUES (?,?)', (gid, chapter))
