# GigLedger

GigLedger reads a gig income history and describes its sources, its active streaks, and its dead stretches.

## Who it is for

Gig workers who earn through several platforms (delivery, shopping, pet care, task work, and similar apps) and keep their own payment records. GigLedger turns one plain CSV of those payments into a clear picture of which platforms showed up, when the work ran in streaks, and where the dead stretches fell, with no account connections and no data leaving the machine.

## What it does

One CSV goes in, one plain text report comes out. Depending on the flags, the report describes:

- The cast: the set of sources in the record, their spans, and the center, spread, census, outliers, and outlier share of those spans.
- Active months and runs: active streaks and run statistics (share, median, IQR, average, census, and the outlier layer of each, on the record or on the span).
- Dead months and runs: dead streaks and the same run statistics for the stretches with no work at all.
- Bookends: the first and last segments of the record, including overlap, churn, churn share, and cast share views.
- Two single modes: wait (the waits between first appearances) and span share (the dead share of the file span).

GigLedger is the unified form of 56 factory tools from batches 94 to 151 that shared one gig record engine. Every absorbed tool is one flag combination of this program; EQUIVALENCE.md carries the full mapping and the byte for byte parity results.

## Requirements

- Python 3.12 or any Python 3 with the standard library. Nothing to install.
- One gig history CSV in the format below.

## CSV format

The header is exactly these columns, in any order:

```
date,source,gross,fee
2024-03-02,Instacart,486.00,24.30
2024-03-09,DoorDash,372.00,18.60
```

One row per gig payment. Dates are YYYY-MM-DD or YYYY-MM. A source is active in a month when at least one valid row exists for it that month. Malformed rows are excluded and listed as findings by line number at the end of the report; they are never silently dropped.

## Usage

```
python3 gig_ledger.py GIGS.csv [--subject cast|active|dead] [--stat share|median|iqr|average|census|streak|runs|outliers] [--layer plain|outlier] [--denominator span|record] [--alt] [--bookends] [--bookend-mode record|overlap|churn|churn-share|cast-share] [--mode wait|span-share] [--out FILE]
```

With no optional flags, GigLedger prints the RecordActiveStreak report (batch107), the base tool of the family.

### Options

- `--subject cast|active|dead`: what to measure. Cast is the set of sources and their spans. Active is active months and runs. Dead is dead months and runs. Default: active.
- `--stat share|median|iqr|average|census|streak|runs|outliers`: the statistic rung of the report. Default: streak.
- `--layer plain|outlier`: plain measures all runs; outlier measures only the outlier bounded subset of runs. Default: plain.
- `--denominator span|record`: record selects the whole record variants; span selects the span variants of the ladder. Default: record.
- `--alt`: selects the second absorbed edition of the active outlier span average and census tools (batches 148 and 149 instead of batch137). Only valid for that one combination family.
- `--bookends`: switches to a bookend report. Takes only `--bookend-mode` beside it.
- `--bookend-mode record|overlap|churn|churn-share|cast-share`: which bookend report. Default with `--bookends`: record.
- `--mode wait|span-share`: the two single purpose modes, RecordWait and RecordSpanShare. Stands alone.
- `--out FILE`: writes the report to FILE instead of stdout.

Combinations with no absorbed tool behind them are rejected with an error and exit code 2, for example `--subject cast --stat streak`.

### Exit codes

- 0: the report is clean.
- 1: data findings exist (malformed rows were excluded and listed). The report is still printed.
- 2: an error: missing file, malformed CSV, no valid rows, or an invalid flag combination. Errors print `error: ...` to stderr.

## Variant mapping summary

The 56 absorbed tools split as: RecordCast 5, RecordActive 23, RecordDead 21, the singles RecordWait, RecordSpanShare, and RecordBookends 3, and the gig bookend tools 4. The subject, stat, layer, and denominator flags cover the cast, active, and dead ladders (49 tools). `--mode` covers RecordWait and RecordSpanShare. `--bookends` with `--bookend-mode` covers RecordBookends and the 4 gig bookend tools. `--alt` separates the two editions of the active outlier span average and census tools. The complete tool by tool table is in EQUIVALENCE.md.

