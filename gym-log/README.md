# GymLog Totals

GymLog Totals reads a plain text workout log and prints per-exercise numbers: total volume, total sets and reps, the best set, and a PR progression with an estimated one-rep max (Epley formula) for every session where the best set improved. It is a single-file Python 3 tool, standard library only, no dependencies.

Who it is for: anyone who tracks training in a simple text file and wants totals and progress per lift without a spreadsheet or an app account.

The log format is one line per exercise per day: a date, the exercise name, and one or more sets written as sets x reps x weight, separated by commas. For example `2026-11-16, Squat, 3x5x95` means 3 sets of 5 reps at 95 on 2026-11-16. Lines starting with `#` are comments.

## Worked example

The file `sample-log.txt` in this directory holds three weeks of training (2026-11-16 to 2026-12-06) for Squat, Bench Press, Deadlift, and Pull-Up. Run:

```bash
python3 gym_log.py sample-log.txt
```

The Squat section of the output:

```text
Exercise: Squat
  Total volume: 9670 lb
  Total sets: 19
  Total reps: 90
  Best set: 2x5x120 on 2026-12-04, estimated 1RM: 140.0 lb
  PR progression:
    2026-11-16: 3x5x95, estimated 1RM: 110.8 lb
    2026-11-20: 3x5x100, estimated 1RM: 116.7 lb
    2026-11-23: 3x5x105, estimated 1RM: 122.5 lb
    2026-11-27: 3x5x110, estimated 1RM: 128.3 lb
    2026-11-30: 3x5x115, estimated 1RM: 134.2 lb
    2026-12-04: 2x5x120, estimated 1RM: 140.0 lb
```

The full report repeats the same block for Bench Press, Deadlift, and Pull-Up, under a header that gives the unit, the date range, and the entry count. Use `--unit kg` to label the output in kilograms; the label changes, the numbers are not converted.

## Usage

```
python3 gym_log.py LOGFILE [--unit lb|kg]
```

- `LOGFILE` is the path to the workout log.
- `--unit lb|kg` (default `lb`) only labels the output. It converts nothing. The numbers are always in whatever unit the log itself uses.

## Input format

One exercise entry per line, exactly:

```
YYYY-MM-DD, Exercise Name, SETSxREPSxWEIGHT
```

The set spec may repeat comma-separated for multiple set groups on the same line:

```
2026-12-01, Squat, 3x5x100, 1x3x110
```

Rules:

- Sets and reps are positive whole numbers. Weight is 0 or more and may be a decimal such as 102.5.
- Bodyweight entries use weight 0, for example `3x10x0`. They count toward sets and reps and add zero volume.
- Blank lines and lines starting with `#` are ignored.
- Any other line that does not parse is not guessed at. It is counted and listed by line number in the "Lines not read" section at the end of the output.

## What it computes

Per exercise, with sections sorted by total volume descending:

- Total volume: the sum of sets times reps times weight over all entries for that exercise.
- Total sets and total reps.
- Best set: the single set group with the highest estimated one-rep max. Ties are broken by heavier weight, then by earliest date.
- PR progression: entries are walked in date order. A PR event is the first date the exercise's best estimated one-rep max, over all set groups up to that date, reaches a new high. One PR event is printed per date, with the date, the set, and the estimated one-rep max. A later set with an equal estimated one-rep max is not a new PR.

The report also prints the date range covered, the entry count, and the lines-not-read count.

## Estimated one-rep max

The Epley formula is used:

```
estimated 1RM = weight * (1 + reps / 30)
```

The formula is applied as stated to all sets, including 1-rep sets. That means a 1-rep set returns weight times 1.0333, not the weight itself. This choice is also stated in the tool's output header.

Internally, values are held as exact fractions. Comparisons for best set and PR events use the unrounded values. The printed one-rep max is rounded to 1 decimal for display only.

## Exit codes

- 0: success. Unread lines are allowed, as long as at least one entry parsed.
- 1: the file is missing or unreadable, or zero entries parsed.
- 2: usage error, such as a missing argument or an invalid `--unit` value.

Errors are one plain line to stderr. The tool does not print tracebacks.

## Sample

`sample-log.txt` is a realistic 3-week log with 4 exercises: Squat, Bench Press, Deadlift, and Pull-Up (bodyweight). Bench Press stalls at 65 lb after 2026-11-23, so its PR list stops there. Running:

```
python3 gym_log.py sample-log.txt
```

prints:

```
GymLog Totals
Unit: lb (label only, no conversion)
Formula: estimated 1RM = weight * (1 + reps / 30) (Epley), applied to all sets including 1-rep sets
Date range: 2026-11-16 to 2026-12-06
Entries: 23
Lines not read: 0

Exercise: Squat
  Total volume: 9670 lb
  Total sets: 19
  Total reps: 90
  Best set: 2x5x120 on 2026-12-04, estimated 1RM: 140.0 lb
  PR progression:
    2026-11-16: 3x5x95, estimated 1RM: 110.8 lb
    2026-11-20: 3x5x100, estimated 1RM: 116.7 lb
    2026-11-23: 3x5x105, estimated 1RM: 122.5 lb
    2026-11-27: 3x5x110, estimated 1RM: 128.3 lb
    2026-11-30: 3x5x115, estimated 1RM: 134.2 lb
    2026-12-04: 2x5x120, estimated 1RM: 140.0 lb

Exercise: Bench Press
  Total volume: 6675 lb
  Total sets: 21
  Total reps: 105
  Best set: 3x5x65 on 2026-11-23, estimated 1RM: 75.8 lb
  PR progression:
    2026-11-16: 3x5x60, estimated 1RM: 70.0 lb
    2026-11-23: 3x5x65, estimated 1RM: 75.8 lb

Exercise: Deadlift
  Total volume: 3950 lb
  Total sets: 4
  Total reps: 20
  Best set: 1x5x205 on 2026-12-02, estimated 1RM: 239.2 lb
  PR progression:
    2026-11-18: 1x5x185, estimated 1RM: 215.8 lb
    2026-11-25: 1x5x195, estimated 1RM: 227.5 lb
    2026-12-02: 1x5x205, estimated 1RM: 239.2 lb

Exercise: Pull-Up
  Total volume: 0 lb
  Total sets: 19
  Total reps: 176
  Best set: 3x8x0 on 2026-11-16, estimated 1RM: 0.0 lb
  PR progression:
    2026-11-16: 3x8x0, estimated 1RM: 0.0 lb

Lines not read:
  (none)
```

## Smoke test

```
python3 smoke_test.py
```

The test builds a fixture log with two exercises on the same day, a 3-event Squat PR progression where a later equal-1RM set adds no PR, a bodyweight entry, a 1-rep set, and one malformed line, then runs the tool by subprocess and asserts the hand-computed values exactly, including Epley numbers recomputed with fractions in the test. It prints PASS or FAIL with the assertion count. Current result: PASS, 46 assertions.

## Known limits

- Exercise names are matched exactly, including case. `squat` and `Squat` are two different exercises in the report.
- The unit flag is a label only. A log that mixes lb and kg entries is summed as written, with no conversion and no warning.
- One PR event is printed per date per exercise, using that date's best set group, even if two set groups on the same date each beat the previous best in turn.
- Bodyweight work with added weight has no special syntax. Log the added weight as the weight if that is how you track it, or keep weight 0 for pure bodyweight.
- The Epley estimate is a formula, not a measured max. It is least reliable at high rep counts, and this tool applies it the same way at every rep count.
- Dates must be real calendar dates in YYYY-MM-DD form. Lines with any other date form are counted as not read.
