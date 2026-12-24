"""Fill missing English summaries with Luna. The budget includes prior Luna translations."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from decimal import Decimal
import json
import sqlite3

from openai import OpenAI
from pydantic import BaseModel

from credentials import api_key
from lexeme import output_format
from nuances import DB, SCHEMA, TRANSLATOR, TRANSLATE, luna_cost


class Translation(BaseModel, extra='forbid'):
    id: int
    english: str


class Batch(BaseModel, extra='forbid'):
    translations: list[Translation]


def missing(db):
    return dict(db.execute("""SELECT f.groupe_id, f.texte FROM explications f
        LEFT JOIN explications_en e USING(groupe_id)
        WHERE trim(f.texte)<>'' AND trim(coalesce(e.texte,''))='' ORDER BY f.groupe_id"""))


def store(db, texts, response, call, reserve):
    cost = luna_cost(response.usage) if response.usage else reserve
    rows = []
    if response.status == 'completed':
        try:
            parsed = Batch.model_validate_json(response.output_text).translations
            if [t.id for t in parsed] == list(texts):
                rows = [(t.id, t.english.strip()) for t in parsed if t.english.strip()
                        and t.english.strip() != texts[t.id]]
        except ValueError:
            pass
    saved = 0
    with db:
        db.execute('UPDATE appels SET modele=?,reponse=?,statut=?,cout_micro_usd=? WHERE id=?',
                   (response.model, response.model_dump_json(), response.status, cost, call))
        for gid, english in rows:
            saved += db.execute("""INSERT INTO explications_en(groupe_id,texte,appel_id)
                SELECT groupe_id,?,? FROM explications WHERE groupe_id=? AND texte=?
                ON CONFLICT(groupe_id) DO UPDATE SET texte=excluded.texte,appel_id=excluded.appel_id
                WHERE trim(explications_en.texte)=''""", (english,call,gid,texts[gid])).rowcount
    return saved, cost


def translate(db, budget, count=None, batch=8, workers=5):
    db.executescript(SCHEMA)
    todo = list(missing(db).items())[:count]
    spent = db.execute("""SELECT coalesce(sum(cout_micro_usd),0) FROM appels
        WHERE modele LIKE 'gpt-6-luna%' AND demande LIKE '{"summaries":%'""").fetchone()[0]
    print(len(todo), 'pending', f'used/reserved ${spent/1e6:.6f}', flush=True)
    if not todo or spent >= budget:
        return
    running = {}
    completed = 0
    with OpenAI(api_key=api_key(), max_retries=0, timeout=150) as client, ThreadPoolExecutor(workers) as pool:
        while todo or running:
            while todo and len(running) < workers:
                pack = dict(todo[:batch])
                req = dict(model=TRANSLATOR, store=False, service_tier='default', text=output_format(Batch),
                           instructions=TRANSLATE + ' Translate each summary independently. Return one translation per ID, in order.',
                           input=json.dumps({'summaries': pack}, ensure_ascii=False),
                           max_output_tokens=600 + 300*len(pack))
                # Upper bound on input tokens from UTF-8 bytes plus message framing.
                reserve = (len(json.dumps(req).encode())+1000+9)//10 + req['max_output_tokens']//2
                if spent + reserve > budget:
                    break
                with db:
                    call = db.execute("""INSERT INTO appels(modele,demande,statut,cout_micro_usd)
                        VALUES(?,?,'en cours',?)""", (TRANSLATOR,req['input'],reserve)).lastrowid
                spent += reserve
                del todo[:len(pack)]
                running[pool.submit(client.responses.create, **req)] = (pack, call, reserve)
            if not running:
                break
            job = next(as_completed(running))
            pack, call, reserve = running.pop(job)
            try:
                response = job.result()
            except Exception as exc:
                with db:
                    db.execute("UPDATE appels SET statut='erreur' WHERE id=?", (call,))
                print(call, type(exc).__name__, flush=True)
                todo.clear()
                continue
            saved, cost = store(db, pack, response, call, reserve)
            spent += cost - reserve
            completed += saved
            print(call, response.status, completed, 'saved', f'used/reserved ${spent/1e6:.6f}', flush=True)
    print('Remaining:', len(missing(db)), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget', type=Decimal, default=Decimal(0))
    parser.add_argument('--count', type=int)
    parser.add_argument('--batch', type=int, default=8)
    parser.add_argument('--workers', type=int, default=5)
    args = parser.parse_args()
    if (not args.budget.is_finite() or args.budget < 0 or min(args.batch, args.workers) < 1
            or (args.count is not None and args.count < 1)):
        parser.error('Expected a nonnegative budget and positive counts.')
    with closing(sqlite3.connect(DB.as_uri()+'?mode=rw', uri=True, timeout=30)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        translate(db, int(args.budget*1000000), args.count, args.batch, args.workers)
