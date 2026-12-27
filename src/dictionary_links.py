"""Read dictionary relationships and verify local links against their current sources."""
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from difficulty_entries import Heading, entries, read_excerpt
from nuance_format import lemma


def key(text):
    return unicodedata.normalize('NFC', (text or '').strip().casefold()).replace('’', "'")


def fingerprint(*parts):
    return hashlib.sha256(json.dumps([key(p) for p in parts]).encode()).hexdigest()


class ReviewRequired(ValueError):
    """The source is missing, ambiguous or changed since it was displayed."""


@dataclass(frozen=True)
class RelatedWord:
    label: str
    senses: tuple


@dataclass(frozen=True)
class SenseLink:
    member: str
    member_key: str
    sense_id: int
    number: int
    category: str
    definition: str
    evidence: str | None
    saved: str | None
    contrast: tuple

    @property
    def verified(self):
        return bool(self.saved and self.saved == self.evidence)


@dataclass(frozen=True)
class Passage:
    item: Heading
    text: str
    digest: str

    @property
    def identity(self):
        return self.item.book, key(self.item.title), self.item.section


@dataclass(frozen=True)
class Rule:
    id: int
    statement: str
    explanation: str
    status: str
    norm: str

    @property
    def digest(self):
        return fingerprint(self.statement, self.explanation, self.status, self.norm)


@dataclass(frozen=True)
class RuleLink:
    book: str
    heading: str
    section: int
    excerpt_digest: str
    rule_id: int
    rule_digest: str
    state: str


@dataclass(frozen=True)
class GrammarPassage:
    code: str
    book: str
    page: int
    half: str
    printed: str | None
    top: float | None
    bottom: float | None
    topic: str
    topic_id: int


# The topic can start many pages earlier. Always follow the passage's own page.
_LOCATION = """s.code,coalesce(s.short_title,s.title),p.pdf_page,p.pdf_half,p.printed_page,
               ps.y0,ps.y1,t.title,t.id"""
_SOURCE = """JOIN passages ps ON ps.id={}
             JOIN pages p ON p.id=ps.page_id
             JOIN sources s ON s.id=p.source_id
             JOIN topics t ON t.id=ps.topic_id AND t.source_id=s.id"""


