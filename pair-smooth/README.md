# PairSmooth

Level the combined monthly amount of two bills. PairSmooth reads the same two bill CSVs as BillPair, pairs the months for one stated year using BillPair's rules, and then applies BillSmooth's leveling to the combined monthly totals: one flat combined amount per paired month, a running-balance table, and the cushion needed at the start to never go negative paying that level amount.

All money math is Decimal, quantized to cents with ROUND_HALF_UP.

## Usage

```
python3 pair_smooth.py FILE_A.csv FILE_B.csv --year YYYY [--out PATH] [--labels "LabelA,LabelB"]
```

Example:

```
python3 pair_smooth.py electric.csv gas.csv --year 2025
```

Shipped input form:

- Two positional CSV arguments, each in BillSmooth format: header `date,amount`, with date as YYYY-MM or YYYY-MM-DD and amount as a plain decimal, e.g. `168.42`.
- `--year YYYY` is required. Only rows in the stated year pair up.
- `--out PATH` is optional: write the report to that file instead of stdout.
- `--labels "Electric,Gas"` is optional: two labels separated by a comma, naming the two bills in the report. The defaults are the two file basenames without extension.

## How it works

- Pairing follows BillPair. Rows are matched by calendar month within the stated year. A YYYY-MM-DD date counts toward its calendar month.
- A month missing either bill is excluded from the level math and named on the Unpaired months line, stating which bill is missing. It is never zero-filled.
- Rows outside the stated year are excluded from pairing and counted on a note line per file. They are never an error.
- Level math follows BillSmooth, applied to the combined totals: level = combined total of the paired months / number of paired months, Decimal quantized to cents with ROUND_HALF_UP. The report states that the level covers only the paired months.
- Residual line: level amount x months vs the combined total, and the residual. Rounding the level to cents can leave a residual of a cent or two; the report prints it instead of hiding it.
- Running table over the paired months in chronological order: month, bill A, bill B, combined, level, that month's surplus or deficit (level minus combined), and the running balance after that month.
- CUSHION line: the month where the running balance was most negative, and that amount, which is the cushion needed at the start to never go negative paying the level combined amount. If the running balance never went negative, the line says so and gives the minimum running balance.
- PEAK line: the paired month with the highest combined total.

## Findings

- Malformed rows (bad date, bad amount, missing fields, empty row) are listed in the report by line number per file and excluded.
- Duplicate months are a finding listed by line number per file. The first occurrence is kept, the duplicate is excluded, and duplicates are never merged.

## Exit codes

- 0: clean.
- 1: findings exist (malformed rows or duplicate months). The report is still printed.
- 2: usage or IO error, a bad header, or a file with zero valid rows at all. Errors are one line on stderr, with no traceback.
- Careful: zero paired months is a clean report (level shown as n/a, no division) as long as both files have valid rows, for example valid rows only in other years. A combined total of 0 across paired months gives a level of $0.00 and the table still prints.

## Example

Demo files: `sample-electric.csv` and `sample-gas.csv`, each a realistic full 2025 year of 12 months. Electric peaks in winter and rises again in summer; gas peaks in winter and falls to a small summer base. Both bills peak together in December.

```
$ python3 pair_smooth.py sample-electric.csv sample-gas.csv --year 2025 --labels "Electric,Gas"
```

Output (also saved as `sample-report.txt`):

```
PairSmooth Report
=================
Year: 2025
Bill A file: sample-electric.csv
Bill A label: Electric
Bill B file: sample-gas.csv
Bill B label: Gas
Paired months: 12 of 12
Level covers only the paired months (12 paired months).

Combined total (paired months only, 12 paired months): $2,680.70
Level combined amount: $223.39 (combined total / paired months, rounded to cents with ROUND_HALF_UP)
Residual: level amount x months = $2,680.68 vs combined total $2,680.70, residual -$0.02

Month        Electric          Gas     Combined        Level  Surplus/Deficit      Running
2025-01       $210.45      $145.80      $356.25      $223.39         -$132.86     -$132.86
2025-02       $195.30      $132.45      $327.75      $223.39         -$104.36     -$237.22
2025-03       $150.20       $98.60      $248.80      $223.39         -$25.41     -$262.63
2025-04       $110.60       $62.30      $172.90      $223.39          +$50.49     -$212.14
2025-05        $95.40       $38.15      $133.55      $223.39          +$89.84     -$122.30
2025-06       $105.75       $28.90      $134.65      $223.39          +$88.74      -$33.56
2025-07       $135.90       $26.40      $162.30      $223.39          +$61.09      +$27.53
2025-08       $130.25       $27.10      $157.35      $223.39          +$66.04      +$93.57
2025-09       $115.80       $35.75      $151.55      $223.39          +$71.84     +$165.41
2025-10       $125.50       $58.20      $183.70      $223.39          +$39.69     +$205.10
2025-11       $165.35      $102.65      $268.00      $223.39          -$44.61     +$160.49
2025-12       $225.60      $158.30      $383.90      $223.39         -$160.51       -$0.02

Unpaired months: none
PEAK: Dec (2025-12) had the highest combined total at $383.90.
CUSHION: most negative running balance was -$262.63 in 2025-03; you would have needed $262.63 at the start to never go negative paying the level combined amount.
```

Read the demo like this: the household's two bills together cost 2,680.70 across the 12 paired months of 2025, so the flat combined payment is 223.39 a month. Paying 223.39 through the expensive winter start runs the balance down to -262.63 by March, so a cushion of 262.63 at the start covers the whole year. December is the peak combined month at 383.90. The residual is -0.02 because 223.39 x 12 = 2,680.68, two cents under the true total.

## Limits

- One stated year per run, and exactly two bills per run. Run the tool once per year or per pair.
- Amounts only. Due dates and payment timing are not covered.
- The level amount is an average over the paired months only and hides any trend.
- One row per month per file. Two rows in the same calendar month in one file are a duplicate finding, not two bills to add together.

## Files

- `pair_smooth.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite with hand-computed fixtures (a main pair with the level, each month's surplus or deficit, running balances, residual and cushion asserted to the cent, a month present in only one file, a residual case, a duplicate month finding with exit 1, a never-negative cushion case, and zero paired months and zero combined total edge cases).
- `sample-electric.csv`, `sample-gas.csv`, `sample-report.txt`: the demo above.

Run the tests with `python3 smoke_test.py`.
