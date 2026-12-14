# WeekLoad

WeekLoad reads an .ics calendar export and a date range, and totals
meeting hours per person per ISO week. Each person-week shows the
total meeting hours, the meeting count, the busiest day of that week,
and an OVERLOAD flag when the hours are strictly over a stated
threshold. It is a single Python 3 file, uses only the standard
library, and does all hour math with Decimal from exact occurrence
seconds. It is pure local: no network access, and the input file is
never modified.

WeekLoad is MeetCost's load counterpart (batch32/meet-cost): same
calendar, hours instead of money. The .ics parsing and RRULE
expansion code is copied verbatim from gap_finder.py
(batch29/gap-finder): line unfolding, property parsing, the Event
class, the date and date-time value parsers, parse_rrule,
parse_until, expand_timed, expand_allday, and the timezone handling,
so WeekLoad expands exactly what GapFinder and MeetCost expand. The
smoke test asserts the copied functions' ASTs are identical to
GapFinder's.

## Usage

    python3 week_load.py <calendar.ics> --from YYYY-MM-DD --to YYYY-MM-DD [--tz ZONE] [--max-hours HOURS] [--out PATH]

- `--from <date>`: first date of the range, YYYY-MM-DD. Required.
- `--to <date>`: last date of the range, YYYY-MM-DD. The range is
  inclusive of both dates. Required.
- `--tz <zone>`: the zone all times are displayed and compared in,
  an IANA name such as America/New_York. Default: UTC, the same
  default GapFinder and MeetCost use.
- `--max-hours <hours>`: weekly overload threshold. A person-week
  whose hours are strictly over this is flagged OVERLOAD.
  Default: 20.
- `--out <path>`: also write the report to this path. The report
  always prints to stdout.

Bad input (missing file, empty file, no VCALENDAR, malformed or
reversed dates, unknown timezone, malformed --max-hours) produces
one clean `error:` line and exit 1, with no traceback.

## Who counts

An event's people are its ATTENDEE properties plus its ORGANIZER if
present and not already listed as an attendee, deduped by email,
case-insensitive. A person's display name is the CN parameter when
present, else the local part of the email address (the text before
the @). An event with no attendees and no organizer counts for
nobody and is skipped silently.

The header states the limit plainly: load is the invite list in the
file, not who actually showed up.

## Load math

Each expanded occurrence adds its full duration to every person on
the event. Duration is DTEND minus DTSTART, or the DURATION property
when there is no DTEND. A timed event with neither has zero duration
(it still counts as a meeting, at 0 hours); a negative duration is
clamped to zero. Hours are exact: occurrence seconds / 3600 as
Decimal, printed to 2 decimals.

An occurrence belongs to the ISO week of its local date in the
--tz zone. Each week section is labeled with its ISO year-week and
its Monday to Sunday dates. People inside a week are sorted by
hours descending, then name. The busiest day is the date with the
most meeting hours that week; ties go to the earliest date. A
person who appears in several weeks appears in each.

## Time handling and the RRULE rule

Line unfolding follows RFC 5545: a line starting with a space or tab
continues the previous line. This is the same rule ICSMend uses.

DTSTART and DTEND forms:

- Floating (no Z suffix, no TZID parameter): wall-clock local time,
  taken as written in the --tz zone.
- Z-suffixed: UTC, converted into the --tz zone (using the standard
  library zoneinfo) for display and comparison.
- TZID parameter: the time is in that zone, converted into the --tz
  zone.
- All-day DATE values: block days, never hours (see below).

Recurring events keep the wall-clock time of their DTSTART in the
--tz zone across DST changes.

Expanded: FREQ=DAILY and FREQ=WEEKLY, with INTERVAL, COUNT, UNTIL,
and BYDAY (for WEEKLY). Anything else (FREQ=MONTHLY/YEARLY/HOURLY,
BYMONTHDAY, BYSETPOS, complex combinations, unparseable RRULE) is
NOT expanded: the event is listed in a NOT EXPANDED section with
its summary and its RRULE text, and contributes NO hours. A
recurring event is never counted as a single occurrence. An event
whose RRULE is supported but which also carries an RDATE or EXDATE
is still expanded the way GapFinder expands it: EXDATE date-times
that exactly match an occurrence remove it, and RDATE extra dates
are added as occurrences.

Boundary rule: occurrences are bounded exactly as GapFinder bounds
expansion. An occurrence counts when it overlaps the range window
from 00:00 on the --from date to 00:00 on the day after the --to
date in the --tz zone, so an occurrence starting inside the range
counts, and one starting before the range counts only when it ends
after the range starts.

All-day events are excluded from hours. An all-day event with an
occurrence in the range is listed in an ALL-DAY section as block
days (each occurrence date, with its span in days), with the
people on the event named. It adds 0 hours to everyone.

## Report

The report contains:

- Header `WeekLoad report`, the input path, the range, the
  timezone, the overload threshold, and the limit line: load is
  the invite list in the file, not who actually showed up.
- The timezone rule, the parsing rule, and the RRULE rule, stated
  in full.
- One section per ISO week with occurrences in the range, in
  chronological order: per person, total hours to 2 decimals,
  meeting count, busiest day with its hours, and OVERLOAD when the
  week is strictly over --max-hours.
- An ALL-DAY section (count, each all-day event in the range with
  its people and block days, no meeting hours).
- A NOT EXPANDED section (count, each event's summary and RRULE
  text, contributing no hours). The ALL-DAY and NOT EXPANDED
  sections are always printed, with their counts, even when empty.

## Exit codes

