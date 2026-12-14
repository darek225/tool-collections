# RenameRodeo

Safety-first batch file renamer. Single-file Python 3, standard library only.

RenameRodeo renames the top-level files of one folder according to a set of
rules. It does not recurse into subfolders, and directories are never
renamed. The default mode is a dry-run: it prints the full old -> new plan
and changes nothing on disk. Nothing is ever overwritten.

## Usage

```
python3 rename_rodeo.py FOLDER [rules] [--apply]
python3 rename_rodeo.py FOLDER --undo
```

## Rules (applied in this fixed order)

1. Find/replace: `--find TEXT --replace TEXT`
   Plain substring replacement, applied to the stem only. The extension is
   preserved. If `--replace` is omitted, the found text is removed.
2. Case change: `--case lower|upper|title`
   Applied to the stem only. The extension is kept unchanged, so
   `Report.TXT` with `--case lower` becomes `report.TXT`.
3. Prefix and suffix: `--prefix TEXT`, `--suffix TEXT`
   The prefix goes at the front of the stem. The suffix goes at the end of
   the stem, before the extension.
4. Sequence numbering: `--number`
   Adds a zero-padded counter at the very front of the name, ordered by
   sorted original filename. `--start N` sets the first number (default 1)
   and `--digits D` sets the padding width (default 3), so the default
   produces names like `001_photo.jpg`.

At least one rule is required. Running with no rules is an error.

## Safety behavior

- Dry-run is the default. `--apply` performs the renames.
- Collision detection runs before any rename. If two files map to the same
  new name, or a new name already exists in the folder as a different file,
  the whole apply aborts: all conflicts are printed, zero renames are
  performed, and the exit code is nonzero.
- Files whose computed new name equals the old name are skipped and listed
  as unchanged.
- `--apply` writes an undo log named `rename_rodeo_undo.json` into the
  target folder, recording every old/new pair. The undo log file itself is
  always excluded from renaming.
- `--undo` reads the undo log and reverses the last apply exactly,
  restoring the original names, then removes the log. If a renamed file is
  missing or an original name is blocked, undo aborts without changing
  anything.
- Bad input (missing folder, no rules given) prints a clean error message
  and exits nonzero. No tracebacks.

## Real example

A sample folder with three files:

```
$ ls -1 /tmp/rr-demo
IMG 4021.jpg
IMG 4022.jpg
Trip Notes.txt
```

Dry-run (the default). Nothing on disk changes:

```
$ python3 rename_rodeo.py /tmp/rr-demo --find "IMG " --replace "photo-" --case lower --suffix "_2026"
DRY RUN (no changes made). Plan:
IMG 4021.jpg    ->  photo-4021_2026.jpg
IMG 4022.jpg    ->  photo-4022_2026.jpg
Trip Notes.txt  ->  trip notes_2026.txt
3 file(s) would be renamed, 0 unchanged.
Re-run with --apply to perform these renames.
```

Apply, then undo:

```
$ python3 rename_rodeo.py /tmp/rr-demo --find "IMG " --replace "photo-" --case lower --suffix "_2026" --apply
Renamed 3 file(s):
IMG 4021.jpg    ->  photo-4021_2026.jpg
IMG 4022.jpg    ->  photo-4022_2026.jpg
Trip Notes.txt  ->  trip notes_2026.txt
Undo log written to /tmp/rr-demo/rename_rodeo_undo.json

$ python3 rename_rodeo.py /tmp/rr-demo --undo
trip notes_2026.txt  ->  Trip Notes.txt
photo-4022_2026.jpg  ->  IMG 4022.jpg
photo-4021_2026.jpg  ->  IMG 4021.jpg
Undo complete: 3 file(s) restored. Undo log removed.
```

## Testing

```
python3 smoke_test.py
```

The smoke test builds its own fixtures in a temp dir and exercises the real
CLI: dry-run correctness with an untouched disk, apply with contents and
undo log verified, undo restoring names and contents byte-for-byte, both
collision cases aborting with zero renames, and clean errors on bad input.
