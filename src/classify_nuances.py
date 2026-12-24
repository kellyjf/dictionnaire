"""Propose chapters for the original catalogue, then import reviewed assignments."""
import argparse
from contextlib import closing
import json
import sqlite3

from openai import OpenAI
from pydantic import BaseModel

from credentials import api_key
from lexeme import output_format
from library_db import ROOT
from nuances import DB, luna_cost
from nuance_chapters import CHAPTERS, SCHEMA

OUT = ROOT / 'exports' / 'chapters'
BUDGET = 100_000


class Choice(BaseModel, extra='forbid'):
    id: int
    chapter: int


class Batch(BaseModel, extra='forbid'):
    choices: list[Choice]


def pending(db):
    known = set()
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='chapitres_nuances'").fetchone():
        known = {r[0] for r in db.execute('SELECT groupe_id FROM chapitres_nuances')}
    rows = {}
    for gid, title, word in db.execute("""SELECT g.id,g.titre,m.mot FROM groupes g
            JOIN mots m ON g.id=m.groupe_id ORDER BY g.id,m.position"""):
        if gid not in known:
            terms = rows.setdefault(gid, [title])
            if word != title:
                terms.append(word)
    return rows


def propose(rows):
    OUT.mkdir(parents=True, exist_ok=True)
    spent = 0
    results = {}
    for path in OUT.glob('batch-*.json'):
        saved = json.loads(path.read_text())
        spent += saved['cost']
        for gid, result in saved.get('results', {}).items():
            if rows.get(int(gid)) == result[1]:
                results[gid] = result
    if not rows:
        print('No unassigned groups.')
        return
    todo = [gid for gid in rows if str(gid) not in results]
    for i in range(0, len(todo), 40):
        pack = {gid: rows[gid] for gid in todo[i:i+40]}
        req = dict(model='gpt-6-luna', store=False, service_tier='default',
                   instructions='Classify each French synonym group by its shared meaning for a thematic learner dictionary. '
                   'Return one id and chapter number per group in input order. Use only these chapters: '
                   + json.dumps(dict(enumerate(CHAPTERS[1:], 1)), ensure_ascii=False),
                   input=json.dumps(pack, ensure_ascii=False), max_output_tokens=3000,
                   text=output_format(Batch))
        reserve = (len(json.dumps(req).encode())+2009)//10 + 1500
        if spent + reserve > BUDGET:
            raise SystemExit('Budget reached')
        path = OUT / f'batch-{len(list(OUT.glob("batch-*.json")))+1:04d}.json'
        record = dict(request=req, cost=reserve)
        with OpenAI(api_key=api_key(), max_retries=0, timeout=150) as client:
            with path.open('x') as f:
                json.dump(record, f)
            answer = client.responses.create(**req)
        record.update(response=answer.model_dump(mode='json'), cost=luna_cost(answer.usage) if answer.usage else reserve)
        path.write_text(json.dumps(record))
        chosen = Batch.model_validate_json(answer.output_text).choices
        if [c.id for c in chosen] != list(pack) or not all(1 <= c.chapter < len(CHAPTERS) for c in chosen):
            raise ValueError('Inspect batch before retrying')
        record['results'] = {str(c.id): [c.chapter, pack[c.id]] for c in chosen}
        path.write_text(json.dumps(record))
        results.update(record['results'])
        spent += record['cost']
        print(len(results), f'used/reserved ${spent/1e6:.6f}', flush=True)
    (OUT/'proposals.json').write_text(json.dumps(results, ensure_ascii=False, indent=1))


def apply_review(db, reviewed):
    with db:
        db.execute('BEGIN IMMEDIATE')
        rows = pending(db)
        db.execute(SCHEMA)
        for gid, (chapter, terms) in reviewed.items():
            if rows.get(int(gid)) != terms or chapter not in range(1, len(CHAPTERS)):
                raise ValueError(f'Changed or invalid group {gid}')
            db.execute('INSERT INTO chapitres_nuances VALUES (?,?)', (int(gid), chapter))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['propose', 'apply'])
    args = parser.parse_args()
    with closing(sqlite3.connect(DB)) as db:
        if args.action == 'propose':
            propose(pending(db))
        else:
            apply_review(db, json.loads((OUT/'reviewed.json').read_text()))
