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
