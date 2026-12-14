# BackupWindow

BackupWindow reads a backup run log (actual runs, not a schedule) and a
stated nightly window, and reports how the runs fit the window: which
runs started and finished inside it, which finished late and by how
much, which started early, which ran fully outside it, and which runs
overlapped each other. Single Python file, standard library only.

## Input formats

The log file is CSV or plain text. CSV is detected by a header line
containing `job` and `start`; anything else is parsed as plain text.

CSV columns:

```
job,start,duration_min
```

- `job`: name of the backup job.
- `start`: ISO datetime, for example `2026-12-08T01:12:00`.
- `duration_min`: run length in whole minutes.

Plain text form: one run per line.

```
YYYY-MM-DD HH:MM <job> <duration>m
```

Example: `2026-12-08 01:12 nightly-full 74m`

Lines that parse neither way are counted and listed by line number at
the end of the report. They are never silently dropped. A missing file
prints a one-line error and exits nonzero, with no traceback.

## The window

Set the window with `--window HH:MM-HH:MM`. The default is
`01:00-05:00`. The window may cross midnight, for example `22:00-03:00`.

Anchoring rule: each run is anchored to the window instance that starts
on the run's calendar date. If the window crosses midnight and a run
starts in the early hours before window close, it belongs to the window
that started on the previous date. Example: with a `22:00-03:00`
window, a run starting at 01:12 on Dec 8 belongs to the window that
opened at 22:00 on Dec 7, not to the window that opens at 22:00 on
Dec 8. The report header prints this rule.

## Output

Runs print in start order. Each run line shows the job, start, end
(start plus duration), duration, whether it started in the window,
whether it finished in the window, its overrun minutes, its early
minutes, and its flags.

Definitions:

- Overrun: minutes a run ends after window close, counted when the run
  was in the window at close time (it started at or before window
  close) and ends after it. A run that starts after window close is
  fully outside, not late, and its overrun is 0.
- Early start: a run that starts before window open, flagged with the
  number of minutes early.
- COLLISION: a run is flagged if it overlaps any other run. Both runs
  in an overlapping pair are flagged.
- Fully outside: a run that does not overlap its window at all.

The summary prints: total runs, runs fully in window, runs finishing
late (with total overrun minutes, and the worst overrun with its job
and date), runs starting early, runs fully outside the window, and the
collision count (runs flagged and overlapping pairs). A worst overruns
list shows the top 3 late finishes by overrun minutes.

## How to run

```
python3 backup_window.py sample-runs.csv
python3 backup_window.py sample-runs.csv --window 22:00-03:00
python3 backup_window.py my-run-log.txt --window 01:00-05:00
```

## Sample output

`sample-report.txt` is the real output of this run:

```
python3 backup_window.py sample-runs.csv
```

The sample log covers 7 nights (Dec 7 to Dec 13, 2026), 17 runs across
three jobs (nightly-full, nightly-incremental, db-dump), with the
default window of 01:00-05:00. Its summary is:

```
Summary
Total runs: 17
Runs fully in window: 15
Runs finishing late: 1
Total overrun minutes: 15
Worst overrun: 15m (db-dump, 2026-12-10)
Runs starting early: 1
Runs fully outside the window: 0
Collisions: 2 runs in 1 overlapping pair
```

The one late finish is db-dump on Dec 10, 2026, which started at 04:20
and ran 55 minutes, ending 15 minutes after the 05:00 close. The one
early start is nightly-full on Dec 11, 2026, which started at 00:45, 15
minutes before the window opened. The one collision is on Dec 12,
2026, where nightly-full (01:10, 90 minutes) and nightly-incremental
(02:20, 30 minutes) overlapped.

## What it does not do

BackupWindow reads a log of runs that already happened. It does not run
backups, schedule backups, or change any backup job. It does not check
whether a scheduled run is missing from the log; it only reports on the
runs the log contains.

## Files

- `backup_window.py`: the tool.
- `smoke_test.py`: builds a fixture log with an in-window clean run, a
  late finish, a fully outside run, two overlapping runs, and one
  malformed line, and checks the per-run flags and summary counts
  exactly. Run it with `python3 smoke_test.py`.
- `sample-runs.csv`: sample run log, 7 nights, 17 runs.
- `sample-report.txt`: the output of running the tool on the sample.

## Requirements

Python 3. Standard library only. No dependencies to install.
