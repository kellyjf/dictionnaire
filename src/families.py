"""Export attributed FLDB etymologies without modifying either database."""
import argparse
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
from html import escape
from itertools import groupby
from urllib.parse import quote
import json
from pathlib import Path
import sqlite3
from library_db import DB, consolidated

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'exports/etymologies.json'
# These are labels in the Wiktionnaire etymology templates, not roots.
LABELS = set('univerbation syncope apocope aphérèse dérivation composition emprunt '
             'suffixe préfixe mot-valise métathèse contraction ellipse diminutif '
             'latin grec ancien français populaire substantivation antonomase'.split())


def export(source, output=OUTPUT):
    records = defaultdict(list)
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        rows = db.execute("""
            SELECT a.id,l.lemme,l.categorie,a.source_url,e.field,e.payload_json
            FROM enr_etymology_account a JOIN lexemes l ON l.id=a.lexeme_id
            JOIN enr_etymology_projection p ON p.account_id=a.id
            JOIN enr_assertion e ON e.id=p.assertion_id
            WHERE p.disposition='projected' AND e.field IN ('etymology_texts','etymology_links')
            ORDER BY a.id,p.position""")
        for _, group in groupby(rows, key=lambda row: row[0]):
            texts, links, untagged = [], [], []
            for _, lemma, category, url, field, raw in group:
                value = json.loads(raw)
                if field == 'etymology_texts':
                    if value and value not in texts:
                        texts.append(value)
                else:
                    target, _, language = value[1].partition('#')
                    if (language in ('fr', '') and target and not target.startswith('-')
                            and not target.endswith('-') and target.casefold() not in LABELS
                            and target != lemma and target not in links):
                        (links if language else untagged).append(target)
            for target in untagged:
                if target not in links and any(f'« {target} »' in t for t in texts):
                    links.append(target)
            record = [category, url, texts, links]
            if texts and record not in records[lemma]:
                records[lemma].append(record)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix('.json.tmp')
    temp.write_text(json.dumps(records, ensure_ascii=False), encoding='utf8')
    temp.replace(output)
    return len(records)


@lru_cache(maxsize=1)
def read(path, stamp):
    if path == DB:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            records = {word: json.loads(data) for word, data in
                       db.execute('SELECT lemme,notices FROM etymologies')}
    else:
        records = json.loads(path.read_text(encoding='utf8'))
    reverse = defaultdict(set)
    for word, accounts in records.items():
        for _, _, _, links in accounts:
            for target in links:
                reverse[target].add(word)
    return records, reverse


def lookup(lemma, category, path=None):
    if path is None:
        path = DB if consolidated() else OUTPUT
    try:
        records, reverse = read(path, 0 if path == DB else path.stat().st_mtime_ns)
    except (OSError, ValueError):
        return [], {}
    accounts = [r for r in records.get(lemma, ()) if r[0] == category]
    related = {}
    for _, _, _, links in accounts:
        for target in links:
            related[target] = 'Cité dans la notice'
    for word in sorted(reverse.get(lemma, ())):
        related.setdefault(word, 'Cite ' + lemma)
    for _, _, _, links in accounts:
        for target in links:
            for word in sorted(reverse.get(target, ())):
                if word != lemma:
                    related.setdefault(word, 'Lien commun possible · ' + target)
    return accounts, related


def render(db, accounts, related, aliases):
    from sense_view import table
    from interface_language import ui
    parts = []
    for _, url, texts, _ in accounts:
        parts.extend('<p>' + escape(text) + '</p>' for text in texts)
        if url and url.startswith('https://fr.wiktionary.org/'):
            parts.append(f'<a href="{escape(url)}">Wiktionnaire ↗</a> · via Wiktextract/Kaikki et FLDB')
    rows = []
    for word, reason in related.items():
        ids = aliases.get(word.casefold())
        if not ids and reason.startswith('Lien commun'):
            continue
        gloss = db.execute('SELECT definition FROM sens WHERE lexeme_id=? ORDER BY numero LIMIT 1',
                           (min(ids),)).fetchone() if ids else None
        link = f'<a href="word:{quote(word)}">{escape(word)}</a>'
        rows.append((link, escape(ui(reason)), escape(gloss[0]) if gloss else '—'))
        if len(rows) == 50:
            break
    if rows:
        parts.append(ui('<p>Les renvois entre notices sont des pistes à vérifier.</p>'))
        parts.append(table((ui('Mot'), ui('Lien'), ui('Premier sens')), (23, 32, 45), rows))
    return ''.join(parts)


if __name__ == '__main__':
    from load import SOURCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    print(export(parser.parse_args().source), 'lemmes ·', OUTPUT)
