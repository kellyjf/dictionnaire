# One-file library

The Mac uses **data/dictionnaire.db**. It contains vocabulary and Le Robert,
grammar and its full-text index, Difficultés, Nuances, etymologies, questions,
study settings, reviews and card media. Grammar keeps its table `pages`.
The usage guides use `pages_difficultes`. Existing IDs and links are preserved.

The `library_files` table holds the viewer PDFs, OCR editions and attached
Nuances pictures. On startup the GUI restores missing copies under `sources/`
and `exports/`, checking their hashes and retaining timestamps. Allow space
for the library and the extracted PDFs. Existing copies take precedence.
To recover a damaged viewer copy, move it aside and restart the GUI.
Use the GUI to add new pictures or Difficultés books. Manually replacing
PDFs or regenerating independent exports does not update embedded copies.

Machine-specific preferences such as recent searches, installed voices,
Python packages, spaCy models and credentials stay on each computer.
Original scans used only for rebuilding, OCR work files and past backups
remain separate. Keep the library private.

The dictionary also holds the visual catalog and, after the first paid
example batch, `exemples_robert_luna`. The [USB backup](#usb-backups) includes the
external visual reader and artwork. Voyelles uses a separate profile and
optional exercise pack. See [additional files](ubuntu.md#visual-reader-and-voyelles).

## Backup and recovery

Quit the app and stop all writers, then copy `data/dictionnaire.db` to
private storage. Alternatively, `python src/transfer.py` makes a private
archive with a consistent SQLite snapshot and the project code. Restore
into an empty directory with compatible code. Launch `python src/gui.py`
to recreate viewer files. Keep a backup of any existing library. There is
no automatic merge between computers.

The `--dictionary-only` archive contains `exports/dictionary-only.db` with
only the tables from `src/schema.sql`. It omits the books, questions,
study history and personal expression additions, revisions and sources.
Keep a full library backup to retain those changes. Never install the
lexical archive over the consolidated library.

## Older split installations

The Mac migration is complete. The old component databases are retained
as snapshots. The GUI and Nuances loader select the merged database by
the presence of `library_files`. On split installations they continue to
use their original paths.

For another complete split installation, stop the GUI and all writers.
Run `python src/consolidate.py` for a trial on a temporary copy. It needs
the four component databases, the viewer PDFs and `exports/etymologies.json`.
After a successful trial, `python src/consolidate.py --apply` makes a
`data/before-merge-*.db` backup and migrates in one transaction. It refuses
to run twice. To roll back, quit all writers, preserve the merged file,
and restore the pre-merge backup alongside the original component files.
Changes since migration remain in the merged file.

## USB backups

Choose **Bibliothèque → Sauvegarder…** or click the archive box on the
dictionary toolbar. Choose a mounted volume or use **Autre dossier…** to
select an existing folder. Click the circular arrows (**Actualiser**) to
rescan after inserting a drive. The app remembers the last successful
destination on this computer. Wait for **Sauvegarde vérifiée** and eject
the drive through the operating system before unplugging it.

The terminal uses the same preference. From the project root run

```sh
.venv/bin/python src/backup.py --list
.venv/bin/python src/backup.py
.venv/bin/python src/backup.py --last
.venv/bin/python src/backup.py --destination "/path/to/mounted/folder"
```

These are alternatives. Without arguments, enter a number or press Return
to accept the previous destination. `--last` fails if it is unavailable.
Linux detection uses lsblk and macOS uses diskutil. Use the folder picker
for volumes the system does not identify as removable.

Use the backup on each machine whose local history matters. Sync the
dictionary first if Denver needs a newer library. Sync does not merge
machine-local profiles or settings. Never overwrite newer study history.

The default output is one dated ZIP. Select **Separate databases and
supporting files into multiple ZIPs** or run

```sh
.venv/bin/python src/backup.py --last --split
```

Split mode makes a dated folder with numbered, independently readable
ZIPs. Databases come first. FAT32 drives use this mode automatically
above 3,900 MiB. Individual files are kept whole. For a single file over
3,900 MiB use an exFAT drive and leave split mode off. The estimate uses
uncompressed sizes. Allow local temporary space for the largest database.

Each SQLite database gets a consistent snapshot, integrity check and
foreign key check. The app can stay open. Finish any large imports, media
edits or file syncs first. The backup verifies each ZIP before publishing
the set and leaves prior backups alone. Keep the drive secure. These
archives are **unencrypted** and contain personal history.

### Contents

- `data/dictionnaire.db`, the local Voyelles practice database and exercise
  pack, and the standalone Voyelles profile when present. Add
  `--profile /path/to/custom.db` to include a custom Voyelles profile.
  These databases preserve calibration, performance and review history.
- PDFs under `sources/` and `exports/`, Nuances and visual artwork, study
  media, local Piper models and OCR trained data.
- Grammar history and supported preferences, plus portable Qt settings
  for the dictionary and grammar windows, including recent words.
- The first ZIP contains `manifest.json`. Check it for the complete set.
  Only files present on this machine are included. Missing assets on
  another computer cannot be recovered from this backup.

Git supplies the code. Recreate the virtual environment, spaCy model,
system voices and credentials separately. Old database backups, caches,
symlinked assets and unrelated exports such as API receipts are excluded.

### Restore a ZIP backup

1. Close the applications and loaders. Preserve the current project data
   and profiles. Extract every ZIP from the same backup into one empty
   folder. Check the extracted paths against `manifest.json`.
2. Restore `data/`, `sources/` and `exports/` to a compatible checkout.
   Preserve the original folder structure. Do not mix a restored SQLite
   database with previous journal, WAL or SHM files.
3. Copy `local/grammaire/` to `~/.config/grammaire/` or the configured
   `GRAMMAIRE_CONFIG_DIR`. Restore `local/Voyelles/` to
   `~/Library/Application Support/Voyelles/` on macOS or
   `${XDG_DATA_HOME:-~/.local/share}/Voyelles/` on Ubuntu.
   For custom profiles, use the file under `local/custom/` with
   `voyelles --profile`. Reopen any external packs under `local/packs/`
   from their new location in the trainer.
4. To import the saved Qt preferences, run the following with the path
   to the extracted folder. This replaces matching settings on this machine.

```sh
.venv/bin/python src/backup.py --restore-preferences "/path/to/extracted"
```

Reopen the dictionary and verify a PDF, a recent word and the Voyelles
Progress page before discarding an older copy. For legacy single-file
backups, restore the dated `.db` as `data/dictionnaire.db`. Those backups
contain only the consolidated library.
