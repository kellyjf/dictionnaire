"""Personal card store. Times are UTC epoch seconds, intervals are hours."""
import json
import random
import sqlite3
import time

DEFAULTS = dict(batch=10, streak=4, initial=20, minimum=20, maximum=2000,
                increase=25, decrease=25, shuffle=1, audio=0, answer_audio=0)
FIELDS = ('kind', 'front', 'back', 'context', 'notes', 'source', 'sentence')
STATE = ('phase', 'streak', 'hours', 'due', 'round', 'position', 'batch')
LISTENING = 'Discrimination auditive'
TYPES = ('Texte à trous', 'Expression', 'Dialogue', 'Construction', 'Vocabulaire', 'Grammaire', 'Libre', LISTENING)


class Study:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS cards(
                id INTEGER PRIMARY KEY, kind TEXT NOT NULL, front TEXT NOT NULL,
                back TEXT NOT NULL, context TEXT NOT NULL, notes TEXT NOT NULL,
                source TEXT NOT NULL, sentence TEXT NOT NULL,
                phase TEXT NOT NULL DEFAULT 'new', streak INTEGER NOT NULL DEFAULT 0,
                hours REAL, due REAL, round INTEGER DEFAULT 0, position INTEGER DEFAULT 0,
                batch INTEGER DEFAULT 0, suspended INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX IF NOT EXISTS queue ON cards(phase,suspended,due);
            CREATE TABLE IF NOT EXISTS links(
                card INTEGER REFERENCES cards ON DELETE CASCADE, entity TEXT, ref TEXT,
                label TEXT, PRIMARY KEY(card,entity,ref));
            CREATE TABLE IF NOT EXISTS reviews(
                id INTEGER PRIMARY KEY, card INTEGER REFERENCES cards, at REAL,
                mode TEXT, positive INTEGER, seconds REAL, before_state TEXT, hours REAL);
            CREATE TABLE IF NOT EXISTS card_media(
                card INTEGER REFERENCES cards ON DELETE CASCADE,
                slot TEXT CHECK(slot IN ('picture','front','back')),
                name TEXT NOT NULL, content BLOB NOT NULL, PRIMARY KEY(card,slot));
            CREATE TABLE IF NOT EXISTS questions(
                id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                sentence TEXT NOT NULL, question TEXT NOT NULL, model TEXT,
                response TEXT, error TEXT, legacy_key TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value INTEGER);
        """)
        self.config = DEFAULTS | dict(self.db.execute('SELECT * FROM settings'))

    def configure(self, values):
        config = self.config | values
        if not (1 <= config['minimum'] <= config['initial'] <= config['maximum']
                and min(config[k] for k in ('batch', 'streak', 'increase', 'decrease')) > 0
                and config['decrease'] < 100):
            raise ValueError('Vérifiez les intervalles : minimum ≤ initial ≤ maximum.')
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO settings VALUES (?,?)', config.items())
        self.config = config

    def get(self, cid):
        return self.db.execute('SELECT * FROM cards WHERE id=?', (cid,)).fetchone()

    def links(self, cid):
        return self.db.execute('SELECT entity,ref,label FROM links WHERE card=?', (cid,)).fetchall()

    def media(self, cid):
        return {slot: (name, content) for slot, name, content in self.db.execute(
            'SELECT slot,name,content FROM card_media WHERE card=?', (cid,))}

    def save(self, data, links=(), cid=None, media=None):
        values = [data.get(f, '').strip() for f in FIELDS]
        files = media if media is not None else self.media(cid)
        if not (values[1] or 'picture' in files or 'front' in files) or not (values[2] or 'back' in files):
            raise ValueError('Complétez la question et la réponse.')
        with self.db:
            if cid is None:
                cid = self.db.execute(f"INSERT INTO cards({','.join(FIELDS)}) VALUES (?,?,?,?,?,?,?)",
                                      values).lastrowid
            else:
                self.db.execute('UPDATE cards SET ' + ','.join(k+'=?' for k in FIELDS) + ' WHERE id=?',
                                [*values, cid])
                self.db.execute('DELETE FROM links WHERE card=?', (cid,))
            if media is not None:
                self.db.execute('DELETE FROM card_media WHERE card=?', (cid,))
                self.db.executemany('INSERT INTO card_media VALUES (?,?,?,?)',
                                    [(cid, slot, *file) for slot, file in media.items()])
            self.db.executemany('INSERT OR IGNORE INTO links VALUES (?,?,?,?)',
                                [(cid, *link) for link in links])
        return cid

    def start(self, ids=None):
        if self.next_card('learning'):
            return
        if ids is None:
            ids = [r[0] for r in self.db.execute(
                "SELECT id FROM cards WHERE phase='new' AND suspended=0 ORDER BY id LIMIT ?",
                (self.config['batch'],))]
        ids = list(ids)[:self.config['batch']]
        if self.config['shuffle']:
            random.shuffle(ids)
        with self.db:
            batch = self.db.execute('SELECT coalesce(max(batch),0)+1 FROM cards').fetchone()[0]
            self.db.executemany("""UPDATE cards SET phase='learning',position=?,batch=?
                WHERE id=? AND phase='new' AND suspended=0""",
                [(i, batch, cid) for i, cid in enumerate(ids)])

    def next_card(self, mode, now=None, context=None):
        if mode == 'learning':
            return self.db.execute("""SELECT * FROM cards WHERE phase='learning' AND suspended=0
                ORDER BY batch,round,position,id LIMIT 1""").fetchone()
        return self.db.execute("""SELECT * FROM cards WHERE phase='active' AND suspended=0
            AND due<=? AND (?2 IS NULL OR context=?2) ORDER BY due,id LIMIT 1""",
            (time.time() if now is None else now,context)).fetchone()

    def known(self, cid, now=None):
        hours = self.config['initial']
        due = (time.time() if now is None else now) + hours*3600
        with self.db:
            self.db.execute("UPDATE cards SET phase='active',hours=?,due=? WHERE id=? AND phase!='active'",
                            (hours, due, cid))

    def rate(self, cid, positive, seconds=0, now=None):
        now = time.time() if now is None else now
        cfg = self.config
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            card = self.get(cid)
            phase, streak, hours = card['phase'], card['streak'], card['hours']
            if card['suspended'] or phase == 'new' or (phase == 'active' and card['due'] > now):
                raise ValueError('Carte indisponible')
            if phase == 'learning':
                streak = streak+1 if positive else 0
                if streak >= cfg['streak']:
                    phase, hours = 'active', cfg['initial']
            else:
                factor = 1 + (cfg['increase'] if positive else -cfg['decrease'])/100
                hours = max(cfg['minimum'], min(cfg['maximum'], hours*factor))
            position = random.randrange(2**31) if cfg['shuffle'] else card['position']
            self.db.execute("""UPDATE cards SET phase=?,streak=?,hours=?,due=?,round=round+1,
                position=? WHERE id=?""", (phase, streak, hours, now+3600*hours if hours else None,
                                           position, cid))
            return self.db.execute("""INSERT INTO reviews(card,at,mode,positive,seconds,before_state,hours)
                VALUES (?,?,?,?,?,?,?)""", (cid, now, card['phase'], positive, seconds,
                                            json.dumps([card[k] for k in STATE]), hours)).lastrowid

    def undo(self, review_id):
        with self.db:
            last = self.db.execute('SELECT * FROM reviews ORDER BY id DESC LIMIT 1').fetchone()
            if last and last['id'] == review_id:
                self.db.execute('UPDATE cards SET '+','.join(k+'=?' for k in STATE)+' WHERE id=?',
                                [*json.loads(last['before_state']), last['card']])
                self.db.execute('DELETE FROM reviews WHERE id=?', (review_id,))
