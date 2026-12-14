# BackupAge

BackupAge scans folders you point it at, groups the files it finds, and
reports the newest and oldest file in each group. A group whose newest file
is older than a threshold you set is flagged STALE, which is how you spot a
backup job that quietly stopped running. It is read-only: it only stats
files, never writes, deletes, or opens file contents.

## Grouping rule

- Subfolder mode: each immediate subfolder of a scanned folder is one group
  (all files under it, recursively). Files sitting directly in the scanned
  folder form a group named "(root)".
- Pattern mode: the group key is derived from the file name. Take the stem,
  remove a trailing date, time, or sequence tail (trailing runs of digits,
  dashes, underscores, dots, and date-like tokens such as 2026-12-12,
  20261212, v2, #3), and lowercase what remains. If nothing remains, the
  full stem is used. Files are grouped across the whole scanned tree by
  this key, and the group label shows the pattern. Example: db-2026-12-10.sql
  and db-2026-12-11.sql both group under "db".
- Auto mode (default): subfolder mode when a scanned folder has at least
  one immediate subfolder containing files, otherwise pattern mode. The
  decision is made per folder. When multiple folders are given, group
  labels are prefixed with the folder path to avoid collisions.

The same rule is printed in the header of every report, along with the mode
that was actually used for each folder.

## Usage

    python3 backup_age.py FOLDER [FOLDER ...] [--stale-days N] [--today YYYY-MM-DD] [--group auto|subfolder|pattern] [--fail-on-stale]

Each folder is scanned recursively for regular files. Per group the report
shows: group name, file count, total size in bytes and human readable form,
the newest file (name, date, age in whole days), the oldest file (name,
date), and a STALE flag when the newest file's age in days is strictly
greater than --stale-days. Age is (today minus the file's local calendar
date from its mtime) in days. Groups are sorted by newest age descending,
so the stalest group comes first. A summary line gives the group count and
the stale count.

## Flags

- --stale-days N: stale threshold in days (default 7). A group is stale
  only when its newest age is strictly greater than N, so an age exactly
  equal to N is not stale.
- --today YYYY-MM-DD: override today's date, for tests and reproducible
  demos. Default is the current local date.
- --group auto|subfolder|pattern: grouping mode (default auto), see the
  grouping rule above.
- --fail-on-stale: exit 1 when any group is stale, for scripts and watchers.

## Exit codes

- 0: success (and, with --fail-on-stale, no group is stale).
- 1: only with --fail-on-stale, when at least one group is stale.
- 2: bad input, such as a missing folder or a bad --today value. The error
  is a clean one-line message, no traceback.

## Limits

- Pattern grouping is a heuristic. Names with no date or sequence tail
  group under their whole stem, and two different jobs that share a name
  prefix will land in one group. The report shows the groups it inferred,
  so a wrong group is visible.
- Ages use file modification times and whole days. A file copied with its
  timestamps preserved reports the source age, not the copy date.
- Symbolic links to regular files are followed by stat; unreadable files
  are skipped silently.
- Empty folders and folders with no regular files produce zero groups and
  a summary line, not an error.

## Example

Real run on this machine, 2026-12-13, against a real backups folder
(/home/hatch/workspace/andola/ops-backups, which holds dated JSON backups
of Andola operations state). Auto mode picked pattern mode because the
folder has no subfolders:

    BackupAge report
    Today: 2026-12-13
    Stale threshold: newest file age > 7 days
    Grouping mode requested: auto
    Grouping mode used: /home/hatch/workspace/andola/ops-backups: pattern
    Grouping rule: subfolder mode makes each immediate subfolder of a scanned folder one group (all files under it, recursively) and files directly in the scanned folder form a group named (root). Pattern mode groups files across the whole tree by a key derived from the file name: the stem with any trailing date, time, or sequence tail removed, lowercased. Auto mode uses subfolder mode when a scanned folder has at least one immediate subfolder containing files, otherwise pattern mode.

    Group: latest-state
      Files: 1
      Total size: 312 bytes (312 B)
      Newest: latest-state.json 2026-12-06 age 7 days
      Oldest: latest-state.json 2026-12-06
      Status: OK
    Group: ops-backup
      Files: 2
      Total size: 270077 bytes (263.7 KB)
      Newest: ops-backup-2026-12-06.json 2026-12-06 age 7 days
      Oldest: ops-backup-2026-11-04.json 2026-11-04
      Status: OK
    Summary: 2 groups, 0 stale

Hand check: the ops-backup group count of 2 and its newest file
(ops-backup-2026-12-06.json, dated 2026-12-06) were verified against ls
and stat output for the same folder before being quoted here. Both groups
sit at age 7, which is not stale because the flag needs an age strictly
greater than the default threshold of 7.

## Smoke test

    python3 smoke_test.py

Builds fixture trees in a temp dir: a subfolder fixture (daily, newest age
1, not stale; weekly, newest age 22, stale) and a pattern fixture
(db-2026-12-10.sql, db-2026-12-11.sql, photos-2026-01-01.zip grouping into
"db" and "photos"). It asserts exact counts, sizes, newest and oldest names
and ages, stale flags, sort order, and exit codes, including --fail-on-stale
returning 1 and bad input returning 2. Current result: 39 passed, 0 failed.
