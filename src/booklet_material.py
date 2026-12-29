"""Collect printable dictionary text before the Nuances export thread starts."""
from collections import defaultdict
from dataclasses import dataclass

import dictionary_expressions
from nuance_format import lemma
from nuances import key


@dataclass(frozen=True)
class MemberMaterial:
    expressions: tuple = ()
    collocations: tuple = ()


def collect(db, groups, *, expressions=False, collocations=False, aliases=None):
    """Match whole headwords first, then unambiguous dictionary aliases."""
    if not (expressions or collocations):
        return {}
    wanted = {key(lemma(term)) for group in groups for term in group.terms()}
    headwords = {lid: key(word) for lid, word in db.execute('SELECT id,lemme FROM lexemes')}
    links = defaultdict(set)
    for lid, word in headwords.items():
        if word in wanted:
            links[word].add(lid)
    missing = wanted - links.keys()
    if missing and aliases:
        candidates = defaultdict(set)
        for form, ids in aliases.items():
            name = key(form)
            if name in missing:
                candidates[name].update(ids)
        for name, ids in candidates.items():
            if len({headwords.get(lid) for lid in ids}) == 1:
                links[name] = ids

    selected = {lid for ids in links.values() for lid in ids}
    phrases = defaultdict(list)
    if expressions:
        for entry in dictionary_expressions.entries(db, dictionary_expressions.personal(db)):
            for lid in entry.words:
                if lid in selected:
                    phrases[lid].append((entry.phrase, entry.definition, entry.example))

    combinations = defaultdict(list)
    if collocations:
        # Use both indexes. Le Robert's article fragments have their own constructions.
        for lid in selected:
            combinations[lid] = [text for text, in db.execute("""
                SELECT expression FROM collocations WHERE lexeme_id=?
                UNION ALL
                SELECT c.expression FROM sens s JOIN collocations c ON c.sens_id=s.id
                WHERE s.lexeme_id=?""", (lid, lid))]

    result = {}
    for name, ids in links.items():
        rows = []
        words = {}
        for lid in sorted(ids):
            rows.extend(phrases[lid])
            for text in combinations[lid]:
                text = ' '.join(text.split())
                if text:
                    words.setdefault(key(text), text)
        result[name] = MemberMaterial(tuple(sorted(rows, key=lambda row: key(row[0]))),
                                      tuple(words[k] for k in sorted(words)))
    return result


def group_material(group, material):
    """Retain group order and label a shared expression with all of its members."""
    rows = {}
    lists = []
    for term in group.terms():
        member = material.get(key(lemma(term)))
        if member:
            for row in member.expressions:
                rows.setdefault(row, []).append(term)
            if member.collocations:
                lists.append((term, ', '.join(member.collocations)))
    return rows, lists
