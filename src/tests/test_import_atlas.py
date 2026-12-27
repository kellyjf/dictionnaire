"""Offline acceptance fixtures for Missions task 01. No Atlas checkout or live library."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import import_atlas as importer
from missions_source import ATLAS
from missions_text import (CONTEXTS, FUNCTIONS, GOALS, LABELS, MISSIONS, PATTERNS,
                           REFERENCE, STARTERS, VARIATIONS)


# Independent source DDL, including the actual text IDs and composite keys.
SOURCE = """
CREATE TABLE atlas_family(id TEXT PRIMARY KEY, position INTEGER, title_fr TEXT, title_en TEXT,
 question_fr TEXT, question_en TEXT, introduction_fr TEXT, introduction_en TEXT,
 diagram_svg TEXT, source_json TEXT);
CREATE TABLE atlas_context(id TEXT PRIMARY KEY, family_id TEXT, construction_id TEXT,
 position INTEGER, title_fr TEXT, title_en TEXT);
CREATE TABLE atlas_construction(id TEXT PRIMARY KEY, kind TEXT, title_fr TEXT, title_en TEXT,
 notes_fr TEXT, source_json TEXT);
CREATE TABLE atlas_slot(construction_id TEXT, slot_id TEXT, position INTEGER,
 role_fr TEXT, role_en TEXT, complement_type TEXT, PRIMARY KEY(construction_id,slot_id));
CREATE TABLE atlas_slot_order(construction_id TEXT, variant INTEGER, position INTEGER, slot_id TEXT,
 PRIMARY KEY(construction_id,variant,position));
CREATE TABLE atlas_sense(id TEXT PRIMARY KEY, family_id TEXT, connector_fr TEXT, nuance_fr TEXT,
 nuance_en TEXT, priority TEXT, review_status TEXT, source_json TEXT);
CREATE TABLE atlas_use(id TEXT PRIMARY KEY, sense_id TEXT, construction_id TEXT, context_id TEXT,
 position INTEGER, register TEXT, register_source TEXT, gloss_en TEXT, review_status TEXT, source_json TEXT);
CREATE TABLE atlas_translation(id TEXT PRIMARY KEY, use_id TEXT, position INTEGER, text_en TEXT, source_json TEXT);
CREATE TABLE atlas_restriction(use_id TEXT, position INTEGER, slot_id TEXT, complement TEXT,
 force TEXT, mood TEXT, source_json TEXT, PRIMARY KEY(use_id,position));
CREATE TABLE atlas_example(id TEXT PRIMARY KEY, use_id TEXT, is_preferred INTEGER, sentence_fr TEXT,
 sentence_en TEXT, review_status TEXT, source_json TEXT);
CREATE TABLE atlas_example_segment(example_id TEXT, position INTEGER, slot_id TEXT,
 text_fr TEXT, text_en TEXT, PRIMARY KEY(example_id,position));
CREATE TABLE atlas_annotation(use_id TEXT PRIMARY KEY, cecr TEXT, conversational_utility INTEGER, evidence TEXT);
CREATE TABLE atlas_tag(use_id TEXT, tag TEXT, PRIMARY KEY(use_id,tag));
CREATE TABLE atlas_channel(use_id TEXT, channel TEXT, evidence TEXT, PRIMARY KEY(use_id,channel));

INSERT INTO atlas_family VALUES ('fam-007',7,'Condition','Condition','','','','','','{}');
INSERT INTO atlas_construction VALUES ('con-004','clause','Condition',NULL,NULL,'{}');
INSERT INTO atlas_slot VALUES ('con-004','m',1,'Principale',NULL,NULL),
 ('con-004','c',2,'Connecteur',NULL,NULL),('con-004','s',3,'Condition',NULL,'finite');
INSERT INTO atlas_slot_order VALUES ('con-004',1,1,'m'),('con-004',1,2,'c'),('con-004',1,3,'s'),
 ('con-004',2,1,'c'),('con-004',2,2,'s'),('con-004',2,3,'m');
