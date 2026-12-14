# GigPair

Compare gig income between two files, aligned by source. GigPair reads two gig income CSVs in GigLedger's format, one per period (for example one per year), and lines the sources up side by side: for each source present in both files it shows gross, fees and net for each period, the net change in dollars, and the net change percent. The header calls out the screenshot case directly: any source whose gross rose while its net fell, which is what a platform fee increase looks like from the worker's side.

All money and percent math is Decimal.

## Requirements

- Python 3, standard library only.

## Usage

```
python3 gig_pair.py FILE_A FILE_B --label-a LABEL_A --label-b LABEL_B [--small-base AMOUNT] [--out PATH]
```

- `FILE_A`, `FILE_B`: two gigs CSVs, each with header `date,source,gross,fee`. Date is YYYY-MM-DD or YYYY-MM. Gross and fee are plain decimals, e.g. `1200.00` and `240.00`.
- `--label-a`, `--label-b` (both required): names for the two periods, e.g. `--label-a 2025 --label-b 2026`. The labels appear in the report header, the table column headings, the ENTERED and EXITED section titles, and the findings lines.
- `--small-base`: flag a computed net change percent when the label A net is below this amount. Default `100.00`.
- `--out`: write the report to this file instead of stdout.

Exit codes: 0 clean, 1 when findings exist (malformed rows in either file, listed in the report by line number per file), 2 on usage or IO errors (missing file, unreadable file, bad header, zero valid rows in either file, bad `--small-base` value, missing required label). Errors are one line on stderr, with no traceback.

## Input format

One row per gig payment, the same format as GigLedger:

```
date,source,gross,fee
2025-01-12,TalentMarket,2000.00,300.00
```

- Negative gross or fee values are accepted. Chargebacks and refunds exist: a negative gross lowers that source's gross, and a negative fee (a fee refund) raises the net, because net is gross minus fee.
- Amounts are quantized to cents with ROUND_HALF_UP on load.
- The CSV parsing (`load_gigs` and its helpers `parse_amount`, `parse_month`, `month_label`, `money`, `percent_text`, `fee_percent`) is copied verbatim from GigLedger, and the smoke test asserts that with an AST comparison against `batch48/gig-ledger/gig_ledger.py`.

## How it works

- Per source present in both files: label A gross, fees and net; label B gross, fees and net; net change in dollars (B net minus A net, signed); and net change percent.
- Net change percent rule: percent = (B net - A net) / A net * 100, as a Decimal percent with 1 decimal place, ROUND_HALF_UP, computed only when the A net is positive. When the A net is zero or negative the percent prints `n/a` and the row is flagged `A net not positive, percent n/a`. A percent on a non-positive base is not meaningful, so it is never headlined.
- Small-base flag: when the percent is computed but the A net is below the small-base threshold (default $100.00, set with `--small-base`), the row is flagged `small base: A net below $100.00` (with the threshold actually used). A big percent on a tiny base overstates the move, so it is shown but flagged, following the money set's habit of flagging ratios built on small bases.
- Ranking: sources in both files are ranked by net change in dollars, descending. Ties are broken by source name ascending.
- Sources in only one file: an ENTERED section (only in file B) and an EXITED section (only in file A), each row showing that file's gross, fees and net. One-sided sources get no change figures and are never zero-filled.
- Header: names the source(s) whose gross rose while its net fell, in ranked order. If none, the header says so: `Gross rose but net fell: none`.
- Totals: a `TOTAL (both)` row over the both-files sources (A gross, fees, net; B gross, fees, net; net change), plus per-file grand totals over all sources in each file, including the one-sided ones.

## Findings

Malformed rows (bad date, empty source, bad or non-finite gross or fee, missing fields, empty rows) are excluded and listed in the report by line number, prefixed with the label of the file they came from. They are never silently dropped. If exclusions leave zero valid rows in either file, the tool errors with exit 2.

## Report contents

- Header: the input form, both file names with their labels, the valid row counts, the small-base threshold in effect, and the gross rose but net fell line.
- Comparison table: per source in both files, A gross, fees and net, B gross, fees and net, signed net change, signed net change percent (or `n/a`), and flags.
- ENTERED and EXITED sections for one-sided sources.
- Both-files totals row and per-file grand totals.
- Findings, when any malformed rows were excluded.

