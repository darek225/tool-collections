# VoiceNote Sorter

Sorts a folder of voice memos into dated `YYYY/MM` subfolders and builds an
HTML index of what was sorted. It finds audio files (`.m4a`, `.mp3`, `.wav`,
`.ogg`, case-insensitive) by scanning the given folder recursively, reads
each file's duration with ffprobe, and plans a move into
`<folder>/YYYY/MM/<filename>`.

Files already inside a `YYYY/MM` dated subfolder are skipped, as are
`index.html` and the undo log, so re-running the tool on a sorted folder is
stable and does nothing new.

## Dry run is the default

Running the tool with no flags is a DRY RUN. It prints the full move table
(source, destination, date, date source, duration, size) and a summary, and
writes NOTHING: no moves, no index, no undo log. You must pass `--apply`
before anything on disk changes.

## Usage

```
python3 voice_note_sorter.py <folder>              # dry run (default)
python3 voice_note_sorter.py <folder> --apply      # sort, write index and undo log
python3 voice_note_sorter.py <folder> --undo       # undo the last --apply run
python3 voice_note_sorter.py <folder> --undo --undo-log PATH   # custom undo log path
```

Modes:

- Dry run (no flags): print the planned moves and a summary. Nothing is
  written.
- `--apply`: perform the moves, creating `YYYY/MM` directories as needed.
  Then write `<folder>/index.html` listing every sorted memo with a link to
  its new relative location, its date, its duration (mm:ss, or "unknown"),
  and its size. Also write an undo log (default
  `<folder>/voice-note-sorter-undo.json`) recording every move (absolute
  from and to paths), every directory created, and that `index.html` was
  created.
- `--undo`: read the undo log, move everything back to its original
  location, remove created directories that are now empty, delete
  `index.html` if the logged run created it, and delete the undo log itself
  at the end. If the undo log is missing, the tool prints a clean error and
  exits with code 2.

## Date precedence

Each file's date is decided in this order, and the table shows which source
was used for every row:

1. A date embedded in the filename: a `YYYY-MM-DD` or `YYYYMMDD` pattern
   appearing anywhere in the name. The date is validated as a real calendar
   date; if it is invalid, the tool falls through to the next source.
2. The file's modification time (mtime).

## Collisions

The tool never overwrites an existing file. If the destination already
exists, it appends a numeric suffix before the extension (`name_2.ext`,
`name_3.ext`, and so on) and reports the rename in the output table.

## Durations

Duration comes from `ffprobe` (format duration, in seconds). If ffprobe
fails or returns nothing, the duration is listed as "unknown"; the file is
still sorted and listed, never dropped.

## Exit codes

- 0: success, including a dry run.
- 2: bad input (missing folder, missing undo log), with a clean error
  message and no traceback.

## Limits

- Sorting and indexing only. There is no transcription, no speech to text,
  and no content analysis of any kind.
- Dates come only from the filename or the modification time. Audio metadata
  tags are not read.
- Undo restores the layout recorded in the undo log. If files were moved by
  hand after `--apply`, undo reports the missing ones and continues.

## Example

Fixture folder `/tmp/vns-example/memos` with three files: `2026-03-04
call.m4a` (3 seconds), `20251102 note.wav` (7 seconds), and `memo.mp3`
(5 seconds, modification time set to 2025-01-15 12:00 local). Actual
dry-run output:

```
$ python3 voice_note_sorter.py /tmp/vns-example/memos
Dry run: nothing will be written. Re-run with --apply to sort.
20251102 note.wav -> 2025/11/20251102 note.wav | date 2025-11-02 (filename) | duration 0:07 | size 603.0 KB
2026-03-04 call.m4a -> 2026/03/2026-03-04 call.m4a | date 2026-03-04 (filename) | duration 0:03 | size 27.0 KB
memo.mp3 -> 2025/01/memo.mp3 | date 2025-01-15 (mtime) | duration 0:05 | size 39.6 KB
Summary: Would move 3 file(s), total size 669.6 KB.
```

Nothing was moved or written by that run.