INSERT INTO atlas_context VALUES ('ctx-use-0088','fam-007','con-004',1,'Si','If'),
 ('ctx-use-0090','fam-007','con-004',4,'À condition que','Provided');
INSERT INTO atlas_sense VALUES ('sen-0084','fam-007','Si','','','A2/B1','approved','{}'),
 ('sen-0086','fam-007','À condition que','','','other','needs_review','{}');
INSERT INTO atlas_use VALUES ('use-0088','sen-0084','con-004','ctx-use-0088',1,NULL,NULL,'If','approved','{}'),
 ('use-0090','sen-0086','con-004','ctx-use-0090',1,NULL,NULL,'Provided','needs_review','{}');
INSERT INTO atlas_restriction VALUES ('use-0088',1,'s','finite','required','indicative','{}'),
 ('use-0090',1,'s','finite','required','subjunctive','{}');
INSERT INTO atlas_example VALUES ('ex-032','use-0088',1,'Si je peux, je pars.','If I can, I go.','needs_review','{}');
INSERT INTO atlas_example_segment VALUES ('ex-032',1,'c','Si ',NULL),('ex-032',2,'s','je peux, ',NULL),
 ('ex-032',3,'m','je pars.',NULL);
INSERT INTO atlas_tag VALUES ('use-0088','projet');
INSERT INTO atlas_channel VALUES ('use-0088','oral','fixture');
INSERT INTO atlas_translation VALUES ('eq-0088','use-0088',1,'If','{}');
"""

FILES = {
    CONTEXTS: '15|Faire des projets|Making plans|A plan|A change',
    MISSIONS: '# Heading\n\n15.1|Évoquer un projet|Dites votre projet.\n15.4|Hésiter|Expliquez pourquoi.',
    GOALS: '15.1|Describe your plan.\n15.4|Explain why.',
    REFERENCE: '15.1|Je compte partir.|Quand ?|En mai.\n15.4|J’hésite.|Pourquoi ?|Le prix.',
    VARIATIONS: '15.1|Tu as un billet ?|Pas encore.\n15.4|Et si tu restais ?|Peut-être.',
    FUNCTIONS: 'vais-inf|Je vais|Un projet|partir · rester|partir en mai.',
    PATTERNS: '@vais-inf|Je vais|infinitif|Projet|15.1.3 15.4.9\npartir|Voyage|Je vais partir.|I’ll go.',
    LABELS: 'Projet|Plan\nVoyage|Travel',
    STARTERS: '@vais|Je vais\nplan|Projet|Plan|bag|infinitif|infinitive|~partir^|leave|si|je peux|I can'
              '|rester|stay|si|tu veux|you like|sortir|go out|rentrer|',
    'data/handouts/five-turns.json': '{"rounds":[["one"],["two"]]}',
}

LEGACY = """
CREATE TABLE sens(id INTEGER PRIMARY KEY, definition TEXT);
INSERT INTO sens VALUES (1,'aider'),(2,'être présent');
CREATE TABLE rules(id INTEGER PRIMARY KEY, statement TEXT);
INSERT INTO rules VALUES (1253,'fixture');
CREATE TABLE cards(id INTEGER PRIMARY KEY, front TEXT);
INSERT INTO cards VALUES (1,'exemple');
CREATE TABLE learners(id INTEGER PRIMARY KEY);
CREATE TABLE attempts(id INTEGER PRIMARY KEY, learner_id INTEGER REFERENCES learners);
INSERT INTO learners VALUES (7);
INSERT INTO attempts VALUES (1,7);
"""


class MissionsImport(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / 'atlas'
        self.atlas = self.root / ATLAS
        self.atlas.parent.mkdir(parents=True)
        self.target = self.folder / 'trial.db'
        self.edit(self.atlas, SOURCE)
        self.edit(self.target, LEGACY)
        for name, text in FILES.items():
            self.write(name, text)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf8')

    def edit(self, path, sql):
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(sql)

    def query(self, sql, path=None):
        with closing(sqlite3.connect(path or self.target)) as db:
            return db.execute(sql).fetchall()

    def apply(self, **kwargs):
        return importer.import_atlas(self.root, self.target, apply=True, **kwargs)

    def test_cli_preview_apply_replay_and_backup(self):
        before = self.target.read_bytes()
        original = self.atlas.read_bytes()
        args = ['--source', str(self.root), '--db', str(self.target)]
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(importer.main(args), 0)
        dry = json.loads(stream.getvalue())
        self.assertEqual(self.target.read_bytes(), before)
        self.assertFalse(list(self.folder.glob('before-*')))
        absent = self.folder / 'absent.db'
        importer.import_atlas(self.root, absent)
        self.assertFalse(absent.exists())
        with redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(importer.main(args + ['--apply', '--expect-digest', dry['digest']]), 0)
        applied = json.loads(stream.getvalue())
        self.assertEqual(dry['tables'], applied['tables'])
        self.assertGreater(applied['counts']['added'], 0)
        self.assertEqual(self.query('PRAGMA integrity_check', applied['backup']), [('ok',)])
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name GLOB 'lm_*'",
                                    applied['backup']), [])
        for name in ('sens', 'rules', 'cards', 'attempts', 'learners'):
            sql = f'SELECT * FROM {name}'
            self.assertEqual(self.query(sql), self.query(sql, applied['backup']))
        self.assertEqual(self.query('PRAGMA foreign_key_check'), [])
        self.assertEqual(self.query('PRAGMA quick_check'), [('ok',)])
        after = self.target.read_bytes()
        for apply in (False, True):
            replay = importer.import_atlas(self.root, self.target, apply=apply)
            self.assertEqual(replay['counts'], dict(added=0, changed=0, conflicted=0, retired=0,
                                                    unchanged=applied['counts']['added']))
            self.assertNotIn('backup', replay)
            self.assertEqual(self.target.read_bytes(), after)
        self.assertEqual(self.query('SELECT version,length(digest) FROM lm_migration'), [(1, 64)])
        self.assertEqual(self.query('SELECT digest FROM lm_import'), [(dry['digest'],)])
        self.assertEqual(self.atlas.read_bytes(), original)

    def test_graph_and_independent_release(self):
        result = self.apply()
        self.assertEqual(result['review']['use'], {'approved': 1, 'needs_review': 1})
        self.assertEqual(self.query('''SELECT id,sense_id,construction_id,context_id,family_id,
            review_status,example_status FROM lm_atlas_usage'''),
            [('use-0088', 'sen-0084', 'con-004', 'ctx-use-0088', 'fam-007', 'approved', 'needs_review')])
        self.assertEqual(self.query('''SELECT use_id,slot_id,force,mood FROM lm_atlas_restriction
            ORDER BY use_id'''), [('use-0088','s','required','indicative'),
                                  ('use-0090','s','required','subjunctive')])
        self.assertEqual(self.query('''SELECT group_concat(slot_id,'') FROM
            (SELECT * FROM lm_atlas_slot_order ORDER BY variant,position) GROUP BY variant'''),
            [('mcs',), ('csm',)])
        self.edit(self.target, """UPDATE lm_resource SET state='approved',release_ok=1 WHERE kind='use';
            UPDATE lm_resource SET release_ok=1 WHERE source_key='ex-032';""")
        eligible = "SELECT source_key FROM lm_release_eligible WHERE kind='example'"
        self.assertEqual(self.query(eligible), [])
        self.edit(self.target, """UPDATE lm_resource SET state='approved',release_ok=0 WHERE source_key='ex-032'""")
        self.assertEqual(self.query(eligible), [])
        self.edit(self.target, "UPDATE lm_resource SET release_ok=1 WHERE source_key='ex-032'")
        self.assertEqual(self.query(eligible), [('ex-032',)])
        self.edit(self.atlas, "UPDATE atlas_example SET sentence_fr='Si je peux, je viens.'")
        self.apply()
        self.assertEqual(self.query(eligible), [])
        self.assertEqual(self.query("SELECT count(*) FROM lm_release_eligible WHERE kind='use'"), [(2,)])

    def test_dictionary_upgrade_is_additive_and_replay_keeps_local_links(self):
        self.edit(self.target, """
            CREATE TABLE lexemes(id INTEGER PRIMARY KEY,lemme TEXT,categorie TEXT);
            ALTER TABLE sens ADD COLUMN lexeme_id INTEGER;
            ALTER TABLE sens ADD COLUMN numero INTEGER;
            CREATE TABLE groupes(id INTEGER PRIMARY KEY,titre TEXT);
            INSERT INTO groupes VALUES(1,'assister');
            CREATE TABLE mots(groupe_id,mot,cle,position);
            CREATE TABLE outline(book,entry,page,x,y,w,h,title,section,preview);
            ALTER TABLE rules ADD COLUMN explanation TEXT;
            ALTER TABLE rules ADD COLUMN status TEXT;
            ALTER TABLE rules ADD COLUMN norm_status TEXT;
        """)
        with patch.object(importer, 'MIGRATIONS', importer.MIGRATIONS[:1]):
            first = self.apply()
        before = self.target.read_bytes()
        preview = importer.import_atlas(self.root, self.target)
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual([m['status'] for m in preview['migrations']], ['current','planned','planned','planned'])
        second = self.apply()
        self.assertEqual(second['counts']['unchanged'], first['counts']['added'])
        self.assertEqual(self.query('SELECT version FROM lm_migration'), [(1,), (2,), (3,), (4,)])
        self.edit(self.target, """
            INSERT INTO lm_sense_nuance VALUES (1,1,'assister','evidence');
            INSERT INTO lm_difficulty_rule VALUES ('book','entrée',0,'excerpt',1253,'rule','approved');
        """)
        linked = self.target.read_bytes()
        self.assertNotIn('backup', self.apply(complete=True))
        self.assertEqual(self.target.read_bytes(), linked)
        self.assertEqual(self.query('PRAGMA foreign_key_check'), [])

    def test_text_identifiers_branches_and_raw_markers(self):
        report = self.apply()
        self.assertEqual(report['unresolved'], [])
        self.assertEqual(report['activities']['data/handouts/five-turns.json']['rounds'], 2)
        self.assertEqual(self.query('''SELECT r.source_key,c.source_key,m.goal_en,p.row_number
            FROM lm_mission m JOIN lm_resource r ON m.resource_id=r.id
            JOIN lm_resource c ON m.context_id=c.id JOIN lm_pattern_row p ON m.resource_id=p.mission_id
            ORDER BY r.source_key'''), [('15.1','15','Describe your plan.',3),('15.4','15','Explain why.',9)])
        turns = self.query("""SELECT branch,position,prompt_fr,next_json FROM lm_turn t
            JOIN lm_resource r ON t.mission_id=r.id WHERE r.source_key='15.1'""")
        by_key = {(b, p): (text, json.loads(dest)) for b, p, text, dest in turns}
        self.assertEqual(len(by_key), 5)
        self.assertEqual(by_key['shared', 1], ('Je compte partir.', [['reference', 2], ['variation', 2]]))
        for _, links in by_key.values():
            for link in links:
                self.assertIn(tuple(link), by_key)
        self.assertEqual(by_key['variation', 3], ('Pas encore.', []))
        self.assertEqual(by_key['reference', 3], ('En mai.', []))
        self.assertEqual(self.query("SELECT count(*) FROM lm_resource WHERE source_key='vais-inf'"), [(2,)])
        text, offsets, use = self.query("SELECT text_fr,marker_json,use_id FROM lm_ending WHERE text_fr LIKE '~%'")[0]
        self.assertEqual((text, json.loads(offsets), use), ('~partir^', {'~':[0], '^':[7]}, 'use-0088'))
        self.assertEqual(self.query("SELECT text_en FROM lm_ending WHERE text_fr='rentrer'"), [('',)])

    def test_changed_restriction_preserves_override_as_conflict(self):
        self.apply()
        self.edit(self.target, """UPDATE lm_resource SET state='approved',release_ok=1;
            INSERT INTO lm_override SELECT id,digest,'{"note":"local"}','teacher',7
            FROM lm_resource WHERE source_key='use-0088'""")
        saved = self.query('SELECT * FROM lm_override')
        self.edit(self.atlas, "UPDATE atlas_restriction SET force='typical' WHERE use_id='use-0088'")
        report = self.apply()
        self.assertEqual(report['counts']['conflicted'], 1)
        self.assertEqual(self.query('SELECT * FROM lm_override'), saved)
        self.assertEqual(self.query("SELECT state,release_ok FROM lm_resource WHERE source_key='use-0088'"),
                         [('pending',0)])
        self.assertEqual(self.query('SELECT source_key FROM lm_conflict'), [('use-0088',)])
        self.edit(self.target, "UPDATE lm_resource SET state='approved',release_ok=1")
        self.assertEqual(self.query("SELECT * FROM lm_release_eligible WHERE source_key='use-0088'"), [])
        replay = self.apply()
        self.assertEqual(replay['counts']['conflicted'], 0)
        self.assertEqual(replay['conflicts'], report['conflicts'])

    def test_reject_invalid_required_reference_and_malformed_line(self):
        self.apply()
        before = self.target.read_bytes()
        for text, reason in [('bad|line', 'field count'), ('15.3|Bad|Reference', 'unknown mission')]:
            self.write(VARIATIONS, FILES[VARIATIONS] + '\n' + text)
            with self.assertRaisesRegex(ValueError, 'mission-variations.psv:3: .*' + reason):
                self.apply()
            self.assertEqual(self.target.read_bytes(), before)
        self.write(VARIATIONS, FILES[VARIATIONS])
        self.edit(self.atlas, "UPDATE atlas_use SET sense_id='missing' WHERE id='use-0090'")
        with self.assertRaisesRegex(ValueError, 'atlas_use.*use-0090.*FOREIGN KEY'):
            self.apply()
        self.assertEqual(self.target.read_bytes(), before)

    def test_invalid_slot_and_bad_source_schema(self):
        self.edit(self.atlas, "UPDATE atlas_restriction SET slot_id='absent'")
        with self.assertRaisesRegex(ValueError, 'restriction slot'):
            self.apply()
        self.edit(self.atlas, 'ALTER TABLE atlas_slot_order RENAME COLUMN variant TO spelling')
        with self.assertRaisesRegex(ValueError, 'atlas_slot_order.*variant'):
            self.apply()
        self.assertEqual(self.query("SELECT name FROM sqlite_master WHERE name GLOB 'lm_*'"), [])

    def test_late_failure_rolls_back_schema_data_and_ledger(self):
        original = importer.merge
        def broken_reference(db, changes):
            original(db, changes)
            db.execute("UPDATE lm_mission SET context_id='absent'")
        before = self.target.read_bytes()
        with patch.object(importer, 'merge', broken_reference):
            with self.assertRaisesRegex(ValueError, 'Staged and applied'):
                self.apply()
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(self.query('PRAGMA foreign_key_check'), [])

    def test_guard_live_source_aliases_and_digest(self):
        alias = self.folder / 'alias.db'
        alias.hardlink_to(self.target)
        with patch.object(importer, 'DB', self.target):
            for path in (self.atlas, self.target, alias):
                with self.assertRaisesRegex(ValueError, 'disposable'):
                    importer.import_atlas(self.root, path, apply=True)
        with self.assertRaisesRegex(ValueError, 'changed since review'):
            self.apply(expect_digest='stale')
        self.assertFalse(list(self.folder.glob('before-*')))

    def test_schema_history_and_required_inputs(self):
        self.apply()
        self.edit(self.target, "UPDATE lm_migration SET digest='modified'")
        with self.assertRaisesRegex(ValueError, 'version or digest'):
            self.apply()
        self.write(GOALS, '')
        with redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(importer.main(['--apply', '--source', str(self.root), '--db', str(self.target)]), 1)
        self.assertIn(GOALS, json.loads(errors.getvalue())['error'])

    def test_ambiguous_pattern_link_is_quarantined(self):
        self.apply()
        self.write(PATTERNS, FILES[PATTERNS] + '\n@other|Je peux|infinitif|Projet|15.1.3\nx|Voyage|Oui|Yes')
        report = self.apply()
        self.assertEqual(report['ambiguous_rows'], ['15.1.3'])
        self.assertEqual(len(report['unresolved']), 2)
        self.assertIn('patterns.psv:1:', report['unresolved'][0])
        self.assertIn('patterns.psv:3:', report['unresolved'][1])
        self.assertEqual(self.query('SELECT row_number FROM lm_pattern_row'), [(9,)])
        self.assertEqual(self.apply()['counts']['retired'], 0)

    def test_retired_mission_keeps_teacher_finish_and_reuses_identity(self):
        self.apply()
        self.edit(self.target, """UPDATE lm_mission SET finish='Local criterion' WHERE resource_id=
            (SELECT id FROM lm_resource WHERE source_key='15.4')""")
        mission = """SELECT m.resource_id,m.finish,r.retired FROM lm_mission m
            JOIN lm_resource r ON m.resource_id=r.id WHERE r.source_key='15.4'"""
        original = self.query(mission)
        for name in (MISSIONS, GOALS, REFERENCE, VARIATIONS):
            self.write(name, FILES[name].rsplit('\n', 1)[0])
        self.write(CONTEXTS, FILES[CONTEXTS].rsplit('|', 1)[0])
        self.write(PATTERNS, FILES[PATTERNS].replace(' 15.4.9', ''))
        self.apply(complete=True)
        self.assertEqual(self.query(mission), [(original[0][0], 'Local criterion', 1)])
        for name, text in FILES.items():
            self.write(name, text)
        self.apply(complete=True)
        self.assertEqual(self.query(mission), original)

    def test_reordered_contexts_and_unknown_connector(self):
        self.apply()
        self.edit(self.atlas, "UPDATE atlas_context SET position=5-position")
        self.write(STARTERS, FILES[STARTERS].replace('|si|je peux', '|unknown|je peux'))
        report = self.apply()
        self.assertIn('starter-sets.psv:2:', report['unresolved'][0])
        self.assertEqual(self.query("SELECT use_id FROM lm_ending WHERE connector_code='unknown'"), [(None,)])
        self.assertEqual(self.query('SELECT position FROM lm_atlas_context ORDER BY id'), [(4,), (1,)])

    def test_schema_drift_and_duplicate_context_abort_before_backup(self):
        self.apply()
        self.edit(self.target, 'ALTER TABLE lm_turn RENAME COLUMN speaker TO who')
        before = self.target.read_bytes()
        with self.assertRaisesRegex(ValueError, 'lm_turn'):
            self.apply()
        self.write(CONTEXTS, FILES[CONTEXTS] + '\n' + FILES[CONTEXTS])
        with self.assertRaisesRegex(ValueError, 'mission-contexts.psv:2: ambiguous'):
            self.apply()
        self.assertEqual(self.target.read_bytes(), before)
        self.assertEqual(len(list(self.folder.glob('before-*.db'))), 1)

    def test_only_complete_source_retires_and_teacher_additions_survive(self):
        self.apply()
        self.edit(self.target, """INSERT INTO lm_resource(id,kind,origin,source_key,label_fr,digest)
            VALUES ('mine','mission','teacher','15.4','Projet','local')""")
        self.edit(self.atlas, "DELETE FROM atlas_example_segment; DELETE FROM atlas_example")
        self.assertEqual(self.apply()['counts']['retired'], 0)
        self.assertEqual(self.apply(complete=True)['counts']['retired'], 5)
        self.assertEqual(self.query('SELECT source_key FROM lm_resource WHERE retired=1'), [('ex-032',)])
        self.assertEqual(self.query("SELECT retired FROM lm_resource WHERE id='mine'"), [(0,)])
        self.assertEqual(self.apply(complete=True)['counts']['retired'], 0)
        self.assertEqual(self.query('PRAGMA foreign_key_check'), [])


if __name__ == '__main__':
    unittest.main()
