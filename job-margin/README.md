# JobMargin

JobMargin reads a jobs CSV and prints a margin report for a small contractor: every paid job ranked worst margin first, the unpaid jobs listed separately, any broken rows listed by line number, and a totals row across the paid jobs.

## What it does

- The header names the worst margin paid job by margin percent.
- Each paid job shows revenue (the paid amount), cost, margin dollars, and margin percent to 1 decimal place. Money is shown to the cent.
- Paid jobs are sorted worst margin first (margin percent ascending).
- Unpaid jobs appear only in the UNPAID section and are excluded from margin math and totals.
- Rows that fail to parse are counted and listed by line number in the SKIPPED section. They are never silently dropped.

## Margin basis and exclusions

Margin percent is margin dollars divided by paid revenue. Margin dollars is paid revenue minus cost. Overhead and drive time are excluded unless included in the cost figures. All money math uses Decimal.

## CSV format

The file needs a header row exactly like this:

    job,quoted,cost,paid

- job: the job name. A row with no job name is skipped.
- quoted: the quoted price. It must be a valid non-negative number.
- cost: the total actual cost of the job.
- paid: the amount actually paid.

Rules:

- A row with quoted present but paid empty or 0 is UNPAID. It goes in the UNPAID section with its quoted amount and is excluded from margin math and totals.
- A paid job (paid above 0) with cost missing or empty is a parse failure and lands in SKIPPED. Cost is treated as 0 only if the cost cell is present and is 0.
- Bad numbers, a missing job name, a missing quoted value, a negative amount, or the wrong number of columns also land the row in SKIPPED, listed by line number. The header is line 1, so the first data row is line 2.
- Blank lines are ignored.

## Usage

    python3 job_margin.py sample-jobs.csv

The report goes to stdout, so redirect it to save a copy:

    python3 job_margin.py sample-jobs.csv > my-report.txt

Exit codes: 0 on success, 1 for a missing or unreadable file or a missing or bad header (one clean error line to stderr, no traceback), 2 for argument errors.

## Single-job mode

For one job without building a CSV, pass the figures as flags:

    python3 job_margin.py --job "Garcia driveway patch" --quoted 950 --cost 700 --paid 950

Output:

    JobMargin Single-Job Report
    Basis: Margin percent is margin dollars divided by paid revenue. Overhead and drive time are excluded unless included in the cost figures.

    Job: Garcia driveway patch
    Quoted: $950.00
    Revenue (paid): $950.00
    Cost: $700.00
    Margin: $250.00
    Margin percent: 26.3%
    Paid vs quoted: paid in full, exactly the quoted amount.

That is the same job and the same 26.3% it gets in the batch report
above: single-job mode uses the identical margin basis and Decimal
math. The flags follow the same rules as a CSV row:

- `--job` and `--quoted` are required. `--paid` defaults to empty,
  which means 0.
- Paid 0 (or no `--paid`) means unpaid: the report says so and
  computes no margin, exactly as the batch UNPAID section treats it.
- A paid job (paid above 0) needs `--cost`; cost is 0 only when
  given as `--cost 0`. A paid job with no cost is an error, the same
  rule that sends a paid CSV row with an empty cost cell to SKIPPED.
- The paid vs quoted line reports paid in full, or how much more or
  less than quoted was actually paid.
- Bad flag shapes (unknown flag, missing value, missing `--job` or
  `--quoted`) exit 2 with the usage text; bad values (non-numeric or
  negative amounts, a paid job with no cost) exit 1 with one clean
  `Error:` line.

## Real example

Actual demo command, run from this folder:

    python3 job_margin.py sample-jobs.csv

Actual output (also stored in sample-report.txt, byte-identical to a fresh run):

    JobMargin Report
    Worst margin paid job: Lee deck repair (-16.7% margin)
    Basis: Margin percent is margin dollars divided by paid revenue. Overhead and drive time are excluded unless included in the cost figures.
    Sort: Paid jobs are sorted worst margin first (margin percent ascending).

    PAID JOBS
    Lee deck repair: revenue $1,800.00, cost $2,100.00, margin $-300.00, margin percent -16.7%
    Johnson bathroom tile: revenue $3,200.00, cost $2,900.00, margin $300.00, margin percent 9.4%
    Davis shed pad: revenue $2,000.00, cost $1,750.00, margin $250.00, margin percent 12.5%
    Brown basement cleanup: revenue $600.00, cost $480.00, margin $120.00, margin percent 20.0%
    Wilson porch steps: revenue $1,100.00, cost $880.00, margin $220.00, margin percent 20.0%
    Nguyen roof leak repair: revenue $1,400.00, cost $1,050.00, margin $350.00, margin percent 25.0%
    Garcia driveway patch: revenue $950.00, cost $700.00, margin $250.00, margin percent 26.3%
    Smith kitchen remodel: revenue $8,500.00, cost $6,200.00, margin $2,300.00, margin percent 27.1%
    Patel fence install: revenue $2,400.00, cost $1,500.00, margin $900.00, margin percent 37.5%

    TOTALS
    Totals: revenue $21,950.00, cost $17,560.00, margin $4,390.00, overall margin percent 20.0%

    UNPAID
    Miller gutter replacement: quoted $780.00

    SKIPPED
    Skipped rows: 0

## Smoke test

    python3 smoke_test.py

The test uses a fixture with hand computed margins: a healthy job at 40.0%, a negative margin job at -20.0% that must be named worst and sort first, a medium job, a zero cost job, an unpaid job that appears only in UNPAID, a bad numbers row and an empty cost paid row that land in SKIPPED by line number, and totals asserted exactly. It also checks the clean error paths for a missing file, a bad header, and an empty file, and the single-job mode: a paid job whose margin percent matches the batch math, an underpaid job's shortfall line, an unpaid job with no margin computed, and the exit 1 / exit 2 error discipline for bad values and bad flag shapes. It prints a pass count and exits nonzero on failure.

Single file Python 3, standard library only.
