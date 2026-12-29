"""Preview a Missions import or explicitly apply it to a disposable SQLite copy."""
import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import uuid

from library_db import DB
from missions_source import ATLAS, MIRRORS, columns, digest, primary_key, read_atlas, validate_graph
from missions_text import REQUIRED, read_text
from transfer import snapshot

MIGRATIONS = tuple(Path(__file__).with_name(f'missions_{n:04}.sql') for n in (1, 2, 3, 4, 5))
TABLES = tuple('lm_atlas_' + name for name in MIRRORS) + (
    'lm_resource', 'lm_mission', 'lm_turn', 'lm_frame', 'lm_ending', 'lm_pattern_row')
ORIGINS = {ATLAS, *REQUIRED}
COUNTS = ('added', 'changed', 'unchanged', 'conflicted', 'retired')


def run_script(db, script):
    # executescript() can implicitly commit a pending transaction.
    statement = ''
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ''
    if statement.strip():
        raise ValueError('Incomplete Missions migration')


def schema(db):
    return dict(db.execute("SELECT name,sql FROM sqlite_master WHERE name GLOB 'lm_*'"))


def applicable(db, scripts):
    """A standalone Atlas target has no dictionary parents for migration 2."""
    if len(scripts) < 2:
        return scripts
    required = {
        'lexemes': 'id lemme categorie', 'sens': 'id lexeme_id numero definition',
        'groupes': 'id titre', 'mots': 'groupe_id mot cle position',
        'outline': 'book entry page x y w h title section preview',
        'rules': 'id statement explanation status norm_status',
    }
    tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not required.keys() <= tables and 'lm_sense_nuance' not in tables:
        return scripts[:1]
    for name, fields in required.items():
        actual = columns(db, name)
        if set(fields.split()) - actual.keys() or (
                'id' in fields.split() and actual['id'] != ('INTEGER', 1)):
            raise ValueError(f'Incompatible dictionary table: {name}')
    return scripts


def migrations(db, scripts):
    """Reject unknown or edited schema history before attempting any DDL."""
    existing = schema(db)
    if not existing:
        return scripts
    if list(columns(db, 'lm_migration')) != ['version', 'digest', 'applied_at']:
        raise ValueError('Missing or incompatible lm_migration columns')
    applied = db.execute('SELECT version,digest FROM lm_migration ORDER BY version').fetchall()
    if applied != [(v, h) for v, h, _ in scripts[:len(applied)]]:
        raise ValueError('Unexpected migration version or digest')
    with closing(sqlite3.connect(':memory:')) as expected:
        for _, _, sql in scripts[:len(applied)]:
            run_script(expected, sql)
        known = schema(expected)
        for name, definition in known.items():
            if existing.get(name) != definition:
                raise ValueError(f'Incompatible Missions schema: {name}')
        if existing.keys() - known.keys():
            raise ValueError(f'Unexpected Missions objects: {sorted(existing.keys() - known.keys())}')
    return scripts[len(applied):]


def verify(db):
    bad = db.execute('PRAGMA foreign_key_check').fetchone()
    if bad:
        raise ValueError(f'Foreign key check failed: {bad}')
    if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
        raise ValueError('SQLite quick check failed')


def rows(db, table, fields, keys):
    offsets = [fields.index(key) for key in keys]
    return {tuple(row[i] for i in offsets): row
            for row in db.execute(f"SELECT {','.join(fields)} FROM {table}")}


def compare(db, stage, report):
    changes = {}
    counts = {}
    retained = {}
    overrides = dict(db.execute('SELECT resource_id,base_digest FROM lm_override'))
    imported = {ident: key for ident, origin, key in db.execute(
        'SELECT id,origin,source_key FROM lm_resource') if origin in ORIGINS}
    for table in TABLES:
        spec = columns(stage, table)
        keys = primary_key(spec)
        fields = list(spec)
        if table == 'lm_resource':
            fields.remove('state')
            fields.remove('release_ok')
        if table == 'lm_mission':
            fields.remove('finish')
        incoming = rows(stage, table, fields, keys)
        old = rows(db, table, fields, keys)
        count = dict.fromkeys(COUNTS, 0)
        writes, missing = [], []
        for key, row in incoming.items():
            prior = old.pop(key, None)
            if prior == row:
                count['unchanged'] += 1
                continue
            action = 'added' if prior is None else 'changed'
            if (table == 'lm_resource' and key[0] in overrides
                    and overrides[key[0]] != row[fields.index('digest')]):
                action = 'conflicted'
            count[action] += 1
            writes.append(row)
        for key, row in old.items():
            # Auxiliary rows owned by local resources are never part of Atlas refresh.
            if not table.startswith('lm_atlas_') and key[0] not in imported:
                continue
            if table == 'lm_resource' and row[fields.index('retired')]:
                continue
            # Retire missions through their resource. Keep the local finish and
            # any teacher branches, even if the upstream mission disappears.
            if table in ('lm_mission', 'lm_turn'):
                continue
            # An explicitly disputed reference invalidates a prior link, even
            # when the rest of this source is only a partial refresh.
            disputed = (table == 'lm_pattern_row'
                        and f'{imported[key[0]]}.{key[1]}' in report['ambiguous_rows'])
            if report['complete'] or disputed:
                missing.append(key)
            else:
                retained[table] = retained.get(table, 0) + 1
        count['retired'] = len(missing)
        counts[table] = count
        if writes or missing:
            changes[table] = (keys, fields, writes, missing)
    return changes, counts, retained


