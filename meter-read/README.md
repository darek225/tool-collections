# MeterRead

MeterRead reads a utility meter log CSV that you keep yourself and reports usage and cost per meter. It is a single Python file, standard library only, and all money and usage math is done in Decimal.

It is a manual log by design: no network, no accounts, no uploads. You read your meters, you type the readings into a CSV, MeterRead does the arithmetic.

## Usage

```
python3 meter_read.py LOG.csv --rate 0.012 [--spike-pct 50]
python3 meter_read.py --template > my-log.csv
```

- `--rate` is the cost per unit (required for a report). One rate applies to every meter in the file, so keep separate log files per meter if your water and electric rates differ and you want exact costs for both.
- `--spike-pct` is the spike threshold in percent (default 50).
- `--out FILE` also writes the report to a file.
- `--template` prints a ready-to-fill log template and exits: the header row, starter readings for an electric and a water meter, two follow-up months, and a worked RESET row for a meter replacement, all as real log rows you replace with your own dates, meter names, and readings. The same file ships in this folder as `template-log.csv`, and it is itself a valid log: running a report on it as-is works, so you can see the report shape before you type a single real reading.

## Input format

Columns: `date,meter,reading` plus an optional 4th column, `note`.

```
date,meter,reading,note
2026-09-01,electric,41230,
2026-09-01,water,108400,
```

- `date` is YYYY-MM-DD. `reading` is the cumulative meter value.
- Rows may be out of order. MeterRead sorts each meter's rows by date before computing anything.
- Malformed rows are counted and reported by line number with a reason. They are never silently dropped.
- A duplicate date+meter row is reported by line number and is not merged or counted a second time. The first row in the file for that date and meter is the one used.

## What the report shows

Per meter:

- Usage per period: for each pair of consecutive readings, the from date, to date, number of days, and usage (the difference between the readings).
- Cost per period at the given rate, plus a total usage and total cost.
- Average daily usage: total usage divided by the total number of days covered by valid periods.
- Spike flags: a period is flagged when its daily usage exceeds the rolling average of all prior periods' daily usage for that meter by more than the spike percent. The flag names the period and prints both daily numbers, because a spike usually means a possible leak or a misread meter.
- A usage-over-time chart: one ASCII bar per period, labeled with the period end date and that period's exact usage. The longest bar is 40 `#` characters and every other bar is scaled by the same factor (usage divided by the per-character unit, rounded half up), computed from the same Decimal usage values printed in the period list, so the chart can never disagree with the numbers next to it. The header line states how many units one `#` stands for.
- Resets and anomalies, as described below.

## Reset rule

A meter swap or a meter that rolls back to zero is recorded with a row whose reading cell is the literal text `RESET`.

The exact rule MeterRead implements: in date sorted order for a meter, a RESET row must appear between the last old meter reading and the first new meter reading. The RESET row may carry the new meter's starting reading in the optional 4th column. If it does, the period from the RESET date to the next normal reading has usage equal to that reading minus the base. If the RESET row carries no base, the next normal reading becomes the new base and no usage period is emitted across the reset.

A reading that is lower than the previous reading, with no RESET row since the last normal reading, is flagged in the report as an anomaly with its line number and both readings. It produces no usage period, never becomes negative usage, and does not change the baseline, so the next valid period is measured from the last good reading.

## Sample

`sample-log.csv` is a plausible home water and electric log, including an electric meter replacement on 2026-12-20 recorded as a RESET row with base 0. Run:

```
python3 meter_read.py sample-log.csv --rate 0.012
```

Real output (also saved as `sample-report.txt`):

```
MeterRead Report
Input: sample-log.csv
Rate: 0.012 per unit
Spike threshold: 50 percent over the rolling average of prior periods

Meter: electric
  Valid readings: 6
  Periods:
    2026-09-01 to 2026-10-01: 30 days, usage 665, daily 22.167, cost $7.98
    2026-10-01 to 2026-11-01: 31 days, usage 615, daily 19.839, cost $7.38
    2026-11-01 to 2026-12-01: 30 days, usage 870, daily 29.000, cost $10.44
    2026-12-20 to 2027-01-01: 12 days, usage 280, daily 23.333, cost $3.36 (first reading after reset)
    2027-01-01 to 2027-02-01: 31 days, usage 870, daily 28.065, cost $10.44
  Usage over time (bar per period, one # is about 21.75 units, longest bar is 40):
    2026-10-01 |############################### 665
    2026-11-01 |############################ 615
    2026-12-01 |######################################## 870
    2027-01-01 |############# 280
    2027-02-01 |######################################## 870
  Total usage: 3300
  Total cost: $39.60
  Average daily usage: 24.627 over 134 days
  Reset on 2026-12-20 (line 10): new meter base 0, usage after the reset is counted from that base.

Meter: water
  Valid readings: 6
  Periods:
    2026-09-01 to 2026-10-01: 30 days, usage 1750, daily 58.333, cost $21.00
    2026-10-01 to 2026-11-01: 31 days, usage 1670, daily 53.871, cost $20.04
    2026-11-01 to 2026-12-01: 30 days, usage 1570, daily 52.333, cost $18.84
    2026-12-01 to 2027-01-01: 31 days, usage 1570, daily 50.645, cost $18.84
    2027-01-01 to 2027-02-01: 31 days, usage 1650, daily 53.226, cost $19.80
  Usage over time (bar per period, one # is about 43.75 units, longest bar is 40):
    2026-10-01 |######################################## 1750
    2026-11-01 |###################################### 1670
    2026-12-01 |#################################### 1570
    2027-01-01 |#################################### 1570
    2027-02-01 |###################################### 1650
  Total usage: 8210
  Total cost: $98.52
  Average daily usage: 53.660 over 153 days

Malformed rows: 0
Duplicate date+meter rows: 0

Footer: MeterRead works from a manual log you keep yourself. No network, no accounts, no uploads.
```

## Errors

Bad input gets a plain `Error:` message and a nonzero exit code, never a traceback. Row level problems (bad date, bad reading, wrong column count) are reported inside the report itself, by line number.

## Test

```
python3 smoke_test.py
```

The smoke test builds a fixture CSV with known readings and asserts per period usage and cost to the cent in Decimal, the average daily usage, exactly one spike flag, one RESET row handled under the rule above with usage after the reset counted from the new base, one unexplained lower reading flagged as an anomaly, and no negative usage anywhere. It also checks malformed and duplicate reporting and clean error handling.

## Files

- `meter_read.py`: the tool.
- `smoke_test.py`: the test described above.
- `sample-log.csv`: sample water and electric log.
- `sample-report.txt`: report generated from the sample log.
- `template-log.csv`: the ready-to-fill log template that
  `--template` prints.
