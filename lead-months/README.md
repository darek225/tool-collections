# LeadMonths

LeadMonths reads two bill CSVs in BillPair format and reports which bill led each paired month across the whole history of both files: a per-month table of both amounts, the leader, and the margin, plus per-bill counts of months led and the longest run of consecutive led months for each bill.

## Input

Two positional CSV files, each with header `date,amount`. Dates are `YYYY-MM` or `YYYY-MM-DD`, one row per month per bill. There is no `--year` flag: every month in both files is considered. The loader and pairing are copied from BillPeak (which itself copied BillPair).

## How to run

```
python3 lead_months.py sample-electric.csv sample-gas.csv --labels "Electric,Gas"
```

The `--labels` option names the two bills in the report. Without it, the labels default to the two file basenames without extension.

To write the report to a file instead of stdout:

```
python3 lead_months.py sample-electric.csv sample-gas.csv --labels "Electric,Gas" --out report.txt
```

Exit codes mirror BillPair: 0 clean, 1 when findings exist (the report is still printed), 2 on usage or IO error, bad header, bad `--labels`, or a file with zero valid rows, each as one clean error line with no traceback. If there are zero paired months, the report states that plainly (no per-month rows, both bills at 0 led, no runs) rather than erroring, unless a file has zero valid rows, which is still exit 2.

## Rules

- Pairing: a month is paired when both files have a valid row for that (year, month) key. Leadership is reported over paired months only. Months present in exactly one file are counted and listed as unpaired.
- Leader: the bill with the larger amount that month. The margin is the absolute difference, a Decimal quantized to cents.
- Tie rule: an exactly tied month leads for neither bill. It is reported as TIED with margin $0.00 and counted as a tie month.
- Overall leader: a summary line names which bill led more months overall, or says the bills are level if the counts are equal.
- Run rules: runs are over paired months only. A run continues only when the next paired month is the next calendar month AND the same bill leads. An unpaired month between two paired months breaks the run (calendar gap). A tied month breaks both runs. Ties for longest run: the earliest run wins.
- Per bill, the report gives the count of months it led and its longest lead run as "N months, YYYY-MM to YYYY-MM", or plainly none if the bill never led.
- Malformed rows and duplicate months are listed as findings by line number per file, never silently dropped. The first occurrence of a month is kept and duplicates are never merged. Amounts are Decimal, quantized to cents with ROUND_HALF_UP on load.

## Example

Command:

```
python3 lead_months.py sample-electric.csv sample-gas.csv --labels "Electric,Gas" --out sample-report.txt
```

Real output (also saved as `sample-report.txt`):

```
LeadMonths Report
=================
Bill A file: sample-electric.csv
Bill A label: Electric
Bill B file: sample-gas.csv
Bill B label: Gas
Rule: leadership is computed over paired months only. A month is paired when both files have a valid row for that month.
Paired months: 14
Unpaired months: 0
Tie months: 0
Overall leader: Electric led more months (8 to 6).
Tie rule: an exactly tied month leads for neither bill; it is reported as TIED with margin $0.00 and counted as a tie month.
Run rules: runs are over paired months only; a run continues only when the next paired month is the next calendar month and the same bill leads; an unpaired month between two paired months breaks the run (calendar gap); a tied month breaks both runs. Ties for longest run: the earliest run wins.

Per-month results (paired months only):
  Month | Electric | Gas | Leader | Margin
  2024-01 | $185.20 | $224.60 | Gas | $39.40
  2024-02 | $178.40 | $215.30 | Gas | $36.90
  2024-03 | $152.10 | $168.90 | Gas | $16.80
  2024-04 | $118.60 | $92.40 | Electric | $26.20
  2024-05 | $104.30 | $48.20 | Electric | $56.10
  2024-06 | $168.90 | $31.50 | Electric | $137.40
  2024-07 | $214.70 | $27.80 | Electric | $186.90
  2024-08 | $228.35 | $26.90 | Electric | $201.45
  2024-09 | $176.50 | $34.60 | Electric | $141.90
  2024-10 | $124.80 | $71.30 | Electric | $53.50
  2024-11 | $158.25 | $142.60 | Electric | $15.65
  2024-12 | $196.40 | $238.15 | Gas | $41.75
  2025-01 | $204.90 | $251.70 | Gas | $46.80
  2025-02 | $189.55 | $229.40 | Gas | $39.85

Bill: Electric
  Months led: 8
  Longest lead run: 8 months, 2024-04 to 2024-11

Bill: Gas
  Months led: 6
  Longest lead run: 3 months, 2024-01 to 2024-03
```

In the sample, Gas leads the winter months at both ends of the history and Electric leads the long stretch in between. Electric led 8 months to Gas at 6. The longest Electric run is 8 months, 2024-04 to 2024-11. Gas has two runs of 3 months (2024-01 to 2024-03 and 2024-12 to 2025-02); the tie for longest goes to the earliest run, 2024-01 to 2024-03.

## Siblings

- BillPeak reports, per bill, its single peak month over paired months and how far the latest month has fallen from that peak. LeadMonths is the month-by-month view instead: who led every paired month, by how much, and in what runs.
- PeakShare reports, per bill, its peak month and that peak amount as a share of the combined total in the peak month. It is also a peak view, not a leadership view.
- BillPair aligns two bill histories by month for one stated year.

## Files

- `lead_months.py` - the tool, single-file Python 3, standard library only.
- `smoke_test.py` - run `python3 smoke_test.py` to verify it, including an AST parity check of the copied functions against BillPeak.
- `sample-electric.csv` - a realistic electric bill history spanning 2024-01 to 2025-02.
- `sample-gas.csv` - a realistic gas bill history spanning 2024-01 to 2025-02.
- `sample-report.txt` - the output of the example command above.