def merge(db, changes):
    # Old children may move to a different parent in a complete refresh.
    db.execute('PRAGMA defer_foreign_keys=ON')
    for table, (keys, _, _, missing) in reversed(changes.items()):
        if table == 'lm_resource':
            db.executemany("""UPDATE lm_resource SET retired=1,state='pending',release_ok=0
                              WHERE id=?""", missing)
        else:
            where = ' AND '.join(f'{k}=?' for k in keys)
            db.executemany(f'DELETE FROM {table} WHERE {where}', missing)
    for table, (keys, fields, writes, _) in changes.items():
        if not writes:
            continue
        if table in ('lm_atlas_family', 'lm_atlas_context', 'lm_atlas_use'):
            # Vacate positions first so even swaps respect the unique constraints.
            db.executemany(f'UPDATE {table} SET position=-rowid WHERE id=?',
                           [(row[0],) for row in writes])
        updates = [f'{k}=excluded.{k}' for k in fields if k not in keys]
        if table == 'lm_resource':
            updates.extend(["state='pending'", 'release_ok=0'])
        action = 'UPDATE SET ' + ','.join(updates) if updates else 'NOTHING'
        sql = (f"INSERT INTO {table} ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)}) "
               f"ON CONFLICT ({','.join(keys)}) DO {action}")
        db.executemany(sql, writes)


def backup(path):
    prefix = datetime.now().strftime('before-missions-%Y%m%d-%H%M%S-')
    handle, name = tempfile.mkstemp(prefix=prefix, suffix='.db', dir=path.parent)
    os.close(handle)
    snapshot(path, Path(name))  # SQLite backup plus integrity_check, under the writer lock.
    return name


def reconcile(db, stage, scripts, report, backup_path=None):
    pending = migrations(db, scripts)
    versions = {p[0] for p in pending}
    action = 'planned' if report['mode'] == 'dry-run' else 'applied'
    report['migrations'] = [{'version': v, 'digest': h, 'status': action if v in versions else 'current'}
                            for v, h, _ in scripts]
    now = int(time.time())
    if pending and backup_path:
        report['backup'] = backup(backup_path)
    for version, checksum, sql in pending:
        run_script(db, sql)
        db.execute('INSERT INTO lm_migration VALUES (?,?,?)', (version, checksum, now))
    changes, counts, retained = compare(db, stage, report)
    report['tables'] = counts
    report['counts'] = {k: sum(c[k] for c in counts.values()) for k in COUNTS}
    report['retained_missing'] = retained
    recorded = db.execute("SELECT 1 FROM lm_import WHERE source='atlas' AND digest=?",
                          (report['digest'],)).fetchone()
    if (changes or not recorded) and backup_path and not pending:
        report['backup'] = backup(backup_path)
    merge(db, changes)
    if not recorded:
        db.execute('INSERT INTO lm_import VALUES (?,?,?,?,?)',
                   (str(uuid.uuid4()), 'atlas', report['digest'], now,
                    json.dumps(dict(tables=counts, inputs=report['inputs']), sort_keys=True)))
    remaining, verified, _ = compare(db, stage, report)
    if remaining or any(verified[t]['unchanged'] != n for t, n in report['staged'].items()):
        raise ValueError('Staged and applied records differ')
    validate_graph(db)
    verify(db)
    report['checks'] = dict(foreign_key_check='ok', quick_check='ok', staged_rows='ok')
    report['conflicts'] = [dict(kind=k, origin=o, source_key=s) for k, o, s in db.execute(
        'SELECT kind,origin,source_key FROM lm_conflict ORDER BY kind,origin,source_key')]
    report['eligible'] = db.execute('SELECT count(*) FROM lm_release_eligible').fetchone()[0]


