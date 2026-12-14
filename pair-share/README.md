# PairShare

PairShare shows the composition of two paired bills. For each month that both bills have in one stated year, it prints each bill's amount, the combined total, and each bill's share percent of that combined total. It also names the crossing month and each bill's average share across the paired months.

All money and percents are Decimal. Shares are shown with 1 decimal, rounded with ROUND_HALF_UP.

## The sibling split

- BillPair aligns the amounts: it pairs two bill histories by month and shows the amounts side by side.
- PairSmooth levels the pair: it works on the level you would pay each month to smooth the pair out.
- PairRamp trends it: it shows how the pair changes over time.
- PairShare shows composition: what fraction of each paired month, and of the paired total, each bill makes up, and when the smaller bill takes over.

## The crossing, defined exactly

Crossing definition: the first month where the bill that was the smaller share in the first paired month reaches or passes 50 percent.

- Shares are defined per paired month: each bill's amount divided by that month's combined total.
- The smaller bill is set by the first paired month. The crossing is the first paired month where that bill's share reaches or passes 50 percent.
- If that never happens, the report prints "no crossing" plainly on the CROSSING line.
- If the two bills are exactly 50/50 in the first paired month, the report states that there is no smaller bill and no crossing is tracked. It never crashes on that case.
- A paired month where both bills are zero has no shares. It is listed as a zero month with dashes instead of percents, and it is skipped when looking for the crossing.

## Usage

```
python3 pair_share.py FILE_A.csv FILE_B.csv --year YYYY [--out PATH] [--labels "LabelA,LabelB"]
```

- Two positional CSV files, each with header `date,amount`, date as YYYY-MM or YYYY-MM-DD, amount as a plain decimal.
- `--year YYYY` is required. Only rows in that year pair up. Rows outside the year are excluded from pairing and counted on a note line per file.
- `--labels "Electric,Gas"` is optional. The defaults are the two file basenames without extension.
- `--out PATH` is optional: write the report to that file instead of stdout.

Example:

```
python3 pair_share.py sample-electric.csv sample-gas.csv --year 2025 --labels "Electric,Gas"
```

## How shares and averages work

- Per month: share is that bill's amount divided by the month's combined total, shown as a percent with 1 decimal, ROUND_HALF_UP.
- Average shares are computed from summed amounts: each bill's total over the paired months divided by the combined paired total. That is the summed-amounts basis, and the report says so on the average line. It is not an average of the monthly percents.
- Unpaired months are excluded from shares and averages and are listed by name on the Unpaired months line. They are never zero-filled.
- Malformed rows and duplicate months are findings per file, listed by line number. The first occurrence of a month is kept and duplicates are never merged, exactly as in BillPair.

## Exit codes

- 0: clean.
- 1: findings exist (malformed rows or duplicate months). The report is still printed.
- 2: usage or IO error, a bad header, or a file with zero valid rows at all. Errors are one clean line on stderr, with no traceback.

## Example output

The demo files are `sample-electric.csv` and `sample-gas.csv`: a realistic full 2025 year, gas peaking in winter and electric peaking in summer. The output below is also saved as `sample-report.txt`.

```
PairShare Report
================
Year: 2025
Bill A file: sample-electric.csv
Bill A label: Electric
Bill B file: sample-gas.csv
Bill B label: Gas
Paired months: 12
Crossing definition: the first month where the bill that was the smaller share in the first paired month reaches or passes 50 percent.
CROSSING: Apr (2025-04) - Electric, the smaller bill in Jan (2025-01), reaches 59.5% of the combined total

Month      Electric          Gas     Combined Electric %      Gas %
Jan          $95.00      $185.00      $280.00      33.9%      66.1%
Feb         $100.00      $165.00      $265.00      37.7%      62.3%
Mar         $110.00      $130.00      $240.00      45.8%      54.2%
Apr         $125.00       $85.00      $210.00      59.5%      40.5%
May         $150.00       $45.00      $195.00      76.9%      23.1%
Jun         $185.00       $32.00      $217.00      85.3%      14.7%
Jul         $210.00       $28.00      $238.00      88.2%      11.8%
Aug         $205.00       $29.00      $234.00      87.6%      12.4%
Sep         $165.00       $38.00      $203.00      81.3%      18.7%
Oct         $130.00       $65.00      $195.00      66.7%      33.3%
Nov         $105.00      $120.00      $225.00      46.7%      53.3%
Dec          $98.00      $175.00      $273.00      35.9%      64.1%

Unpaired months: none

Average shares (summed-amounts basis: each bill total over paired months divided by the combined paired total):
  Electric total (paired months): $1,678.00
  Gas total (paired months): $1,097.00
  Combined total (paired months): $2,775.00
  Average share: Electric 60.5%, Gas 39.5%
Share rounding: 1 decimal, ROUND_HALF_UP.
```

In January gas is the larger bill (66.1 percent) and electric is the smaller one at 33.9 percent. Electric climbs through spring and reaches 59.5 percent in April, so April is the crossing. Across the paired year, electric averages 60.5 percent and gas 39.5 percent on the summed-amounts basis.

## Files

- `pair_share.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite with hand-computed shares, a planted crossing, a no-crossing fixture, an unpaired month, a both-zero paired month, the 50/50 first-month case, and an AST parity check against BillPair.
- `sample-electric.csv`, `sample-gas.csv`, `sample-report.txt`: the demo above.

Run the tests with `python3 smoke_test.py`.
