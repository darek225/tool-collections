# BillMatch

Lay a statement over a plan. Compare expected charges against actual
charges and report what matched, what drifted in amount, what is
missing, and what was never expected. Single-file Python 3, standard
library only. All money is Decimal and printed to the cent. Dates are
YYYY-MM-DD.

## Inputs

An expected CSV in DuesList style:

    name,amount,expected_date,cycle,last_charged

Each row carries a `name`, an `amount`, and exactly one of two shapes:

- a fixed `expected_date`, or
- a `cycle` (`weekly`, `monthly`, or `yearly`) plus `last_charged`.

A row with both shapes or neither is malformed: it is reported by line
number on stderr and skipped. Expected occurrences inside the period:
for `expected_date` rows, that date if it falls inside the period; for
cycle rows, the `last_charged` anchor date itself when it falls inside
the period, plus every later landing inside the period. Cycle landings
use the month and year arithmetic copied verbatim from DuesList
(`dues_list.py` in batch39/dues-list), including the clamp that keeps
the anchor day: a monthly charge anchored Jan 31 lands Feb 28 in a
non-leap year, then Mar 31.

An actuals CSV:

    date,description,amount

Malformed rows in either CSV are reported by line number on stderr and
skipped. A missing file or a bad header in either CSV is a hard error:
exit 2 with one `error:` line and no traceback.

## Column mapping: reading CSVs with your own headers

Your bank or billing export does not need BillMatch's exact headers.
Pass `--map FILE` with a mapping CSV that has the columns
`file,field,column`:

    file,field,column
    expected,name,Vendor
    expected,amount,Charge
    expected,expected_date,Due Date
    expected,cycle,Frequency
    expected,last_charged,Last Paid
    actuals,date,Posted
    actuals,description,Merchant
    actuals,amount,Total

Each row says: in the `expected` or `actuals` CSV, the canonical
`field` is the column headed `column` in your file. The canonical
fields are `name`, `amount`, `expected_date`, `cycle`, and
`last_charged` for the expected CSV, and `date`, `description`, and
`amount` for the actuals CSV. Fields with no row keep their canonical
header names, so a map only needs the rows that differ. Header
matching is case-insensitive and trims whitespace, the same
normalization the canonical names already get. When a map is used,
the report header gains a `Column map file:` line naming it; without
`--map` the report is exactly as before.

Mapping mistakes are loud, never silent: an unknown `file` or `field`
value in the map is a hard error (exit 2), a mapped column that is
absent from its CSV is the usual bad-header hard error naming that
column, and a row missing a value or mapping the same field twice is
warned about by line number on stderr (the later row wins).

Example: the bundled samples with renamed headers (expected:
`Vendor,Charge,Due Date,Frequency,Last Paid`; actuals:
`Posted,Merchant,Total`) and the map above produce the identical
report body as the canonical-header run: the same 11 matched, 1
drift, 1 missing, and 1 unexpected, with the same totals.

## Period, window, tolerance

- `--start` and `--end` set the period. If omitted, the period
  defaults to the earliest and latest actual charge dates, and the
  report header prints the period actually used.
- `--window N` (default 4): an actual matches an expected occurrence
  only if the actual date is within N days of the expected date.
- `--tolerance AMOUNT` (default 0.00): an amount difference at or
  under the tolerance counts as MATCHED; above it is AMOUNT DRIFT.
- `--aliases FILE` (optional): a CSV with columns `actual,expected`
  that maps an actual description to an expected name.

## Name rule

Names match when their normalized forms are equal, where normalization is: strip surrounding whitespace, lowercase, and collapse every run of internal whitespace to a single space. No substring or fuzzy matching. The aliases file is the only other route: an actual whose normalized description appears in the aliases file is treated as the expected name it maps to (both sides normalized the same way).

## Matching algorithm

Matching is deterministic. Expected occurrences are processed in date
order, ties broken by name. For each occurrence, the tool considers
unmatched actuals with a matching name inside the window. Exact-amount
candidates (difference 0) are preferred; among the preferred set it
picks the nearest date, then the earliest actual in file order. If no
exact-amount candidate exists but a name and window candidate does, it
pairs with the nearest such actual (same tie-breaks) and classifies
the pair by tolerance: within tolerance is MATCHED, beyond it is
AMOUNT DRIFT. Each actual is used at most once. Leftover expected
occurrences are MISSING; leftover actuals are UNEXPECTED.

## Report

Sections in order: a header (both input file names, the period, the
window, the tolerance, and the name rule), MATCHED, AMOUNT DRIFT,
MISSING, UNEXPECTED, then a summary with the count per section, the
matched total (the sum of the actual amounts of matched pairs), the
drift total delta (signed), the missing total, and the unexpected
total. A matched pair with a nonzero difference within tolerance shows
both amounts. A drift line shows the expected amount, the actual
amount, and the signed delta.

## Usage

    python3 bill_match.py expected.csv actuals.csv --start 2026-02-01 --end 2026-02-28
    python3 bill_match.py expected.csv actuals.csv --window 3 --tolerance 0.50 --aliases aliases.csv
    python3 bill_match.py my-plan.csv bank-export.csv --map my-map.csv

## Real example

Running the command below on the bundled sample files produces
`sample-report.txt`. Of the 13 expected occurrences in February 2026,
11 matched ($347.96 matched total), 1 drifted (GamePass Plus, expected
$17.99, charged $19.99, drift total delta +$2.00), 1 is missing
(PhotoVault, $4.99 missing total), and 1 actual was unexpected (Random
App Store, $3.99 unexpected total). MealKit is a weekly charge and
matches on all four of its landings.

The kept `sample-report.txt` is byte-identical to a fresh run:

    python3 bill_match.py sample-expected.csv sample-actuals.csv --start 2026-02-01 --end 2026-02-28 > sample-report.txt

## Tests

    python3 smoke_test.py

The smoke test asserts hand-computed outcomes exactly: an exact match,
a match at the window edge (4 days), a pair 5 days apart that comes
out missing plus unexpected, a missing charge, an unexpected charge, a
$2.00 drift, a monthly Jan 31 anchor landing Feb 28, an alias match, a
within-tolerance match, summary totals to the cent, malformed-row and
hard-error handling, a column-mapping run over renamed headers whose
report body is identical to the canonical-header run (plus hard
errors for an unknown map field and a mapped-but-absent header), and
an AST parity check of the copied cycle arithmetic against
`dues_list.py`.
