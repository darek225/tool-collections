# SleepShift

SleepShift reads a sleep log CSV and prints a plain text report: a per-night table with durations, an overall summary, and a weekly summary. The point is the spread, not just the average. Two people can both average 7 hours with completely different consistency, and the spread lines are what show it. It is a single Python 3 file, standard library only, with no dependencies to install.

## Run commands

```
python3 sleep_shift.py sample-sleep.csv
python3 sleep_shift.py sample-sleep.csv --out sample-report.txt
python3 smoke_test.py
```

- The first argument is the path to the sleep log CSV.
- Without `--out`, the report goes to stdout. With `--out <file>`, the same report is written to that file (`-o` works too).
- `python3 smoke_test.py` runs the smoke test and prints its assertion count.

## CSV format

Header row required, with the columns `date`, `bedtime`, `wake`. Header names are matched case-insensitively. One row per night, and `date` is the date the night began (the evening date). Times are 24h, `HH:MM` or `H:MM`.

```
date,bedtime,wake
2026-11-30,23:42,7:15
2026-12-01,0:18,6:48
```

## Rules (exactly as implemented)

- Overnight rule: if the wake time is earlier than or equal to the bedtime, the wake is taken to be the next morning. Duration is wake minus bedtime under that rule.
- Suspect rule: a duration of 0 or over 16 hours is flagged SUSPECT in the per-night table but is still counted in every statistic.
- Time averaging: clock times are averaged as minutes since 12:00 noon. Each time is converted to minutes elapsed since noon (23:00 becomes 660, 01:00 becomes 780), the values are averaged, and the result is converted back. Bedtimes cluster near midnight, so a plain minutes-since-midnight average would land in the middle of the day; the noon offset avoids that. The same noon-offset values are used for the bedtime and wake spreads.
- Spread is reported two ways and labeled: the population standard deviation, and the range (max minus min). Both are printed in minutes and in H:MM form.
- Durations are printed as H:MM. Clock times are printed as HH:MM.
- Weekly summary: nights are grouped by the ISO week (year and week number) of the night date. Each week shows its night count, average duration, and average bedtime.
- Malformed rows (unparseable date or time, missing columns) never crash the run. They are counted and listed by line number at the end of the report, and excluded from every statistic. If the file has zero valid rows, the tool prints a plain error and exits nonzero.

## Real example

`sample-sleep.csv` in this folder holds 14 nights, 2026-11-30 to 2026-12-13, and `sample-report.txt` is the report generated from it. Actual lines from that report:

```
Nights counted: 14
Average duration: 7:17
Longest night: 8:38 (2026-12-12)
Shortest night: 6:14 (2026-12-11)
Average bedtime: 23:55
Average wake time: 07:12
Bedtime spread: std dev 47.9 min (0:48), range 165 min (2:45)
Wake spread: std dev 53.3 min (0:53), range 194 min (3:14)
```

The average bedtime of 23:55 looks steady. The spread is the screenshot stat: bedtimes actually ranged across 2:45 (from 22:37 to 01:22) and wake times across 3:14, with a bedtime standard deviation of 47.9 minutes. The weekly table from the same run:

```
ISO week   Nights  Average duration  Average bedtime
2026-W49   7       7:27              23:54
2026-W50   7       7:07              23:56
```

## Smoke test

```
python3 smoke_test.py
```

The smoke test uses a fixture week of 7 nights plus one malformed row. It computes the expected durations, average duration, longest and shortest nights, average bedtime and wake time, and both spreads with its own math from the raw fixture values (it does not import the tool), then asserts the printed report matches. It also asserts the malformed row is reported by line number and excluded from the stats, that `--out` writes the same report to a file, and that a file with zero valid rows exits nonzero with a plain error. It prints the assertion count and PASS or FAIL.
