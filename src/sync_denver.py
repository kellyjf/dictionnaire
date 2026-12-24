"""Send the current library to denver and update its checkout. Run from the Mac."""
import argparse
import hashlib
from pathlib import Path
import shlex
import os
import subprocess
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
import uuid

from library_db import DB, consolidated
from transfer import snapshot

HOST = 'denver'
REMOTE = r'''
set -euo pipefail
cd "$HOME/src/dictionnaire"
db=data/dictionnaire.db
stage="data/dictionnaire.db.incoming-$2"
fail() { echo "$*" >&2; exit 1; }
if [[ $1 == clean ]]; then
    rm -f -- "$stage"
    exit
fi
check() {
    [[ $(git branch --show-current) == main ]] || fail "Expected main on denver"
    [[ -z $(git status --porcelain) ]] || fail "Commit or stash Denver's changes first"
    [[ -f $db && ! -L $db ]] || fail "Expected a regular $db"
    for suffix in -wal -shm -journal; do
        [[ ! -e $db$suffix ]] || fail "SQLite sidecar present. Close Denver's app and loader cleanly."
    done
    if lsof -t -- "$db" >/dev/null; then
        fail "Close Denver's app and loader before syncing"
    fi
    stat -c '%i %s %y' "$db"
}
command -v lsof sqlite3 sha256sum >/dev/null
if [[ $1 == check ]]; then
    git ls-remote --exit-code origin refs/heads/main >/dev/null
    stamp=$(check)
    sha256sum "$db" | cut -d' ' -f1
    python3 -c 'import os,sys;print(os.stat(sys.argv[1]).st_mtime_ns)' "$db"
    df -B1 --output=avail data | tail -1
    [[ $(check) == "$stamp" ]] || fail "Denver's library changed during comparison"
    echo "$stamp"
    exit
fi
pull() {
    git pull --ff-only origin main
    [[ $(git rev-parse HEAD) == $(git rev-parse FETCH_HEAD) ]] || fail "Denver has local commits"
}
if [[ $1 == pull ]]; then
    [[ $(check) == "$3" ]] || fail "Denver's library changed during comparison"
    pull
    exit
fi
[[ $1 == install ]] || fail "Unexpected operation"
chmod 600 "$stage"
echo "$3  $stage" | sha256sum --check
[[ $(sqlite3 -readonly "$stage" 'PRAGMA integrity_check; PRAGMA foreign_key_check;') == ok ]] ||
    fail "Invalid incoming SQLite database"
[[ $(check) == "$4" ]] || fail "Denver's library changed during transfer"
pull
[[ $(check) == "$4" ]] || fail "Denver's library changed during pull"
backup="data/dictionnaire.db.before-sync-$(date +%Y%m%d-%H%M%S)-$2"
ln -- "$db" "$backup"
chmod 600 "$backup"
mv -T -- "$stage" "$db"
echo "Installed $db. Previous database saved as $backup"
'''


def remote(*args, capture=False):
    command = shlex.join(['bash', '-s', '--', *args])
    return subprocess.run(['ssh', HOST, command], input=REMOTE, text=True,
                          stdout=subprocess.PIPE if capture else None, check=True).stdout


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def sync(check_only=False, force=False):
    if not consolidated(DB):
        raise ValueError('Expected a consolidated local library')
    token = uuid.uuid4().hex
    print('Checking Denver…', flush=True)
    digest, modified, free, stamp = remote('check', token, capture=True).strip().splitlines()

    def skip():
        print('Identical library. Skipping database transfer.', flush=True)
        if not check_only:
            remote('pull', token, stamp)

    # A raw match saves the local snapshot too. Never use the main file
    # alone to determine equality when committed pages could be in a WAL.
    wal = DB.with_name(DB.name + '-wal')
    if not force and not wal.exists():
        with closing(sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('BEGIN')
            db.execute('SELECT count(*) FROM sqlite_master').fetchone()
            same = (db.execute('PRAGMA journal_mode').fetchone()[0] != 'wal'
                    and sha256(DB) == digest)
        if same:
            return skip()

    with TemporaryDirectory(dir=DB.parent) as tmp:
        source = Path(tmp) / DB.name
        print('Creating and checking a private SQLite snapshot…', flush=True)
        local_time = max(p.stat().st_mtime_ns for p in (DB, wal) if p.exists())
        snapshot(DB, source)
        source.chmod(0o600)
        checksum = sha256(source)
        # SQLite backup can rewrite header counters even for unchanged content.
        if not force and checksum == digest:
            return skip()
        if not force and int(modified) > local_time:
            raise ValueError('Denver’s database is newer. No changes made. Review before using --force.')
        if int(free) <= source.stat().st_size:
            raise ValueError('Insufficient disk space on Denver')
        if check_only:
            print('Would upload the library and pull main. No changes made.')
            return
        # Preserve source age instead of dating the library at upload time.
        os.utime(source, ns=(local_time, local_time))
        print('Uploading the complete library including personal history…', flush=True)
        try:
            subprocess.run(['scp', '-p', str(source),
                            f'{HOST}:src/dictionnaire/data/dictionnaire.db.incoming-{token}'], check=True)
            remote('install', token, checksum, stamp)
        except (subprocess.CalledProcessError, KeyboardInterrupt):
            remote('clean', token)
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Only check readiness without transferring or pulling')
    parser.add_argument('--force', action='store_true', help='Replace even an identical or newer Denver database')
    args = parser.parse_args()
    try:
        sync(args.check, args.force)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
