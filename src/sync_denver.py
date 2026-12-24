"""Send the current library to denver and update its checkout. Run from the Mac."""
import argparse
import hashlib
from pathlib import Path
import shlex
import shutil
import os
import subprocess
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
import uuid

from library_db import DB, ROOT, consolidated
from transfer import snapshot

HOST = 'denver'
REMOTE = r'''
set -euo pipefail
cd "$HOME/src/dictionnaire"
db=data/dictionnaire.db
incoming="data/dictionnaire.db.incoming-$2"
stage="$incoming/dictionnaire.db"
cleanup() {
    [[ -d $incoming ]] || return 0
    rm -f -- "$stage" "$stage-wal" "$stage-shm" "$stage-journal"
    rmdir -- "$incoming"
}
fail() { echo "$*" >&2; exit 1; }
if [[ $1 == clean ]]; then
    cleanup
    exit
fi
check_checkout() {
    [[ $(git branch --show-current) == main ]] || fail "Expected main on denver"
    [[ -z $(git status --porcelain) ]] || fail "Commit or stash Denver's changes first"
}
check() {
    check_checkout
    [[ -f $db && ! -L $db ]] || fail "Expected a regular $db"
    for suffix in -wal -shm -journal; do
        [[ ! -e $db$suffix ]] || fail "SQLite sidecar present. Close Denver's app and loader cleanly."
    done
    if lsof -t -- "$db" >/dev/null; then
        fail "Close Denver's app and loader before syncing"
    fi
    stat -c '%i %s %y' "$db"
}
command -v rsync >/dev/null || fail "Install rsync on Denver"
pull() {
    git pull --ff-only origin main
    [[ $(git rev-parse HEAD) == $(git rev-parse FETCH_HEAD) ]] || fail "Denver has local commits"
}
if [[ $1 == check-files || $1 == pull-files ]]; then
    check_checkout
    if [[ $1 == check-files ]]; then
        git ls-remote --exit-code origin refs/heads/main >/dev/null
    else
        pull
    fi
    exit
fi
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
cleanup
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


MEDIA = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.svg',
         '.mp3', '.wav', '.aac', '.m4a', '.ogg', '.opus', '.flac',
         '.mp4', '.mov', '.webm', '.m4v', '.mkv'}


def supporting_files(root):
    """Limit transfer to reference books and study media, never entire export folders."""
    # The exercise pack is generated read-only reference data. Never glob
    # data/*.db here: the other databases include local practice history.
    data = root / 'data'
    if not data.is_symlink():
        pack = data / 'pronunciation_pack.db'
        if pack.is_file() and not pack.is_symlink():
            yield pack.relative_to(root)
        for directory, suffixes in [('voices', ('.onnx', '.onnx.json')),
                                    ('tessdata', ('.traineddata',))]:
            base = data / directory
            if base.is_dir() and not base.is_symlink():
                for path in base.iterdir():
                    if (not path.name.startswith('.') and path.name.endswith(suffixes)
                            and not path.is_symlink() and path.is_file()):
                        yield path.relative_to(root)
    for folder in ('sources', 'exports'):
        if (root / folder).is_symlink():
            continue
        for path in (root / folder).rglob('*'):
            rel = path.relative_to(root)
            if any(part.startswith('.') for part in rel.parts) or path.is_symlink() or not path.is_file():
                continue
            name = path.name.lower()
            if folder == 'sources':
                include = path.suffix.lower() == '.pdf'
            else:
                include = (name.endswith(' - ocr.pdf') or
                           name in {'etudiant.pdf', 'enseignant.pdf', 'precis.pdf', 'pbu.pdf'} or
                           (len(rel.parts) == 2 and name.startswith('visuel - ') and name.endswith('.pdf')) or
                           name in {'voyelles_installation.pdf', 'voyelles_reference.pdf',
                                    'voyelles_user_manual.pdf'} or
                           (rel.parts[1] in {'nuances', 'media', 'flashcards', 'audio', 'video', 'videos',
                                            'cycling', 'visuals'}
                            and path.suffix.lower() in MEDIA))
            if include:
                yield rel


def sync_files(check_only):
    files = sorted(supporting_files(ROOT))
    if not files:
        return
    print(('Previewing' if check_only else 'Syncing') +
          f' reference books and media ({len(files)} files to compare)…', flush=True)
    command = ['rsync', '--times', '--update', '--itemize-changes', '--from0', '--files-from=-']
    if check_only:
        command.append('--dry-run')
    command.extend([str(ROOT) + '/', f'{HOST}:src/dictionnaire/'])
    manifest = b''.join(os.fsencode(path) + b'\0' for path in files)
    subprocess.run(command, input=manifest, check=True)


def sync(check_only=False, force=False, skip_db=False):
    if not shutil.which("rsync"):
        raise ValueError("Install rsync on the Mac before syncing")
    if skip_db:
        print('Skipping main library comparison and transfer.', flush=True)
        remote('check-files' if check_only else 'pull-files', uuid.uuid4().hex)
    else:
        sync_database(check_only, force)
    sync_files(check_only)


def upload_snapshot(source, destination):
    # The staged file has the same basename as the live DB one directory above.
    # Never trust size/mtime here: a same-size SQLite edit can occur within a second.
    subprocess.run(['rsync', '--times', '--perms', '--compress', '--no-whole-file',
                    '--copy-dest=..', '--ignore-times', '--progress', '--stats',
                    str(source), destination], check=True)


def sync_database(check_only, force):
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
        print('Syncing changed database blocks, including personal history…', flush=True)
        try:
            upload_snapshot(source, f'{HOST}:src/dictionnaire/data/dictionnaire.db.incoming-{token}/')
            print('Verifying the reconstructed database on Denver…', flush=True)
            remote('install', token, checksum, stamp)
        except (subprocess.CalledProcessError, KeyboardInterrupt):
            remote('clean', token)
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Compare the database and preview supporting files without uploading or pulling')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--skip-db', '--skip-database', action='store_true',
                      help='Sync code and supporting files including the exercise pack, leaving the main library untouched')
    mode.add_argument('--force', action='store_true', help='Replace even an identical or newer Denver database')
    args = parser.parse_args()
    try:
        sync(args.check, args.force, args.skip_db)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
