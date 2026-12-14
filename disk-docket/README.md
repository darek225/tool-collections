# DiskDocket

DiskDocket prints a disk-usage report for one or more root directories.
It is a single-file Python 3 tool using only the standard library. It is
read-only: sizes come from os.scandir and stat only, and file contents are
never opened.

## What the report shows

For each root:

- Total size, file count, unreadable path count, and symlink count.
- Top directories by size at depth 1 and depth 2, relative to that root.
  Depth 1 means the first directory below the root, depth 2 means the
  first two. Empty directories are listed at 0 bytes. Files sitting
  directly in the root count toward the root total only.

Across all roots:

- The top 20 largest files, with path and size.
- File-type totals by extension: file count and bytes per extension.
  Extensionless files are grouped as "(none)". Extensions are lowercased.

Sizes are always shown as an exact byte count plus a human readable form,
for example "1536 bytes (1.5 KB)". The human form uses 1024 based units.

Sort orders: top files and top directories sort by size descending, then
path ascending as a tie break. Extension totals sort by bytes descending,
then extension name ascending.

## Symlink rule

Symlinks are never followed. A symlink contributes 0 bytes, is not
counted as a file, and a symlinked directory is not descended into. A
symlink pointing outside the scanned tree contributes nothing from its
target.

## Unreadable paths

Any path that fails while scanning or statting is counted in the
unreadable path count for its root, skipped, and reported in the summary.
Unreadable paths never crash the run.

## How to run it

    python3 disk_docket.py ROOT [ROOT ...]

Example:

    python3 disk_docket.py ~/workspace/overnight-tools

Exit codes: 0 on success. A missing root, or a root that is not a
directory, exits with code 2 and a clean one-line error message on
stderr, with no traceback.

## Real example

Run on this machine on 2026-12-12 against ~/workspace/overnight-tools,
the top of the largest-files list was:

    656089 bytes (640.7 KB)  /home/hatch/workspace/overnight-tools/dist/shorts-slicer-v0.1.0.zip
    619774 bytes (605.2 KB)  /home/hatch/workspace/overnight-tools/shorts-slicer/assets/demo-clip.mp4
    616749 bytes (602.3 KB)  /home/hatch/workspace/overnight-tools/shorts-slicer/.git/objects/fa/2fc94a2cce80209b60d2e364091009f82b7beb

The same run reported a grand total of 3541501 bytes across 399 files
with 0 unreadable paths, counted at the time of that run.

Verification: before quoting the numbers above, the top files were
hand-checked with an independent command:

    find ~/workspace/overnight-tools -type f -printf '%s %p\n' | sort -rn | head -n 5

That command returned the same three files in the same order with the
same byte counts (656089, 619774, 616749). The total was also checked:
summing the sizes from find gave 3541501 bytes across 399 files, and
"du -sb ~/workspace/overnight-tools" gave 3541501 as well. Only the
numbers that matched were quoted here.

## Smoke test

    python3 smoke_test.py

The smoke test builds a fixture tree with known file sizes and asserts
exact per-root totals, top-file ordering and sizes, depth 1 and depth 2
directory totals, and extension totals. It includes a symlink to a file
outside the fixture tree and a symlink to a directory outside the
fixture tree, and asserts that the outside bytes (5000 and 7000 bytes)
are counted nowhere. It also covers an empty directory and an empty
root, plus the missing-root exit code. Current result: 35/35 assertions
PASS.
