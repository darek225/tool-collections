# DupFinder

DupFinder walks a folder tree, finds files with identical content, and tells you how much space the extra copies are wasting. It is read-only: it never deletes, moves, or modifies anything. The report is the whole product. What you do with it is your call, by hand.

Single Python 3 file, standard library only. No accounts, no services, nothing leaves your machine.

## How it stays fast

Files are grouped by size first. Only files whose size matches another file ever get hashed (SHA-256), so a big tree costs a directory walk plus a handful of reads, not a full hash of everything.

## Run it

```bash
python3 dup_finder.py <folder> [--min-size BYTES] [--top N]
```

- `--min-size` ignores files smaller than the given byte count.
- `--top N` shows only the N groups wasting the most space. The total at the end always covers every group.

## Example

Real run on this machine, over a 646 MB folder of uploaded files and media (1,030 files):

```text
$ python3 dup_finder.py ~/workspace/user --top 6
DupFinder report for /home/hatch/workspace/user
Read-only scan: nothing was deleted, moved, or modified.
Files scanned: 1030 (hashed 137, symlinks skipped 0, unreadable 0)

Group 1: 4 copies x 3.0 MB each, 9.0 MB wasted
  ...
Group 3: 2 copies x 4.3 MB each, 4.3 MB wasted
  /home/hatch/workspace/user/files/Snapchat-1844283824_1_5833.mp4
  /home/hatch/workspace/user/media_library/video/98/9858446...mp4
...

Total: 56 duplicate groups, 79.6 MB in extra copies.
```

Only 137 of the 1,030 files needed hashing, and the scan took under 3 seconds. Group 3 was checked by hand: both files are 4,558,304 bytes with the same SHA-256, so one extra copy at 4.3 MB wasted is exactly right.

Symlinks are skipped, not followed, and unreadable files are counted in the header line instead of crashing the scan.

## Smoke test

```bash
python3 smoke_test.py
```

Builds a fixture tree with the same content planted in three subfolders, a same-size pair with different content (which must not group), two empty files, and a unique file. Checks the grouping, the wasted-space math, the hash-only-on-collision behavior, and the CLI's error handling. Prints PASS when all of it holds.