## Example

Demo files: `sample-gigs-a.csv` (2025) and `sample-gigs-b.csv` (2026), 9 payments each. Five sources appear across the two years: TalentMarket, Direct Clients and TutorPro in both, QuickDeliver only in 2025, and MealDash only in 2026.

```
$ python3 gig_pair.py sample-gigs-a.csv sample-gigs-b.csv --label-a 2025 --label-b 2026
```

Output (also saved as `sample-report.txt`):

```
GigPair Report
==============
Input form: python3 gig_pair.py FILE_A FILE_B --label-a LABEL_A --label-b LABEL_B
File A (2025): sample-gigs-a.csv
File B (2026): sample-gigs-b.csv
Valid rows: 9 in 2025, 9 in 2026
Small-base threshold: $100.00 (a computed percent is flagged when the 2025 net is below this)
Gross rose but net fell: TalentMarket

Sources in both files, ranked by net change in dollars (descending, ties: source name ascending):
Source              2025 Gross   2025 Fees    2025 Net  2026 Gross   2026 Fees    2026 Net  Net Change  Change %  Flags
Direct Clients       $4,000.00     $120.00   $3,880.00   $4,600.00     $138.00   $4,462.00    +$582.00    +15.0%  
TutorPro             $2,000.00     $200.00   $1,800.00   $2,400.00     $240.00   $2,160.00    +$360.00    +20.0%  
TalentMarket         $5,000.00     $750.00   $4,250.00   $5,600.00   $1,400.00   $4,200.00     -$50.00     -1.2%  
TOTAL (both)        $11,000.00   $1,070.00   $9,930.00  $12,600.00   $1,778.00  $10,822.00    +$892.00

ENTERED (only in 2026):
Source                   Gross        Fees         Net
MealDash             $1,800.00     $270.00   $1,530.00

EXITED (only in 2025):
Source                   Gross        Fees         Net
QuickDeliver         $1,500.00     $375.00   $1,125.00

Grand totals (all sources in each file):
  2025: gross $12,500.00, fees $1,445.00, net $11,055.00
  2026: gross $14,400.00, fees $2,048.00, net $12,352.00
```

TalentMarket is the header case: gross rose from $5,000.00 in 2025 to $5,600.00 in 2026, but fees rose from $750.00 to $1,400.00, so net fell from $4,250.00 to $4,200.00, a change of -$50.00 (-1.2%). Direct Clients gained the most net, +$582.00 (+15.0%), ahead of TutorPro at +$360.00 (+20.0%): the percent leader is not the dollar leader, which is why the ranking is by dollars. MealDash entered in 2026 with a net of $1,530.00 and QuickDeliver exited after 2025 with a net of $1,125.00; neither is folded into the other year's totals.

## Sibling split

- GigLedger totals one file: per-source gross, fees, net and fee percent within a single CSV.
- FeeDrift splits one file in half by date and compares fee percent between the halves.
- GigPair aligns two files by source and compares net between the two periods.

## Limits

- The comparison is only as complete as the rows given. A payment left out of either CSV is left out of every total, and the tool cannot know it is missing.
- Source names must match exactly between the two files. A source renamed by a platform shows up as one EXITED and one ENTERED source, not as a compared row.
- Net change percent is a ratio of the two net totals given, not a per-payment check. One unusual row moves a source's change without being flagged, unless it trips the n/a or small-base rules.
- Taxes, expenses other than the fee column, and multi-currency conversion are out of scope. All rows are treated as one currency.

## Files

- `gig_pair.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite with hand-computed fixtures (per-source A and B gross, fees and net with net changes and percents, the gross-up-net-down header pick, an entered and an exited source, a zero A net with n/a percent flagged, a small-base percent flagged and cleared by a `--small-base` override, malformed findings with exit 1, and AST parity assertions against GigLedger for the copied functions).
- `sample-gigs-a.csv`, `sample-gigs-b.csv`, `sample-report.txt`: the demo above.

## Smoke test

Run the tests with `python3 smoke_test.py`. It prints PASS or FAIL per assertion plus a final count, and exits nonzero on any failure.
