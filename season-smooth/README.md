# SeasonSmooth

SeasonSmooth shows the seasonal shape of one variable bill across multiple years. It reads a CSV of one bill, one row per month, spanning as many years as you have, groups the rows by calendar month, and averages each calendar month across the years that cover it. The result is a per-month table: for January through December, the average amount, how many years back that average, the cheapest and most expensive actual bills seen for that month, and each month's share of the year's typical spend. It is the multi-year sibling of BillSmooth (batch35), which levels a single history into one flat amount instead of splitting it by season.

All money math is Decimal.

## Requirements

- Python 3 (standard library only)

## Input format

```
python3 season_smooth.py BILLS.csv [--out PATH]
```

- `BILLS.csv`: header `date,amount`. Date is YYYY-MM-DD or YYYY-MM. Amount is a plain decimal, e.g. `168.42`.
- `--out`: write the report to this file instead of stdout.
- One bill per run, one row per (year, month). The CSV does not need to be in order; rows are sorted by the tool.
- At least 2 valid rows are required.

## Method

This is the exact method the tool implements; the report states the key parts of it.

- Parsing follows BillSmooth's discipline. Amounts are quantized to cents with ROUND_HALF_UP on load. Malformed rows (bad date, bad, non-finite, or negative amount, missing fields, empty row) are excluded and listed as findings by line number. A duplicate (year, month) pair is excluded as a finding; the first occurrence is kept and duplicates are never merged.
- For each calendar month with at least one contributing year: average = sum of that month's amounts across the contributing years divided by the count of contributing years, Decimal, rounded to cents with ROUND_HALF_UP. The table also shows that year count and the minimum and maximum actual amounts for the month.
- A partial year counts only for the months it covers: a year with only January through June rows contributes to those six months and to no others. A month backed by exactly one year is marked `single-year` in its table row, because an average of one is just that one bill. If only one distinct year is present in the whole file, the header notes that every average is single-year; that is a note, not an error.
- Share = the month's average as a percent of the sum of the averages of the months present, 1 decimal, ROUND_HALF_UP. The report states that base (the sum of the averages) in a note line. Shares are computed only over the months present, so if some calendar months have no data, the shares of the present months still add to about 100 percent of that smaller base.
- Most and least expensive months are named by average. On a tie, the earliest calendar month wins; the report states that rule.
- Calendar months with no data at all do not appear in the table; they are listed together on a `No data:` line.

## Report contents

- Header: the bills file name, the years covered, the number of valid rows, and the partial-year note (plus the single-year note when only one year is present).
- The per-month table: month, years contributing, average, min, max, share, and the `single-year` marker where it applies.
- A note stating the share base (the sum of the averages of the months present).
- The most expensive and least expensive calendar months on average, with the tie rule stated.
- A `No data:` line naming any calendar months with no data, when there are any.
- A findings section listing excluded rows by line number, when there are any.

## Exit codes

- 0: clean run, no findings.
- 1: the report completed but findings exist (malformed or duplicate rows, listed in the report).
- 2: usage or IO errors: missing or unreadable file, bad header, or fewer than 2 valid rows. Errors are one line on stderr starting with `error:`, with no traceback.

## Example

Demo file: `sample-bills.csv`, three years of electric bills, 2024-01 through 2026-12 (36 rows), with a believable seasonal shape: high in July, August, and January, low in April and October, amounts from $91.45 to $258.40 varying year to year.

```
$ python3 season_smooth.py sample-bills.csv
```

Output (also saved as `sample-report.txt`):

```
SeasonSmooth Report
===================
Bills file: sample-bills.csv
Years covered: 2024, 2025, 2026
Valid rows: 36
Note: a partial year counts only for the months it covers.

Month   Years    Average        Min        Max   Share
Jan         3    $220.08    $209.70    $232.15   10.8%
Feb         3    $196.60    $188.95    $204.60    9.6%
Mar         3    $143.55    $136.50    $151.35    7.0%
Apr         3     $96.53     $91.45    $101.80    4.7%
May         3    $100.67     $95.15    $106.25    4.9%
Jun         3    $156.92    $147.65    $168.90    7.7%
Jul         3    $243.25    $229.60    $258.40   11.9%
Aug         3    $245.78    $238.20    $252.30   12.0%
Sep         3    $188.43    $179.55    $197.30    9.2%
Oct         3    $105.22     $98.30    $112.45    5.1%
Nov         3    $139.92    $131.85    $149.20    6.8%
Dec         3    $207.87    $198.25    $219.80   10.2%

Note: Share is each month's average as a percent of the sum of the averages of the months present ($2,044.82).
Most expensive month on average: August at $245.78
Least expensive month on average: April at $96.53
Note: on a tie for most or least expensive, the earliest calendar month wins.
```

So for this household August is the expensive month at a $245.78 average, about 2.5 times the April average of $96.53, and August alone is 12.0 percent of the typical year's spend as measured by the sum of the monthly averages.

## Honest limits

- Averages across years hide any trend within a month. If January bills are rising year over year, the January average understates the latest January; look at the min and max columns to see the spread the average is smoothing over.
- A single-year month is one bill, not a pattern. The `single-year` marker is there so those rows are not read with the same confidence as a three-year average.
- Shares are relative to the months present only. If winter months are missing from the file, the shares of the remaining months are inflated relative to a full year, and the stated base in the note line is what they are shares of.
- One bill per run, amounts only. There is no multi-bill mode, no per-year breakdown table, and no trend or forecast calculation.
- Months are calendar months. A YYYY-MM-DD date counts toward its calendar month, and two rows in the same calendar month of the same year are a duplicate finding.

## Files

- `season_smooth.py`: the tool, single file, Python standard library only.
- `smoke_test.py`: assertion suite with hand-computed fixtures (see below).
- `sample-bills.csv`, `sample-report.txt`: the demo above.

## Smoke test

```
python3 smoke_test.py
```

The smoke test generates its fixtures in a temp dir (it does not rely on the demo files) and checks a hand-computed 2-year history: January, February, April, June, and August averages, year counts, mins, and maxes asserted to the cent by importing the module, the sum of averages (545.00) and every share (Jan 20.2%, Feb 16.5%, Apr 11.0%, Jun 14.7%, Aug 37.6%), August named most expensive and April least, the single-year marker on the June row and its absence on the January row, the No data line naming Mar, May, Jul, Sep, Oct, Nov, Dec, a malformed row and a duplicate (year, month) row each appearing as findings with exit 1 and the duplicate never merged, and a missing file and a one-valid-row file each exiting 2 with one clean error line and no traceback. 61 assertions in total.
