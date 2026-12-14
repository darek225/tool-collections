# GigLedger

Total money in by gig source, net of platform fees. GigLedger reads a CSV of gig payments, one row per payment, and totals gross, fees and net (gross minus fee) for each source. Sources are ranked by net, so the source that books the most gross is not automatically the one that pays you the most: a high fee percent can drop a big-gross source down the table. The report also gives grand totals, an overall fee percent, a by-month table, and the best net month.

All money math is Decimal.

## Requirements

- Python 3, standard library only.

## Usage

```
python3 gig_ledger.py GIGS.csv [--out PATH]
python3 gig_ledger.py --template PLATFORM [--out PATH]
```

- `GIGS.csv`: header `date,source,gross,fee`. Date is YYYY-MM-DD or YYYY-MM. Gross and fee are plain decimals, e.g. `1200.00` and `240.00`.
- `--out`: write the report to this file instead of stdout.
- `--template PLATFORM`: skip the report and write a ready-to-fill CSV template for a gig platform instead (see Templates below). `--template list` prints the platform keys.

Exit codes: 0 clean, 1 when findings exist (malformed rows, listed in the report by line number), 2 on usage or IO errors (missing file, unreadable file, bad header, zero valid rows, unknown template). Errors are one line on stderr, with no traceback.

## Templates

Formatting a CSV from scratch is the main hurdle for a new user, so GigLedger writes a starting file for common gig platforms:

```
python3 gig_ledger.py --template doordash --out doordash-gigs.csv
```

writes:

```
date,source,gross,fee
2026-01-05,DoorDash,512.75,0.00
2026-01-12,DoorDash,467.20,0.00
```

The template is the canonical header plus two example rows with the source already filled in. The amounts are made-up examples: replace them with your real payouts, one row per payment, keeping the header exactly as written, and the file runs through GigLedger as-is. Platform keys: `uber`, `lyft`, `doordash`, `instacart`, `ubereats`, `grubhub`, `amazon-flex`, `fiverr`, `upwork` (`--template list` prints them with their display names).

Each template also prints a short note to stderr saying where that platform shows the numbers and what belongs in gross and fee there: for rideshare and freelance platforms, the earnings statement's before-fee total and the service fee it shows; for per-delivery and per-block platforms (DoorDash, Instacart, Grubhub, Amazon Flex), there is normally no platform fee, so the examples carry fee 0.00 and the note says to use the fee column only for amounts actually deducted. The note goes to stderr so a template written to stdout stays a clean CSV. An unknown platform key is an error (exit 2) that lists the valid keys, and `--template` combined with an input file is an error too.

## Input format

One row per gig payment:

```
date,source,gross,fee
2026-01-05,TalentMarket,1200.00,240.00
```

- Negative gross or fee values are accepted. Chargebacks and refunds exist: a negative gross lowers that source's gross, and a negative fee (a fee refund) raises the net, because net is gross minus fee.
- Amounts are quantized to cents with ROUND_HALF_UP on load.

## How it works

- Per source: gross total, fee total, net total (gross minus fee), and fee percent = fee / gross * 100, as a Decimal percent with 1 decimal place, ROUND_HALF_UP. If a source's gross total is 0, its fee percent is printed as n/a.
- Sources are ranked by net descending. Ties are broken by source name ascending.
- Grand totals: total gross, total fees, total net, and the overall fee percent (total fees / total gross * 100, 1 decimal place; n/a if total gross is 0).
- The header names the source with the highest fee percent among sources with a computable percent. On a tie, the source that appears first in the ranked table wins.
- By month: for each (year, month) present in the valid rows, sorted chronologically, gross, fees and net. The best net month is the month with the highest net; ties go to the earliest month.
- The date range in the header is the earliest and latest month actually covered by the valid rows, formatted YYYY-MM.

## Findings

Malformed rows (bad date, empty source, bad or non-finite gross or fee, missing fields, empty rows) are excluded and listed in the report by line number and reason. They are never silently dropped. If exclusions leave zero valid rows, the tool errors with exit 2.

## Report contents

- Header: the gigs file name, the date range the valid rows cover, the valid row count, and the highest fee percent source.
- Grand totals: total gross, total fees, total net, overall fee percent.
- Sources ranked by net, with gross, fees, net and fee percent per source.
- By-month table: gross, fees and net per month, plus the best net month line.
- Findings, when any malformed rows were excluded.

## Example

Demo file: `sample-gigs.csv`, 18 gig payments from 4 sources (TalentMarket, Direct Clients, QuickDeliver and TutorPro) across January to April 2026.

```
$ python3 gig_ledger.py sample-gigs.csv
```

Output (also saved as `sample-report.txt`):

```
GigLedger Report
================
Gigs file: sample-gigs.csv
Date range: 2026-01 to 2026-04
Valid rows: 18
Highest fee percent: QuickDeliver at 25.0%

Total gross: $15,900.00
Total fees: $2,026.50
Total net: $13,873.50
Overall fee percent: 12.7%

Sources ranked by net (ties: source name ascending):
Source                      Gross         Fees          Net      Fee %
Direct Clients          $5,800.00      $174.00    $5,626.00       3.0%
TalentMarket            $5,950.00    $1,190.00    $4,760.00      20.0%
TutorPro                $2,500.00      $250.00    $2,250.00      10.0%
QuickDeliver            $1,650.00      $412.50    $1,237.50      25.0%

By month:
Month           Gross         Fees          Net
2026-01     $4,620.00      $630.00    $3,990.00
2026-02     $4,230.00      $572.00    $3,658.00
2026-03     $3,760.00      $433.00    $3,327.00
2026-04     $3,290.00      $391.50    $2,898.50

Best net month: 2026-01 at $3,990.00
```

TalentMarket books the biggest gross at $5,950.00, but its 20.0% fee drops it to second place on net. Direct Clients gross slightly less at $5,800.00 and keep $5,626.00 of it, because their fee is only 3.0%. QuickDeliver takes the highest fee percent at 25.0%.

## Limits

- The ledger is only as complete as the rows given. A payment left out of the CSV is left out of every total, and the tool cannot know it is missing.
- One payment per row, as recorded. The tool does not fetch payouts, reconcile against bank deposits, or check that a fee matches a platform's published rate.
- Fee percent is a ratio of the totals given, not a per-payment check. One row with an unusual fee moves the source average without being flagged.
- Months are calendar months. A YYYY-MM-DD date counts toward its calendar month.
- Taxes, expenses other than the fee column, and multi-currency conversion are out of scope. All rows are treated as one currency.

## Files

- `gig_ledger.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite with hand-computed fixtures (per-source totals, fee percents, ranked order, grand totals, by-month totals, malformed findings with line numbers, a negative fee refund row, the missing file exit 2 error, and the template mode: the platform list, every platform template loading back with no findings, stdout staying a clean CSV, and the unknown-template and template-plus-input errors).
- `sample-gigs.csv`, `sample-report.txt`: the demo above.

## Smoke test

Run the tests with `python3 smoke_test.py`. It prints PASS or FAIL per assertion plus a final count, and exits nonzero on any failure.