class Relationships:
    def __init__(self, db):
        self.db = db
        self.tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.enabled = {'lm_sense_nuance', 'lm_difficulty_rule'} <= self.tables
        self.has_pages = {'passages', 'pages', 'sources', 'topics'} <= self.tables
        path = db.execute('PRAGMA database_list').fetchone()[2]
        self.path = Path(path) if path else None

    def related_words(self, lid, kind):
        groups = {}
        for sid, label in self.db.execute("""
                SELECT s.id,r.terme_cible FROM sens s JOIN relations_lexicales r ON r.sens_id=s.id
                WHERE s.lexeme_id=? AND r.type_relation=? ORDER BY s.numero,s.id,r.id""", (lid,kind)):
            if key(label):
                _, ids = groups.setdefault(key(label), (label, []))
                if sid not in ids:
                    ids.append(sid)
        return [RelatedWord(label, tuple(ids)) for label, ids in groups.values()]

    def synonyms(self, lid):
        return self.related_words(lid, 'synonyme')

    def antonyms(self, lid):
        return self.related_words(lid, 'antonyme')

    def group_senses(self, gid, *, candidates=False):
        """Match member keys within one group. Never use list position as identity."""
        members = defaultdict(list)
        for label, stored in self.db.execute(
                'SELECT mot,cle FROM mots WHERE groupe_id=? ORDER BY position,mot', (gid,)):
            members[key(stored)].append(label)
        contrasts = {}
        if 'contrastes' in self.tables:
            contrasts = {label: (note, example) for label, note, example in self.db.execute(
                'SELECT mot,nuance,exemple FROM contrastes WHERE groupe_id=?', (gid,))}
        saved = {(member, sid): evidence for member, sid, evidence in self.db.execute(
            'SELECT member_key,sense_id,evidence FROM lm_sense_nuance WHERE group_id=?', (gid,))}
        if not saved and not candidates:
            return []
        names = {key(lemma(labels[0])) for labels in members.values()} if candidates else set()
        # Scan normalized spellings only when editing, not while navigating senses.
        lids = [lid for lid, name in self.db.execute('SELECT id,lemme FROM lexemes')
                if key(name) in names] if names else []
        ids = [sid for _, sid in saved]
        sql = f"""SELECT s.id,l.lemme,l.categorie,s.numero,s.definition FROM sens s
                  JOIN lexemes l ON l.id=s.lexeme_id
                  WHERE l.id IN ({','.join('?' for _ in lids)}) OR s.id IN ({','.join('?' for _ in ids)})
                  ORDER BY l.id,s.numero,s.id"""
        senses = self.db.execute(sql, lids + ids).fetchall()
        result = []
        for member in dict.fromkeys([*members, *(m for m, _ in saved)]):
            labels = members.get(member, [])
            label = labels[0] if len(labels) == 1 else member
            unique = len(labels) == 1 and key(label).replace('œ','oe') == member
            for sid, name, category, number, definition in senses:
                prior = saved.get((member, sid))
                matches = unique and key(lemma(label)) == key(name)
                if not prior and not (candidates and matches):
                    continue
                contrast = contrasts.get(label, ())
                evidence = fingerprint(name, category, definition, label, *contrast) if matches else None
                result.append(SenseLink(label, member, sid, number, category, definition, evidence, prior, contrast))
        return result

    def save_senses(self, gid, choices):
        """Apply only explicitly changed checkboxes, rechecking both ends under the lock."""
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            current = set(self.group_senses(gid, candidates=True))
            for row, checked in choices:
                if row not in current or (checked and not row.evidence):
                    raise ReviewRequired()
                ref = (row.sense_id, gid, row.member_key)
                if checked:
                    self.db.execute('''INSERT INTO lm_sense_nuance VALUES (?,?,?,?)
                        ON CONFLICT(sense_id,group_id,member_key) DO UPDATE SET evidence=excluded.evidence''',
                                    (*ref, row.evidence))
                else:
                    self.db.execute('''DELETE FROM lm_sense_nuance
                        WHERE sense_id=? AND group_id=? AND member_key=?''', ref)

    def verified_sense(self, gid, member, sid):
        matches = [row for row in self.group_senses(gid)
                   if row.member_key == member and row.sense_id == sid and row.verified]
        if len(matches) != 1:
            raise ReviewRequired()
        return matches[0]

    def passage(self, book, heading, section, directory):
        matches = [h for h in entries(self.db,book)
                   if key(h.title)==key(heading) and h.section==section]
        if len(matches) != 1:
            raise ReviewRequired()
        item = matches[0]
        # Clip the actual indexed section. A numbered preview alone is not the full text.
        pages = read_excerpt(directory, item)
        text = ' '.join(' '.join(body.split()) for _, body in pages)
        if not text and 'pages_difficultes' in self.tables:
            end = item.end[0] if item.end else item.page
            body = ' '.join(' '.join(r[0].split()) for r in self.db.execute(
                '''SELECT body FROM pages_difficultes WHERE book=? AND page BETWEEN ? AND ?
                   ORDER BY page''', (book, item.page, end)))
            body = unicodedata.normalize('NFC', body).strip()
            start_label = key(item.preview or item.title)
            normalized = key(body)
            start = normalized.find(start_label)
            stop = normalized.find(key(item.next_title), start+len(start_label)) if item.next_title else -1
            if (start >= 0 and normalized.count(start_label) == 1
                    and (not item.next_title or stop >= 0)):
                text = body[start:stop if stop >= 0 else None].strip()
        if not text:
            raise ReviewRequired()
        return Passage(item, text, fingerprint(item.preview, text))

    def rules(self):
        for row in self.db.execute('''SELECT id,statement,coalesce(explanation,''),status,norm_status
                                      FROM rules ORDER BY id'''):
            yield Rule(*row)

    def rule_passages(self):
        locations = defaultdict(list)
        if self.has_pages and 'rule_passages' in self.tables:
            for rid, *fields in self.db.execute(f"""
                    SELECT rp.rule_id,{_LOCATION} FROM rule_passages rp
                    {_SOURCE.format('rp.passage_id')}
                    ORDER BY rp.rule_id, rp.support!='states', rp.passage_id"""):
                locations[rid].append(GrammarPassage(*fields))
        return locations

    def passage_count(self):
        if self.has_pages and 'search_fts' in self.tables:
            return self.db.execute('SELECT count(*) FROM passages').fetchone()[0]
        return 0

    def book_outlines(self):
        """Follow each book's own hierarchy. A chapter need not have any indexed rules."""
        if not {'topics', 'sources', 'pages'} <= self.tables:
            return {}
        fields = {r[1] for r in self.db.execute('PRAGMA table_info(topics)')}
        if not {'parent_id', 'seq', 'number_label', 'start_page_id', 'y'} <= fields:
            return {}
        books = defaultdict(list)
        for parent, number, *fields in self.db.execute("""
                SELECT t.parent_id,t.number_label,s.code,coalesce(s.short_title,s.title),
                       p.pdf_page,p.pdf_half,p.printed_page,t.y,NULL,t.title,t.id
                FROM topics t JOIN sources s ON s.id=t.source_id
                JOIN pages p ON p.id=t.start_page_id AND p.source_id=s.id
                ORDER BY s.id,t.seq,t.id"""):
            target = GrammarPassage(*fields)
            books[target.code].append((parent, number, target))
        return books

    def contents_links(self, topic_id):
        """Use the PDF's original page destinations, excluding OCR-inferred cross-references."""
        targets = defaultdict(list)
        if 'source_refs' in self.tables:
            for page, half, *link in self.db.execute("""
                    SELECT p.pdf_page,p.pdf_half,r.x0,r.y0,r.x1,r.y1,d.pdf_page,d.pdf_half,r.to_y
                    FROM source_refs r JOIN pages p ON p.id=r.from_page_id
                    JOIN pages d ON d.id=r.to_page_id AND d.source_id=p.source_id
                    WHERE r.from_topic_id=? AND r.ref_kind='pdf_link' AND r.resolved=1
                      AND r.x0<r.x1 AND r.y0<r.y1""", (topic_id,)):
                targets[page, half].append(link)
        return targets

    def search_passages(self, query):
        """Use the grammar index for discovery only. Never infer a rule from a text hit."""
        words = re.findall(r'\w+', query)
        if not words or not self.has_pages or 'search_fts' not in self.tables:
            return []
        phrase = '"' + ' '.join(words) + '"*'
        return [GrammarPassage(*row) for row in self.db.execute(f"""
                SELECT {_LOCATION} FROM search_fts
                {_SOURCE.format('search_fts.ref_id')}
                WHERE search_fts MATCH ? AND search_fts.kind='passage'
                ORDER BY rank, ps.id""", (phrase,))]

    def book_pages(self, code):
        """Reading order includes both sides of a spread and single-page covers."""
        return self.db.execute("""SELECT pdf_page,pdf_half,printed_page
            FROM pages JOIN sources s ON s.id=pages.source_id
            WHERE s.code=? ORDER BY pdf_page,pdf_half""", (code,)).fetchall()

    def rule(self, rid):
        row = self.db.execute("""SELECT id,statement,coalesce(explanation,''),status,norm_status
                                FROM rules WHERE id=?""", (rid,)).fetchone()
        if not row:
            raise ReviewRequired()
        return Rule(*row)

    def rule_links(self, item=None, *, rule_id=None):
        if item:
            where, args = 'book=? AND heading=? AND section=?', (item.book, key(item.title), item.section)
        else:
            where, args = 'rule_id=?', (rule_id,)
        return [RuleLink(*row) for row in self.db.execute(
            f'''SELECT book,heading,section,excerpt_digest,rule_id,rule_digest,state
                FROM lm_difficulty_rule WHERE {where} ORDER BY book,heading,section,rule_id''', args)]

    def resolve_rule(self, link, directory):
        passage = self.passage(link.book, link.heading, link.section, directory)
        rule = self.rule(link.rule_id)
        if (link.state != 'approved' or link not in self.rule_links(passage.item)
                or passage.digest != link.excerpt_digest or rule.digest != link.rule_digest):
            raise ReviewRequired()
        return passage, rule

    def approve_rule(self, passage, rule, directory):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            fresh = self.passage(*passage.identity, directory)
            if fresh.digest != passage.digest or self.rule(rule.id) != rule or rule.status == 'rejected':
                raise ReviewRequired()
            self.db.execute('''DELETE FROM lm_difficulty_rule
                WHERE book=? AND heading=? AND section=? AND rule_id=?''', (*passage.identity, rule.id))
            self.db.execute("INSERT INTO lm_difficulty_rule VALUES (?,?,?,?,?,?,'approved')",
                            (*passage.identity, passage.digest, rule.id, rule.digest))

    def unlink_rule(self, link):
        with self.db:
            self.db.execute('''DELETE FROM lm_difficulty_rule WHERE book=? AND heading=? AND section=?
                AND excerpt_digest=? AND rule_id=? AND rule_digest=? AND state=?''',
                            (link.book, link.heading, link.section, link.excerpt_digest,
                             link.rule_id, link.rule_digest, link.state))
