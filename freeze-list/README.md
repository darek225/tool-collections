# FreezeList

FreezeList reads a freezer and fridge inventory CSV and prints a use-first
list: what is past due, what is due soon, what is fine, and what has no
usable date. Single Python file, standard library only.

## Input format

CSV with a header row. Required columns:

```
item,quantity,date_in,use_by_months
```

- `item`: name of the item. Required on every row.
- `quantity`: amount on hand, printed as written (for example `4 packs`).
- `date_in`: date the item went in, format `YYYY-MM-DD`. May be empty.
- `use_by_months`: shelf life in whole months from `date_in`. May be empty.
- `location`: optional column (`freezer` or `fridge`). When the column is
  present, it is shown on each line.

Column order does not matter; the header names do.

Use-by date is computed as `date_in` plus `use_by_months` months.

Month-clamp rule: when the day does not exist in the target month, the
use-by date is clamped to the end of that month. Example: Jan 31 plus
1 month gives Feb 28, or Feb 29 in a leap year.

## Output

Sections print in this order:

1. `PAST DUE`: use-by date before today.
2. `DUE SOON`: use-by date within 30 days from today, inclusive of today.
3. `OK`: everything else with a computable use-by date.
4. `NO DATE`: items missing `date_in` or `use_by_months`. No date is ever
   guessed for these; the line shows which fields are missing.

Within each dated section, items sort by use-by date ascending, soonest
first. Each dated line shows the item, quantity, location (if the column
is present), date in, use-by date, and days remaining. Past-due lines show
negative days remaining, phrased as days overdue.

Malformed rows (bad date, non-integer months, missing item) never crash
the run. They are counted and listed by line number at the end of the
report and excluded from the sections. A missing file or a missing
required header column prints a one-line error to stderr and exits
nonzero, with no traceback.

## How to run

```
python3 freeze_list.py sample-freezer.csv
python3 freeze_list.py sample-freezer.csv --today 2026-12-15
```

`--today YYYY-MM-DD` overrides today's date, which makes reports
reproducible and testable. Without it, the real today is used. The report
header prints the date used, the 30-day window, and the month-clamp rule.

## Sample output

`sample-report.txt` is the real output of this run:

```
python3 freeze_list.py sample-freezer.csv --today 2026-12-15
```

```
FreezeList report
Today: 2026-12-15
Due soon window: 30 days from today (2026-12-15 through 2027-01-14, inclusive)
Month-clamp rule: use-by date = date_in + use_by_months months, clamped to the end of the target month when the day does not exist there (e.g. Jan 31 + 1 month = Feb 28/29).

PAST DUE (1)
- Ground beef | qty: 4 packs | location: freezer | date in: 2026-09-10 | use by: 2026-12-10 | days remaining: -5 (5 days overdue)

DUE SOON (3)
- Homemade jam | qty: 2 jars | location: fridge | date in: 2026-10-20 | use by: 2026-12-20 | days remaining: 5
- Pork chops | qty: 4 packs | location: freezer | date in: 2026-11-20 | use by: 2026-12-20 | days remaining: 5
- Beef chili (prep meal) | qty: 3 containers | location: freezer | date in: 2026-11-01 | use by: 2027-01-01 | days remaining: 17

OK (7)
- Vanilla ice cream | qty: 1 tub | location: freezer | date in: 2026-11-25 | use by: 2027-01-25 | days remaining: 41
- Pickles | qty: 1 jar | location: fridge | date in: 2026-08-01 | use by: 2027-02-01 | days remaining: 48
- Lasagna (prep meal) | qty: 1 tray | location: freezer | date in: 2026-08-15 | use by: 2027-02-15 | days remaining: 62
- Chicken breasts | qty: 6 packs | location: freezer | date in: 2026-10-01 | use by: 2027-04-01 | days remaining: 107
- Mixed vegetables | qty: 2 bags | location: freezer | date in: 2026-06-01 | use by: 2027-06-01 | days remaining: 168
- Green beans | qty: 2 bags | location: freezer | date in: 2026-07-01 | use by: 2027-07-01 | days remaining: 198
- Frozen berries | qty: 2 bags | location: freezer | date in: 2026-12-01 | use by: 2027-08-01 | days remaining: 229

NO DATE (1)
- Mystery casserole | qty: 1 container | location: freezer | date in: (missing) | use by: unknown | missing: date_in, use_by_months

Malformed rows: 0 (excluded from the sections above)
```

## Files

- `freeze_list.py`: the tool.
- `smoke_test.py`: builds a fixture CSV and checks section order, exact
  day counts, the month-clamp case, and malformed-row handling. Run it
  with `python3 smoke_test.py`.
- `sample-freezer.csv`: sample inventory, 12 items.
- `sample-report.txt`: the output of running the tool on the sample.

## Requirements

Python 3. Standard library only. No dependencies to install.