- 0: success.
- 1: a clean one-line error with no traceback: missing or empty
  input file, a file with no VCALENDAR, a malformed --from or
  --to date, --to before --from, an unknown --tz zone, or a
  malformed or negative --max-hours.

## Demo

`sample-calendar.ics` is a realistic two-week export, Monday
2026-01-05 to Sunday 2026-01-18, in UTC: a weekday standup
(RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;COUNT=10, 30 minutes,
4 people), a weekly 1-hour sync, a 2-hour design review, a vendor
call stored in UTC, five extra workshops in week 2 that push Carol
Chen past 20 hours, an all-day team offsite on Friday 2026-01-16,
and a monthly planning meeting (RRULE:FREQ=MONTHLY;COUNT=6) that
lands in NOT EXPANDED.

Command (run from this folder):

    python3 week_load.py sample-calendar.ics --from 2026-01-05 --to 2026-01-18 --out sample-report.txt

Actual output:

    WeekLoad report
    Input: sample-calendar.ics
    Range: 2026-01-05 to 2026-01-18 (inclusive)
    Timezone: UTC
    Overload threshold: over 20.00 hours in one week
    Load is the invite list in the file, not who actually showed up.
    Timezone rule: floating times (no Z suffix, no TZID parameter) are wall-clock local time, taken as written in the --tz zone. Z-suffixed times are UTC and are converted into the --tz zone for display and comparison. Times with a TZID parameter are in that zone and are converted into the --tz zone. All-day DATE values block the whole day or days they span, and the DTEND date is exclusive.
    Parsing: line unfolding follows RFC 5545 (a line starting with a space or tab continues the previous line), the same rule ICSMend uses.
    RRULE rule: expanded: FREQ=DAILY and FREQ=WEEKLY, with INTERVAL, COUNT, UNTIL, and BYDAY (for WEEKLY). Occurrences are generated only inside the asked range (plus enough margin to catch events that start before the range but overlap it). Anything else (FREQ=MONTHLY/YEARLY/HOURLY, BYMONTHDAY, BYSETPOS, complex combinations, unparseable RRULE) is NOT expanded: the event is listed in a NOT EXPANDED section with its summary and its RRULE text, and contributes NO hours. Never silently treat a recurring event as a single occurrence.

    Week 2026-W02 (2026-01-05 to 2026-01-11)
      - Alice Smith: 5.50 hours, 7 meetings, busiest day 2026-01-07 (2.50 hours)
      - Dave Ortiz: 5.50 hours, 7 meetings, busiest day 2026-01-07 (2.50 hours)
      - Bob Jones: 2.50 hours, 5 meetings, busiest day 2026-01-05 (0.50 hours)
      - Carol Chen: 2.50 hours, 5 meetings, busiest day 2026-01-05 (0.50 hours)
      - Eve Park: 2.00 hours, 1 meeting, busiest day 2026-01-07 (2.00 hours)

    Week 2026-W03 (2026-01-12 to 2026-01-18)
      - Carol Chen: 23.00 hours, 10 meetings, busiest day 2026-01-13 (5.50 hours) OVERLOAD
      - Eve Park: 9.00 hours, 2 meetings, busiest day 2026-01-13 (5.00 hours)
      - Alice Smith: 3.50 hours, 6 meetings, busiest day 2026-01-12 (1.50 hours)
      - Bob Jones: 3.50 hours, 6 meetings, busiest day 2026-01-15 (1.50 hours)
      - Dave Ortiz: 3.50 hours, 6 meetings, busiest day 2026-01-12 (1.50 hours)
      - Frank Reed: 1.00 hours, 1 meeting, busiest day 2026-01-15 (1.00 hours)

    ALL-DAY: 1 (block days, no meeting hours)
      - "Team Offsite" starting 20260116 (Alice Smith, Bob Jones, Carol Chen, Dave Ortiz): 2026-01-16 (1 block day)

    NOT EXPANDED: 1 (contributes no hours)
      - "Monthly Planning" starting 20260112T100000 RRULE:FREQ=MONTHLY;COUNT=6

Headline result: Carol Chen is the one overload, 23.00 hours
across 10 meetings in week 2026-W03 against the 20-hour default
threshold, busiest day Tuesday 2026-01-13 at 5.50 hours. Week
2026-W02 tops out at 5.50 hours (Alice Smith and Dave Ortiz). The
monthly planning meeting lands in NOT EXPANDED and adds nothing;
the all-day offsite lands in ALL-DAY as one block day and adds no
hours. `sample-report.txt` in this folder is the byte-exact output
of that exact command.

## Smoke test

    python3 smoke_test.py

49 assertions, all passing. The fixture is hand-computed: Alice
with a DAILY COUNT=5 standup of 30 minutes (2.50 hours) plus one
3-hour workshop totals 5.50 hours and 6 meetings in week 1, busiest
day the workshop day at 3.50 hours; Bob has two 1-hour meetings
for 2.00 hours; in week 2 Alice alone reaches 21.00 hours (a WEEKLY
planning meeting counted once for its one in-range occurrence,
three 6-hour sessions, one 1-hour wrap-up) and only her row
carries OVERLOAD; Bob's all-day event sits in ALL-DAY adding
0 hours; a MONTHLY event sits in NOT EXPANDED adding 0 hours. The
test also asserts AST parity for all 13 functions copied verbatim
from gap_finder.py, checks a lower --max-hours threshold, and
checks reversed-range and missing-file inputs as clean errors.

## Requirements

Python 3, standard library only. `zoneinfo` reads the system
timezone database; no network, no third-party packages.
