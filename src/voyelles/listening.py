"""Local listening assessment and spaced minimal-pair review."""
from collections import Counter
import random
import time


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS listening_progress(
        contrast TEXT, word TEXT, ipa TEXT, attempts INTEGER, hits INTEGER,
        streak INTEGER, due INTEGER, PRIMARY KEY(contrast,word,ipa))""")


def result(contrast, word, correct, now=None):
    now = int(time.time()) if now is None else now
    return ("""INSERT INTO listening_progress VALUES(?,?,?,1,?,?,?)
        ON CONFLICT(contrast,word,ipa) DO UPDATE SET
        attempts=attempts+1, hits=hits+excluded.hits,
        streak=CASE WHEN excluded.hits THEN streak+1 ELSE 0 END,
        due=CASE WHEN excluded.hits THEN ?+86400*CASE streak
            WHEN 0 THEN 1 WHEN 1 THEN 3 WHEN 2 THEN 7 WHEN 3 THEN 14 ELSE 30 END
            ELSE ? END""", (contrast, word.word, word.ipa, int(correct), int(correct),
                             now+86400*int(correct), now, now))


def plan(db, groups, assessment, rng=random, now=None):
    """Return (index in filtered groups, target index) without repeating a group."""
    now = time.time() if now is None else now
    history = {}
    attempts, errors = Counter(), Counter()
    for contrast, word, ipa, total, hits, streak, due in db.execute(
            'SELECT contrast,word,ipa,attempts,hits,streak,due FROM listening_progress'):
        history[contrast, word, ipa] = (streak, due)
        attempts[contrast] += total
        errors[contrast] += total-hits
    candidates = []
    for i, (kind, contrast, words) in enumerate(groups):
        for j, word in enumerate(words):
            key = (contrast, word.word, word.ipa)
            progress = history.get(key)
            if not assessment and progress and progress[1] > now:
                continue
            # Alternate missed words with fresh examples of the same contrast.
            priority = 2 if progress and not progress[0] else 1 if progress else 0
            weakness = errors[contrast]/(attempts[contrast]+2)
            candidates.append((i, j, kind, contrast, key, priority, weakness))
    rng.shuffle(candidates)
    chosen = []
    used, targets = set(), set()
    categories, sounds = Counter(), Counter()
    for turn in range(30 if assessment else 10):
        def rank(item):
            i, j, kind, contrast, key, priority, weakness = item
            if assessment:
                return (-categories[kind], -sounds[contrast], key not in history)
            return (priority if turn % 2 == 0 else int(not priority),
                    weakness/(1+sounds[contrast]), -sounds[contrast])
        best = max((item for item in candidates if item[0] not in used and item[4] not in targets),
                   key=rank, default=None)
        if best is None:
            break
        i, j, kind, contrast, key, _, _ = best
        chosen.append((i, j))
        used.add(i)
        targets.add(key)
        categories[kind] += 1
        sounds[contrast] += 1
    return chosen
