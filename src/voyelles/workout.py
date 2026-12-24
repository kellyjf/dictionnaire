"""Plan a short session from local listening and production results."""
from collections import Counter, defaultdict
from datetime import date
import random
from typing import NamedTuple


class Round(NamedTuple):
    phase: str
    skill: str
    pair: str
    target: str
    words: dict


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS vowel_attempts(
            id INTEGER PRIMARY KEY, day TEXT DEFAULT (date('now','localtime')),
            skill TEXT, target TEXT, heard TEXT, source TEXT, f1 REAL, f2 REAL);
        CREATE INDEX IF NOT EXISTS vowel_history ON vowel_attempts(skill,target,source,id);
        CREATE TABLE IF NOT EXISTS workout_options(
            id INTEGER PRIMARY KEY, minutes INTEGER, threshold INTEGER, streak INTEGER);
        CREATE TABLE IF NOT EXISTS workout_scores(
            session TEXT, day TEXT, skill TEXT, pair TEXT, hits INTEGER, total INTEGER,
            PRIMARY KEY(session,skill,pair));
    """)


def priorities(db, pairs, threshold, streak, today):
    # The original drill log records target and nearest vowel, not the pair.
    # Use its specific confusions as a prior until we have workout data.
    misses = Counter()
    for target, heard, count in db.execute("""
            SELECT target,heard,sum(attempts) FROM drill_counts
            WHERE target<>heard GROUP BY target,heard"""):
        misses[frozenset((target, heard))] += count
    history = defaultdict(list)
    for skill, pair, day, hits, total in db.execute("""
            SELECT skill,pair,day,hits,total FROM workout_scores
            ORDER BY session DESC"""):
        history[skill, pair].append((date.fromisoformat(day), hits/total))
    weights = {}
    for skill in ('Listen', 'Speak'):
        for pair in pairs:
            records = history[skill, pair]
            if not records:
                prior = min(4, misses[frozenset(pair)]) if skill == 'Speak' else 0
                weights[skill, pair] = 1.5 + prior
                continue
            successes = 0
            for _, accuracy in records:
                if accuracy*100 < threshold:
                    break
                successes += 1
            interval = 2**min(5, successes//streak)
            days = (today-records[0][0]).days
            recent = records[:5]
            error = 1 - sum(score for _, score in recent)/len(recent)
            weights[skill, pair] = (1 + 4*error) * (.15 if interval > 1 and days < interval else 1)
    return weights


def plan(db, pairs, minutes=10, threshold=80, streak=3, rng=random, today=None):
    weights = priorities(db, pairs, threshold, streak, today or date.today())
    ranked = list(weights)
    rng.shuffle(ranked)
    ranked.sort(key=weights.get)
    # Budget ~15 seconds per prompt. Never interrupt a recording to end a phase.
    count = max(10, minutes*4)
    assessment = max(2, count//6)
    mixed = max(2, count//4)
    focus = count - 3 - assessment - mixed
    rounds = []

    def add(phase, skill, pair):
        words = dict(zip(pair, rng.choice(pairs[pair])))
        rounds.append(Round(phase, skill, pair, rng.choice(pair), words))

    warm = []
    # Prefer familiar pairs that are due, ahead of recently mastered ones.
    for skill, pair in sorted(ranked, key=lambda key: weights[key] < 1):
        if pair not in warm:
            warm.append(pair)
            add('Warm-up', skill, pair)
        if len(warm) == 3:
            break
    for i in range(focus):
        skill = ('Listen', 'Speak')[i % 2]
        weak = [pair for kind, pair in ranked if kind == skill][-3:]
        pair = rng.choices(weak, weights=[weights[skill, p] for p in weak])[0]
        add('Focus', skill, pair)
    for i in range(mixed):
        skill = ('Speak', 'Listen')[i % 2]
        add('Mixed review', skill, rng.choice(list(pairs)))
    for i in range(assessment):
        skill = ('Listen', 'Speak')[i % 2]
        add('Assessment', skill, rng.choice([r.pair for r in rounds if r.phase == 'Focus' and r.skill == skill]))
    return rounds


def attempt(skill, target, heard, source='', point=None):
    f1, f2 = (None, None) if point is None else map(float, point)
    return ('INSERT INTO vowel_attempts(skill,target,heard,source,f1,f2) VALUES(?,?,?,?,?,?)',
            (skill, target, heard, source, f1, f2))


def weak_plan(db, pairs, threshold=80, streak=3, rng=random):
    weights = priorities(db, pairs, threshold, streak, date.today())
    result = []
    for skill in ('Listen', 'Speak'):
        # Include recent guided drills even after a pair has workout scores.
        for pair in pairs:
            results = db.execute("""SELECT target<>heard FROM vowel_attempts
                WHERE skill=? AND target IN (?,?) AND heard IN (?,?)
                ORDER BY id DESC LIMIT 20""", (skill, *pair, *pair)).fetchall()
            if results:
                weights[skill, pair] += 3 * sum(row[0] for row in results)/(len(results)+2)
        ranked = list(pairs)
        rng.shuffle(ranked)
        ranked.sort(key=lambda pair: weights[skill, pair], reverse=True)
        # Target the most troublesome direction first, then test the reverse.
        focus = ranked[0]
        recent = db.execute("""SELECT target,heard FROM vowel_attempts WHERE skill=?
            AND target IN (?,?) AND heard IN (?,?) ORDER BY id DESC LIMIT 30""",
            (skill, *focus, *focus)).fetchall()
        errors = Counter(t for t, h in recent if t != h)
        if not recent and skill == 'Speak':
            errors.update(dict(db.execute("""SELECT target,sum(attempts) FROM drill_counts
                WHERE target IN (?,?) AND heard IN (?,?) AND target<>heard GROUP BY target""",
                (*focus, *focus))))
        target = max(rng.sample(focus, 2), key=lambda v: errors[v] / (1 + sum(t == v for t,h in recent)))
        words = rng.sample(pairs[focus], 2)
        review = rng.choice(ranked[-3:])
        for pair, sound, example, phase in [
                (focus, target, words[0], 'Focus'),
                (ranked[1], rng.choice(ranked[1]), rng.choice(pairs[ranked[1]]), 'Focus'),
                (focus, focus.replace(target, ''), words[1], 'Focus'),
                (review, rng.choice(review), rng.choice(pairs[review]), 'Review')]:
            result.append(Round(phase, skill, pair, sound, dict(zip(pair, example))))
    # Interleave skills and space out the two directions of each focus pair.
    return [result[i] for i in (0, 5, 1, 4, 2, 7, 3, 6)]


def report(scores, previous=None):
    lines = []
    for skill in ('Listen', 'Speak', 'Assessment'):
        items = [(r, hit) for r, hit in scores if r.skill == skill or r.phase == skill]
        if items:
            lines.append(f'{skill}   {sum(hit for _,hit in items)}/{len(items)}')
    mistakes = Counter((r.skill, r.pair) for r, hit in scores if not hit)
    if mistakes:
        (skill, pair), _ = mistakes.most_common(1)[0]
        lines.append(f'Practise next   {skill} /{pair[0]}/ vs /{pair[1]}/')
    if scores and previous is not None:
        current = sum(hit for _,hit in scores)/len(scores)
        lines.append(f'{(current-previous)*100:+.0f} pts vs previous workout')
    return '     ·     '.join(lines) or 'No scored prompts.'
