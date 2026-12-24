"""One fixed, review-only Luna pilot. Keep OCR and generated material separate."""
import argparse
from html import escape
import json
import sqlite3

from openai import OpenAI
from pydantic import BaseModel

from credentials import api_key
from lexeme import output_format
from library_db import DB, ROOT
from nuances import luna_cost

# Manually screened for OCR errors and a mix of grammatical constructions.
IDS = (2114,3171,8456,10570,34881,39109,57078,68705,89845,88788,
       21140,25368,26425,50736,79275,94073,130011,6499,11931,17654,
       27354,37054,52089,53932,94575,102141,15908,19594,119441,133182)
OUT = ROOT / 'exports' / 'robert_luna'
LIMIT = 50_000  # microdollars, cumulative for this pilot


class Example(BaseModel, extra='forbid'):
    id: int
    sentence: str


class Trial(BaseModel, extra='forbid'):
    examples: list[Example]


def sample(db):
    db.row_factory = sqlite3.Row
    rows = [dict(r) for r in db.execute(f"""SELECT c.id, a.lemme, a.entete, c.construction,
        c.expression, c.page_pdf FROM collocations_robert c JOIN articles_robert a ON a.id=c.article_id
        WHERE c.id IN ({','.join('?' for _ in IDS)}) AND trim(coalesce(c.exemple,''))=''
        ORDER BY c.id""", IDS)]
    if len(rows) != len(IDS):
        raise ValueError('Pilot rows changed or examples already present. Review the sample first.')
    return rows


def example_request(rows):
    return dict(model='gpt-6-luna', store=False, service_tier='default',
        instructions="""Write one original, natural French sentence per row in ID order for a learner.
Use BOTH the exact noun (lemme) and the partner (expression) in the given syntactic relationship.
Respect the sense in entete despite OCR noise. Inflect verbs, nouns and adjectives naturally.
Give concrete context that clarifies meaning, about 9 to 18 words. Vary situations and structures.
Do not quote a source. If the pair is corrupt or unnatural return an empty sentence.""",
        input=json.dumps(rows, ensure_ascii=False), text=output_format(Trial), max_output_tokens=4000)


def generate(rows, run=False):
    request = example_request(rows)
    reserve = (len(json.dumps(request).encode()) + 2000 + 9)//10 + request['max_output_tokens']//2
    ledger = OUT.with_suffix('.json')
    if not ledger.exists():
        if not run:
            raise SystemExit('No pilot receipt. Use --run only with approval for the $0.05 pilot.')
        if reserve > LIMIT:
            raise ValueError('Pilot exceeds budget')
        record = dict(request=request, reserved_micro_usd=reserve)
        with OpenAI(api_key=api_key(), max_retries=0, timeout=150) as client:
            with ledger.open('x') as f:
                json.dump(record, f)
            response = client.responses.create(**request)
        record.update(response=response.model_dump(mode='json'),
                      cost_micro_usd=luna_cost(response.usage) if response.usage else reserve,
                      text=response.output_text)
        tmp = ledger.with_suffix('.tmp')
        tmp.write_text(json.dumps(record, ensure_ascii=False))
        tmp.replace(ledger)
    record = json.loads(ledger.read_text())
    if record['request']['input'] != request['input'] or 'text' not in record:
        raise ValueError('Review the existing pilot receipt before any further calls.')
    print('Used/reserved $%.6f' % (record['cost_micro_usd']/1e6))
    return Trial.model_validate_json(record['text']).examples


# Editorial notes on this run, separate from Luna's verbatim output.
NOTES = {
    25368: "Accord à corriger. Au sens de récit autobiographique, mémoires est masculin pluriel. "
           "Suggestion → Dans ses mémoires publiés après sa mort, le ministre livre une confession posthume.",
    26425: "Le soupçon est exprimé deux fois. Suggestion → Les enquêteurs ont découvert une connexion "
           "douteuse entre les deux sociétés.",
    89845: "La chronologie rend le départ peu clair. Suggestion → "
           "« Chaque jour de traversée, Nora s’éloignait un peu plus de son pays natal. »",
    102141: "Le contexte sanitaire évoque une procédure. Pour illustrer un traité, préférer "
            "« Le protocole entrera en vigueur dès que les deux pays l’auront ratifié. »",
}


def review(rows, examples):
    if [e.id for e in examples] != [r['id'] for r in rows]:
        raise ValueError('Mismatched response IDs')
    html = """<!doctype html><html lang="fr"><meta charset="utf-8"><title>Collocations · Luna</title>
<style>body{font:17px/1.55 system-ui;max-width:1100px;margin:3em auto;padding:0 4%}
table{border-collapse:collapse;width:100%}td,th{padding:12px;text-align:left}
th{position:sticky;top:0;background:#175953;color:white}tr:nth-child(even){background:#edf6f4}
small{color:#526775}b{color:#155c58}@media print{th{position:static}tr{break-inside:avoid}}</style>
<h1>Collocations · Essai Luna</h1><p>Exemples créés par gpt-6-luna, à vérifier.
Les pages renvoient aux constructions relevées dans le PDF, pas aux phrases générées.</p>
<table><tr><th>Construction<th>Partenaire<th>Exemple proposé<th>PDF</tr>"""
    for r, e in zip(rows, examples):
        note = f"<br><small>Révision · {escape(NOTES[e.id])}</small>" if e.id in NOTES else ""
        html += (f"<tr><td>{escape(r['construction'])}<br><small>№ {e.id}</small>"
                 f"<td><b>{escape(r['expression'])}</b><td>{escape(e.sentence) or 'À revoir'}{note}"
                 f"<td>{r['page_pdf']}</tr>\n")
    OUT.with_suffix('.html').write_text(html + '</table></html>', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Allow one paid call if no receipt exists')
    args = parser.parse_args()
    OUT.parent.mkdir(exist_ok=True)
    with sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True) as db:
        rows = sample(db)
    review(rows, generate(rows, args.run))
