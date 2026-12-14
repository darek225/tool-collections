# WhoHasIt

WhoHasIt reads an equipment checkout log CSV and prints a report: who
has what now, what is overdue, and each item's lending history. It
reads the log only. It does not track anything live, and the report
header says so.

Single file, Python 3, standard library only.

## Input format

A CSV file with a header row. The header must be exactly these columns,
in this order in the sample and expected by name:

```
item,holder,date_out,date_due,date_back
```

- `item`: the equipment name.
- `holder`: who took it out.
- `date_out`: the day it went out, `YYYY-MM-DD`.
- `date_due`: the day it is due back, `YYYY-MM-DD`. May be empty.
- `date_back`: the day it came back, `YYYY-MM-DD`. Empty while the item
  is still out.

## Rules

- A row with an empty `date_back` is an open loan, and its holder is
  the current holder.
- Overdue means an open loan whose `date_due` is before today.
- An open loan with no `date_due` is out but never overdue. It is
  listed as no due date.
- Days overdue is today minus `date_due`.
- Malformed rows (bad dates, `date_back` before `date_out`, missing
  item or holder) are counted and listed by line number at the end of
  the report, and excluded from every section. They never crash the
  tool.
- A missing file or a header missing required columns prints a
  one-line error to stderr and exits nonzero, with no traceback.

## How to run

```
python3 who_has_it.py sample-checkouts.csv
python3 who_has_it.py sample-checkouts.csv --today 2026-12-12
```

`--today YYYY-MM-DD` overrides the date used for overdue math. The
default is the real today. The date used prints in the report header.

Report sections:

- OVERDUE: open loans past due, most overdue first. Each line shows
  item, holder, date out, date due, and days overdue.
- OUT NOW: the other open loans, by date out, with holder and due date
  or "no due date".
- HISTORY: per item, times lent total, times currently out, and the
  last returned date where any. Sorted by times lent descending.
- A totals line: loans recorded, items tracked, currently out, and
  overdue count.

## Sample output

`sample-checkouts.csv` is a sample Andola-style equipment log: a mower,
trimmer, aerator, trailer, and blower across a small crew, 14 rows
including returns and one overdue loan. `sample-report.txt` is the
output of running the tool on it with `--today 2026-12-12`:

```
WhoHasIt report
Source file: sample-checkouts.csv
Date used: 2026-12-12
This report reads the checkout log only. It does not track anything live.
Rules: a row with an empty date_back is an open loan and its holder is the current holder.
Overdue means an open loan whose date_due is before the date used above.
An open loan with no date_due is out but never overdue. Days overdue is today minus date_due.

OVERDUE
- aerator | holder: Josh | out: 2026-12-01 | due: 2026-12-05 | days overdue: 7

OUT NOW
- mower | holder: Josh | out: 2026-12-07 | due: 2026-12-14
- trimmer | holder: Darek | out: 2026-12-08 | due: 2026-12-15
- blower | holder: Josh | out: 2026-12-09 | due: no due date
- trailer | holder: Keegan | out: 2026-12-10 | due: 2026-12-18

HISTORY
- mower | times lent: 4 | currently out: 1 | last returned: 2026-11-10
- aerator | times lent: 3 | currently out: 1 | last returned: 2026-11-17
- blower | times lent: 3 | currently out: 1 | last returned: 2026-11-06
- trailer | times lent: 2 | currently out: 1 | last returned: 2026-11-22
- trimmer | times lent: 2 | currently out: 1 | last returned: 2026-11-05

Totals: loans recorded: 14 | items tracked: 5 | currently out: 5 | overdue: 1
```

## Honest note

The report is only as current as the log. If someone returns an item
and nobody logs the return, the report reads that item as still out,
and it can go overdue on paper. Log the return and the next report is
correct.

## Smoke test

```
python3 smoke_test.py
```

It builds a fixture log with an open loan, an overdue loan (exact days
overdue checked against a fixed `--today`), a returned loan, an item
lent 3 times, and an open loan with no due date, plus malformed-row and
error-path checks. It prints PASS with the assertion count.
