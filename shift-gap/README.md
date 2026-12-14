# ShiftGap

ShiftGap reads a schedule CSV and checks every calendar day in the schedule for coverage gaps: days below a minimum headcount, days missing a required role, and days with no shifts at all. It prints a plain text report with one line per day, a header naming the thinnest day, and a summary of how many days were flagged.

## What it does

- It considers every calendar day from the earliest to the latest date in the schedule, the schedule's own range. It never invents days outside that range.
- For each day it prints the date, the headcount (distinct people scheduled that day), the total hours, and the roles present.
- The header prints the minimum headcount in force and names the thinnest day: the day with the lowest headcount, ties broken by earliest date. If several days tie at the minimum including zero days, the earliest of those days is named.
- Malformed rows (bad date, bad time, or a missing required field) are counted and listed by line number in the report. They never crash the tool and are never silently dropped.

## Flags

- UNDER MINIMUM: the day's headcount is below the minimum set by --min (default 2). A headcount exactly at the minimum is not flagged.
- MISSING ROLE: the day lacks a role named as required. Required roles come from the repeatable --require ROLE flag and/or a requirements file passed with --requirements PATH, one role per line, blank lines ignored. Roles from both sources are combined, duplicates removed, and the report header lists them in the order they were given, flag values first, then file order.
- NO COVERAGE: the day has zero shifts. Zero coverage days are also counted as under minimum (when the minimum is above 0), are flagged on their per-day line, and are listed again by date in their own No coverage days section.

A shift whose end is at or before its start crosses midnight and ends the next day. A shift is counted on its start date.

## CSV format

Schedule CSV, header row:

    person,date,start,end,role

- person: the crew member's name.
- date: YYYY-MM-DD, the shift start date.
- start, end: HH:MM in 24h form.
- role: optional. The column may be absent, or the value may be empty. A day whose shifts all have empty roles prints its roles as "(no role)".

## Usage

    python3 shift_gap.py SCHEDULE.csv [--min N] [--require ROLE ...] [--requirements PATH] [--output FILE]

The report goes to stdout unless --output names a file.

Exit codes: 0 on success, even when days are flagged, and 2 for a missing or unreadable schedule or requirements file, a negative --min, or an argument error. Errors print one clean "error: ..." line to stderr, with no traceback.

## Real example

Actual demo command, run from this folder:

    python3 shift_gap.py sample-schedule.csv --require "crew lead" --output sample-report.txt

The demo is a two-week landscaping schedule, Monday 2027-03-01 to Saturday 2027-03-13, with 6 people, 3 roles (crew lead, operator, laborer), and 55 shifts. It plants three cases: a zero coverage day, a one-person day, and a day missing the required crew lead role. Verified headline numbers from that run, also stored in sample-report.txt, byte-identical to a fresh run of the command above:

- Range: 2027-03-01 to 2027-03-13 (13 days)
- Valid shifts: 55
- Malformed rows: 0
- Total hours across the range: 462
- Thinnest day: 2027-03-07 (headcount 0), a Sunday with no shifts at all
- No coverage days: 1 (2027-03-07)
- Days under minimum: 2 (2027-03-07 and 2027-03-13, the one-person Saturday with Dale Mercer alone for 8 hours)
- Days missing a required role: 2 (2027-03-06, where Rosa Lima and Jay Ortiz worked with no crew lead, and 2027-03-07)
- Busiest days: 2027-03-01, 2027-03-04, 2027-03-08, and 2027-03-10, each headcount 6 and 51 hours, none flagged

## Smoke test

    python3 smoke_test.py

The test uses two hand-computed fixtures in a temp dir. Fixture A plants a thin day (2027-04-08, headcount 1, 4 hours), an uncovered day inside the range (2027-04-07), a day missing the required role (2027-04-09), a day that meets the minimum and the roles and must not be flagged, and one malformed row. Fixture B plants a thinnest-day tie and checks the earliest date wins. The test also AST-checks parse_date, parse_time, fmt_hours, and load_schedule against ShiftSwap's shift_swap.py (they are copied verbatim), checks the --min and requirements file behavior, checks the clean error paths, and checks a header-only schedule. It prints a pass count and exits nonzero on failure.

## Limits

- Headcount is distinct people per calendar day by shift start date. A shift crossing midnight still counts only on its start date, and its full hours count toward that day.
- The tool checks the days present in the schedule's own range only. It knows nothing about days before the first shift or after the last one, holidays, or days the business is meant to be closed: a closed Sunday inside the range shows up as a no coverage day, and it is on you to know that was intended.
- Required roles are matched exactly, character for character, against the role values in the CSV. Different spelling or capitalization is a different role.
- The tool reports coverage against the minimum and roles you state. It does not judge whether that minimum is the right one, and it does not check skills, certifications, or whether the people scheduled can actually work together.

Single file Python 3, standard library only. No install step.
