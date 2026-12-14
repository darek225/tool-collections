# DuesList

List every charge landing in the next 30 days, in date order, with a
running total. Single-file Python 3, standard library only. All money
is Decimal and printed to the cent.

## Input

A CSV in SubCancel's format with these columns:

    name,amount,cycle,last_charged

- `cycle` is one of `weekly`, `monthly`, `yearly` (the set SubCancel supports).
- `last_charged` is the date of the last charge, `YYYY-MM-DD`.
- Malformed rows are reported by line number on stderr and skipped.
- A missing file or a bad header is a hard error: exit 2 with one
  `error:` line and no traceback.

## Window rule

Given `--today YYYY-MM-DD` (default: today's date), the window is
`(today, today+30 days]`: it starts tomorrow (today plus 1 day) and
runs through day 30 inclusive. A charge landing exactly on day 30 is
included; a charge landing on day 31 is not. The report header states
the window bounds exactly in that form.

Each charge's landings are computed strictly after its last charged
date, advancing by its cycle. A charge that lands more than once in
the window (for example a weekly charge) is listed once per landing.

## Clamp rule

Monthly and yearly arithmetic is copied verbatim from SubCancel
(`sub_cancel.py` in batch33/sub-cancel). Adding months clamps the day
to the end of the target month while keeping the anchor day: a monthly
charge last charged Jan 31 lands Feb 28 in a non-leap year, then
Mar 31 (not Mar 28). Adding years clamps Feb 29 to Feb 28 in a
non-leap target year.

## Usage

    python3 dues_list.py sample-charges.csv --today 2026-02-10

## Real example

Running the command above on the bundled `sample-charges.csv`
produces `sample-report.txt`. The window is (2026-02-10, 2026-03-12],
16 charges land in the window, the 30-day total is $173.91, and the
largest single charge is GymFit ($45.00 on 2026-02-28). One charge
(VPN Shield, yearly, next landing 2026-03-15) lands outside the
window and is counted in the summary line, not listed.

The kept `sample-report.txt` is byte-identical to a fresh run:

    python3 dues_list.py sample-charges.csv --today 2026-02-10 > sample-report.txt

## Tests

    python3 smoke_test.py

The smoke test asserts hand-computed landings exactly, including the
Jan 31 to Feb 28 clamp, a weekly charge landing multiple times, a
charge on day 30 (included) and day 31 (excluded), running totals to
the cent, malformed-row and hard-error handling, and an AST parity
check of the copied month arithmetic against `sub_cancel.py`.
