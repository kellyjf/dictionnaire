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
example batch, `exemples_robert_luna`. Back up the full visual reader and
its original artwork separately. Voyelles uses a separate profile and
optional exercise pack. See [additional files](ubuntu.md#visual-reader-and-voyelles).

## Backup and recovery

Quit the app and stop all writers, then copy `data/dictionnaire.db` to
private storage. Alternatively, `python src/transfer.py` makes a private
archive with a consistent SQLite snapshot and the project code. Restore
into an empty directory with compatible code. Launch `python src/gui.py`
to recreate viewer files. Keep a backup of any existing library. There is
no automatic merge between computers.

The `--dictionary-only` archive contains `exports/dictionary-only.db` with
only the tables from `src/schema.sql`. It omits the books, questions and
study history. Never install it over the consolidated library.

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

Open **Sauvegarder…** in the dictionary toolbar. Choose a mounted volume,
or use **Autre dossier…** to select an existing folder. **Actualiser**
rescans after you insert a drive. The app remembers the last successful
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

Sync Denver first. The backup requires a consolidated library and writes
one new `Dictionnaire-<timestamp>.db` file with the embedded books, pictures
and personal history. The app may stay open. The script checks free space,
SQLite integrity and foreign keys before publishing the file. It leaves
previous backups in place.

Backups contain personal data in plaintext. Keep the drive secure. To
restore, close all writers and the GUI, preserve the current database,
and copy the dated file back as `data/dictionnaire.db`. Use the matching
code version. See the viewer file guidance above if existing images
differ from the restored versions.
