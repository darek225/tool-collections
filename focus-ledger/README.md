# FocusLedger

FocusLedger is a personal focus and time ledger report generator. It reads a plain text log of focus blocks and writes one self-contained HTML report page with totals per project and per day, the longest block, and the current streak, and it prints a short plain text summary to stdout.

It is for anyone who logs work sessions in a text file and wants a weekly picture of where the time went without a tracking service. It is a single Python 3 file and uses only the standard library. It is pure local: no accounts, no network, and no external assets in the report (all CSS is inline).

Worked example, using the sample week in this folder:

```
$ python3 focus_ledger.py sample-week.txt --out sample-report.html
Total focus time: 900 minutes (15:00)
Totals per project:
  project: 360 minutes (6:00)
  school: 300 minutes (5:00)
  business: 210 minutes (3:30)
  (untagged): 30 minutes (0:30)
Current streak: 7 day(s)
Malformed lines: 0
Report written to: sample-report.html
```

## How to run

```
python3 focus_ledger.py <logfile> [--out PATH]
```

- `<logfile>`: path to the plain text log.
- `--out PATH`: optional. Output HTML path. Default is `focus-report.html` in the current directory.

On success it also prints a short plain-text summary to stdout: totals per project, the current streak, and the malformed line count.

Run the smoke test with:

```
python3 smoke_test.py
```

## Input format

A plain text log, one block per line. Blank lines and lines starting with `#` are ignored.

Fields are separated by ` | `. Two line forms:

1. Range form: `START -> END | label | #project`

   START and END are `YYYY-MM-DD HH:MM` (24h). The `#project` field is optional; if absent the project is `(untagged)`. The label field is required in form but may be any text.

   Example: `2026-12-08 09:00 -> 2026-12-08 10:30 | Deep work on report | #school`

2. Duration form: `DATE DUR | label | #project`

   DATE is `YYYY-MM-DD`. DUR is like `90m`, `2h`, or `1h30m`. The block counts toward DATE. The `#project` field is optional, same as above.

   Example: `2026-12-09 1h15m | Aeration route planning | #business`

## Rules

- Overnight rule: in range form, if END is earlier than START, END rolls forward to the next day. All of a block's minutes are attributed to the day the block STARTED.
- Conservative parsing: any other line is malformed. Malformed lines are skipped, counted, and listed in the report with line number and text. The tool never crashes on bad input.
- A range block with end equal to start after the roll rule (zero length) is malformed.
- Negative or impossible durations are malformed.
- Label and project text is escaped for HTML in the report.
- Current streak definition: consecutive days with any logged focus, ending on the most recent date present in the log. This definition is also stated in the report.
- Time totals are formatted as H:MM consistently, with minutes also shown.

## What the report contains

- Total focus time overall.
- Totals per project, sorted by minutes descending.
- Totals per day, chronological.
- Longest single block: its minutes, label, project, and start date.
- Current streak (definition above).
- A per-day bar summary: one row per day with a CSS bar whose width is proportional to that day's minutes versus the maximum day.
- Malformed lines section: the count plus each malformed line listed. If there are none it says "0 malformed lines".

## Exit codes

- 0: success. The report was written and the stdout summary was printed.
- 1: clean error with no traceback, for example a missing log file or an empty log (no valid blocks).

## Real example

The sample log `sample-week.txt` covers 2026-12-07 to 2026-12-13 with school, business, and project work, a mix of both line forms, one overnight block (2026-12-11 23:00 to 2026-12-12 01:00, 120 minutes attributed to 2026-12-11), and one untagged block. It has no malformed lines. The generated report from it is saved as `sample-report.html`.

Command:

```
python3 focus_ledger.py sample-week.txt --out sample-report.html
```

Actual stdout:

```
Total focus time: 900 minutes (15:00)
Totals per project:
  project: 360 minutes (6:00)
  school: 300 minutes (5:00)
  business: 210 minutes (3:30)
  (untagged): 30 minutes (0:30)
Current streak: 7 day(s)
Malformed lines: 0
Report written to: sample-report.html
```

Actual totals: 900 minutes total (15:00). Per project: project 360, school 300, business 210, (untagged) 30. Per day: 2026-12-07 150, 2026-12-08 135, 2026-12-09 135, 2026-12-10 150, 2026-12-11 120, 2026-12-12 30, 2026-12-13 180. Longest single block: 120 minutes. Current streak: 7 days.
