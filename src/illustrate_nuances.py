"""Generate missing Nuances pictures. Budget is cumulative across resumptions."""
import argparse
import base64
import fcntl
import json
import os
import tempfile
import time
from decimal import Decimal
from pathlib import Path

from openai import OpenAI, RateLimitError, BadRequestError
from booklet_dialog import selection
from credentials import api_key
from nuance_view import Catalogue, PICTURES, QImage

MODEL = 'gpt-image-2.5-flare'
LEDGER = PICTURES.parent / 'nuance-images.jsonl'


def queue(cat, blocked, checked_first):
    remaining = {g.id: g for g in cat.groups.values()
                 if g.id not in blocked and not g.picture.exists()}
    while remaining:
        checked = selection(cat.path) if checked_first else set()
        gid = next((i for i in remaining if i in checked), next(iter(remaining)))
        group = remaining.pop(gid)
        if not group.picture.exists():
            yield group, gid in checked


def teaching_prompt(group, scenes):
    return ("Planche pédagogique horizontale pour un dictionnaire de français. "
            "Gouache sur papier ivoire, contours fins à l’encre. Une vignette par mot, "
            "de gauche à droite. Sous chaque scène inscrire uniquement le mot exact, "
            "en minuscules avec ses accents. Aucun autre texte. Légendes dans cet ordre : "
            + " | ".join(group.terms()) + "\n" + scenes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--budget', type=Decimal, required=True)
    parser.add_argument('--count', type=int)
    parser.add_argument('--retry-prompts', type=Path,
                        help='Retry only missing, previously blocked groups listed in a JSON object of ID to scenes')
    parser.add_argument('--checked-first', action='store_true',
                        help='Prioritize saved Livret checkmarks before each request')
    parser.add_argument('--quality', choices=['low', 'medium', 'high'], default='medium')
    args = parser.parse_args()
    cat = Catalogue()
    cat.reload()
    if cat.error:
        raise SystemExit(cat.error)
    PICTURES.mkdir(parents=True, exist_ok=True)
    with LEDGER.open('a+') as log, OpenAI(api_key=api_key(), max_retries=0, timeout=240) as client:
        fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        log.seek(0)
        records = [json.loads(line) for line in log]
        spent = sum(row['delta_usd_micro'] for row in records)
        blocked = {row['group'] for row in records if row['status'] == 'blocked'}
        scenes = {}
        if args.retry_prompts:
            scenes = json.loads(args.retry_prompts.read_text(encoding='utf-8'))
            if not isinstance(scenes, dict) or not all(isinstance(v, str) and v.strip() for v in scenes.values()):
                parser.error('Expected a JSON object of group IDs to nonempty scene descriptions')
            eligible = {gid for gid in blocked if str(gid) in scenes}
            blocked = set(cat.groups) - eligible
        for index, (group, checked) in enumerate(queue(cat, blocked, args.checked_first)):
            if args.count is not None and index >= args.count:
                break
            prompt = (teaching_prompt(group, scenes[str(group.id)]) if args.retry_prompts
                      else group.image_prompt())
            # Keep a conservative allowance for an interrupted or unmetered call.
            reserve = 500000
            if spent + reserve > args.budget * 1000000:
                print('Budget limit', spent / 1000000)
                break

            def record(delta, **details):
                print(json.dumps(dict(group=group.id, model=MODEL, quality=args.quality,
                                      delta_usd_micro=delta, **details)), file=log, flush=True)
                os.fsync(log.fileno())

            print('Generating', group.id, group.title, '· Livret' if checked else '', flush=True)
            record(reserve, status='pending')
            for attempt in range(4):
                try:
                    response = client.images.generate(
                        model=MODEL, prompt=prompt, n=1, output_format='png',
                        size='1536x768', quality=args.quality)
                    break
                except RateLimitError:
                    if attempt == 3:
                        raise
                    time.sleep(60)
                except BadRequestError as exc:
                    if exc.code != 'moderation_blocked':
                        raise
                    record(0, status='blocked')
                    spent += reserve
                    print(group.id, 'blocked', flush=True)
                    response = None
                    break
            if response is None:
                continue
            usage = response.usage
            cost = usage.input_tokens * 5 + usage.output_tokens * 30
            spent += cost
            record(cost - reserve, status='billed', usage=usage.model_dump(), cost=cost)
            data = base64.b64decode(response.data[0].b64_json, validate=True)
            if QImage.fromData(data).isNull():
                raise ValueError('Invalid PNG')
            with tempfile.NamedTemporaryFile(dir=PICTURES) as tmp:
                tmp.write(data)
                tmp.flush()
                try:
                    os.link(tmp.name, group.picture)
                except FileExistsError:
                    print(group.id, 'kept existing image', flush=True)
            print(group.id, group.title, cost / 1000000, 'total', spent / 1000000, flush=True)


if __name__ == '__main__':
    main()