def preview(path, stage, scripts, report):
    # Simulate the entire write against only the existing Missions tables in memory.
    with closing(sqlite3.connect(':memory:')) as trial:
        trial.execute('PRAGMA foreign_keys=ON')
        if path.exists():
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as original:
                original.execute('BEGIN')
                scripts = applicable(original, scripts)
                pending = migrations(original, scripts)
                for _, _, sql in scripts[:len(scripts)-len(pending)]:
                    run_script(trial, sql)
                tables = schema(trial)
                for table in ('lm_migration', 'lm_import', *TABLES, 'lm_override'):
                    if table in tables:
                        values = ','.join('?' for _ in columns(trial, table))
                        trial.executemany(f'INSERT INTO {table} VALUES ({values})',
                                          original.execute(f'SELECT * FROM {table}'))
        else:
            scripts = applicable(trial, scripts)
        reconcile(trial, stage, scripts, report)


def migration_scripts():
    scripts = []
    for version, file in enumerate(MIGRATIONS, 1):
        raw = file.read_bytes()
        scripts.append((version, hashlib.sha256(raw).hexdigest(), raw.decode()))
    return scripts


def upgrade_journal(target, *, apply=False):
    """Opt-in upgrade for a Phase 8 trial without reimporting any content."""
    path = Path(target).expanduser().resolve(strict=True)
    if path==DB or (DB.exists() and path.samefile(DB)):
        raise ValueError('Choose a separate disposable Missions trial.')
    mode = 'rw' if apply else 'ro'
    with closing(sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True)) as db, db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE' if apply else 'BEGIN')
        pending = migrations(db,migration_scripts())
        if not pending:
            return {'journal':'current'}
        if [v for v,_,_ in pending]!=[5]:
            raise ValueError('A Phase 8 trial with migrations 1–4 is required.')
        version,checksum,script = pending[0]
        verify(db)
        if not apply:
            with closing(sqlite3.connect(':memory:')) as trial:
                db.backup(trial)
                run_script(trial,script)
                verify(trial)
            return {'journal':'planned','version':version}
        saved = backup(path)
        run_script(db,script)
        db.execute('INSERT INTO lm_migration VALUES (?,?,?)',(version,checksum,int(time.time())))
        verify(db)
        return {'journal':'applied','version':version,'backup':saved}


def import_atlas(source, target, *, apply=False, complete=False, expect_digest=None):
    root = Path(source).expanduser().resolve()
    path = Path(target).expanduser().resolve()
    if path.is_relative_to(root) or path == DB or (
            path.exists() and any(p.exists() and path.samefile(p) for p in (DB, root / ATLAS))):
        raise ValueError('Use a disposable target outside Atlas and separate from the live library')
    scripts = migration_scripts()
    report = dict(mode='apply' if apply else 'dry-run', complete=complete,
                  inputs={}, unresolved=[], optional_missing=[])
    with closing(sqlite3.connect(':memory:')) as stage:
        stage.execute('PRAGMA foreign_keys=ON')
        for _, _, sql in scripts:
            run_script(stage, sql)
        read_atlas(root, stage, report)
        read_text(root, stage, report)
        verify(stage)
        report['digest'] = digest(report['inputs'])
        if expect_digest is not None and report['digest'] != expect_digest:
            raise ValueError('The Atlas snapshot has changed since review')
        report['staged'] = {t: stage.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
                            for t in TABLES}
        report['resources'] = dict(stage.execute('SELECT kind,count(*) FROM lm_resource GROUP BY kind'))
        if not apply:
            preview(path, stage, scripts, report)
        else:
            existing = path.exists()
            if not existing:
                path.touch(mode=0o600, exist_ok=False)
            with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as db, db:
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('BEGIN IMMEDIATE')
                reconcile(db, stage, applicable(db, scripts), report, path if existing else None)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--source', type=Path, help='Atlas checkout root')
    inputs.add_argument('--journal-only', action='store_true', help='Upgrade only a Phase 8 trial journal')
    parser.add_argument('--db', required=True, type=Path, help='Disposable target only')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='Preview in memory (default)')
    mode.add_argument('--apply', action='store_true', help='Back up and write the target')
    parser.add_argument('--complete', action='store_true', help='Declare full input and retire missing rows')
    parser.add_argument('--expect-digest', help='Require the snapshot digest from a reviewed preview')
    args = parser.parse_args(argv)
    try:
        if args.journal_only:
            if args.complete or args.expect_digest:
                parser.error('Atlas options require --source')
            result = upgrade_journal(args.db,apply=args.apply)
        else:
            result = import_atlas(args.source, args.db, apply=args.apply, complete=args.complete,
                                  expect_digest=args.expect_digest)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