## Worked example

Running the default report on the bundled sample file:

```
$ python3 gig_ledger.py sample-gigs.csv
```

prints exactly this (also shipped as sample-report.txt):

```
RecordActiveStreak Report
=========================
Gigs file: sample-gigs.csv
Date range: 2024-03 to 2025-06
File span: 2024-03 to 2025-06, span length 16 months
Valid rows: 29
Months in union span: 16
Active months: 14
Dead months: 2
Dead share: 12.5%

The file span runs from the earliest active month of any source to the latest active month of any source. The span length is the number of calendar months in that run, inclusive.
A source is active in a month if at least one valid row exists for that source in that month, even a zero-gross row. A month is active if at least one source is active in it.
A dead month is a month inside the file span where no source was active at all. Dead months are listed in order.
The dead share is the dead count divided by the file span length, in percent to 1 decimal place. Shares are rounded independently with ROUND_HALF_UP.
A record with no dead months prints 0 plainly for the dead count and a dead share of 0.0 percent.
Every month in the file span is exactly one of active or dead, so the active count plus the dead count equals the span length.
A dead run is a maximal run of consecutive dead months: two dead months are consecutive when the second is the next month after the first. The dead runs section lists every run in order, with its start month, end month, and length.
The average run length is the total dead months divided by the number of runs, to 1 decimal place with ROUND_HALF_UP, averaged over runs only. The run lengths always sum to the total dead months.
Ties for the longest run go to the earliest run. A record with no dead months prints the run count as 0, the average run length as n/a plainly in words, never 0, and the longest run as 0 plainly in words. A record whose dead months are all consecutive has exactly 1 run.
An active streak is a maximal run of consecutive active months: two active months are consecutive when the second is the next month after the first. The longest active streak section gives the longest such run with its start month, end month, and length, lists every active run in order, and restates the active month count and the dead month count beside it.
Ties for the longest active streak go to the earliest streak. A fully active record, with no dead months, prints one active streak equal to the whole span, plainly. A single-month record prints that month as a streak of 1.
The active runs and the dead runs interleave to tile the file span, so the active month count plus the dead month count equals the span length.

DEAD MONTHS
1. 2024-09
2. 2024-10

DEAD RUNS
Dead run count: 1
Total dead months: 2
Average run length: 2.0 months
Longest run: 2 months (2024-09 to 2024-10)
Longest run start: 2024-09
Longest run end: 2024-10
Longest run length: 2 months
1. 2024-09 to 2024-10, 2 months
Dead months: 2
Dead share: 12.5%

LONGEST ACTIVE STREAK
Longest active streak: 8 months (2024-11 to 2025-06)
Active streak start: 2024-11
Active streak end: 2025-06
Active streak length: 8 months
Active run count: 2
1. 2024-03 to 2024-08, 6 months
2. 2024-11 to 2025-06, 8 months
Active months: 14
Dead months: 2
```

More examples:

```
$ python3 gig_ledger.py sample-gigs.csv --subject dead --stat streak
$ python3 gig_ledger.py sample-gigs.csv --subject cast --stat median
$ python3 gig_ledger.py sample-gigs.csv --subject active --stat iqr --layer outlier --denominator span
$ python3 gig_ledger.py sample-gigs.csv --bookends --bookend-mode churn-share --out report.txt
```

## Files

- `gig_ledger.py`: the tool itself, Python standard library only.
- `sample-gigs.csv`: the gig family's own sample input, kept as this product's canonical sample.
- `sample-report.txt`: a fresh default run on the sample, byte identical to the output above.
- `smoke_test.py`: the smoke suite for the unified option surface. Run `python3 smoke_test.py`.
- `README.md`: this file.
- `RELEASE_NOTES.md`, `X_POST.md`, `EQUIVALENCE.md`: release notes, announcement draft, and the consolidation evidence.
