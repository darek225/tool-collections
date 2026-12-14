# ShiftSwap

ShiftSwap reads a schedule CSV and runs four threshold checks against
thresholds you set yourself. It prints a plain text report grouped by
check type, plus a per-person summary.

Findings are threshold checks only. This tool does not judge legality.

## Input

A CSV file with this header:

    person,date,start,end,role

- `role` is optional. The column may be absent, or the value may be empty.
- Dates are `YYYY-MM-DD`.
- Times are `HH:MM` in 24h form.
- A shift whose end is at or before its start crosses midnight and ends
  the next day. Example: `22:00` to `06:00` is an 8 hour shift.
- A week is the ISO week (Monday to Sunday) of the shift start date.
  Weekly hours are charged to that week.
- Consecutive days are counted by shift start date.

Malformed rows (bad date, bad time, or a missing required field) are
counted and listed by line number in the report. They never crash the
tool and are never silently dropped.

## Usage

    python3 shift_swap.py schedule.csv
    python3 shift_swap.py schedule.csv --max-week-hours 40 --min-rest-hours 8 --max-consecutive-days 6
    python3 shift_swap.py schedule.csv --output report.txt

Flags and defaults:

- `--max-week-hours` (default 40)
- `--min-rest-hours` (default 8)
- `--max-consecutive-days` (default 6)

The thresholds in force print at the top of every report.

Exit codes: 0 even when there are findings, 2 for a clean error such
as a missing input file.

## Checks

1. Double bookings: two shifts for the same person that overlap.
   Touching endpoints do not overlap: a shift ending at 17:00 and the
   next starting at 17:00 are fine.
2. Rest gaps: the gap between one shift's end and the same person's
   next shift start, when it is strictly under the min-rest threshold.
   A gap exactly at the threshold is not flagged.
3. Weekly hours: total hours per person per ISO week over the cap.
   A total exactly at the cap is not flagged.
4. Consecutive days: a run of worked days longer than the limit.
   A run exactly at the limit is not flagged.

## Real example: the sample demo

`sample-schedule.csv` is a one week retail crew schedule, Monday
2026-01-05 to Sunday 2026-01-11, with 6 people and 27 shifts. It has
three planted cases: one over-cap week, one short rest gap, and one
double booking. Run it with:

    python3 shift_swap.py sample-schedule.csv --output sample-report.txt

The generated report is kept in this folder as `sample-report.txt`.
Verified headline numbers from that run:

- Valid shifts: 27
- Malformed rows: 0
- Total findings: 3
- Double bookings: 1 (Chloe Nguyen, 2026-01-07, shifts overlapping
  from 16:00)
- Rest gaps: 1 (Ben Carter, 7 hour gap between the shift ending
  2026-01-05 22:00 and the next starting 2026-01-06 05:00)
- Weekly hours: 1 (Ava Martinez, 50 hours in ISO week 2026-W02,
  threshold 40)
- Consecutive days: 0
- Per-person totals: Ava Martinez 50 hours in 5 shifts, Ben Carter
  40 hours in 5 shifts, Chloe Nguyen 32 hours in 5 shifts, Dev Patel
  40 hours in 5 shifts, Elena Brooks 24 hours in 4 shifts, Frank
  Ortiz 24 hours in 3 shifts (210 hours in total)
- Frank Ortiz works two overnight stock shifts, 22:00 to 06:00,
  which the midnight rule counts as 8 hours each.

## Smoke test

    python3 smoke_test.py

The fixture plants exactly one case of each check type, plus three
boundary cases that must not be flagged (a rest gap exactly at the
threshold, weekly hours exactly at the cap, and a run exactly at the
limit) and one midnight-crossing shift. It asserts every count
exactly, checks malformed row handling, and checks the missing file
exit code. It prints PASS and the counts on success.

## Requirements

Python 3, standard library only. No install step.
