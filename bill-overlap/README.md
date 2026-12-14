# BillOverlap

BillOverlap compares two monthly bill histories and shows where one pulls ahead of the other, how the gaps between their runs behave, and which stretches are outliers.

BillOverlap is a bills and utilities collection tool: give it two monthly bill files (for example an electric history and a gas history) and it prints one paired report covering the months the two bills share, the months each bill led, the gaps between led months, the runs of consecutive led months, and the outlier stretches that sit outside the interquartile fences.

## Who it is for

Anyone who pays two recurring monthly bills and wants to see how they move against each other over years: households comparing electric and gas, landlords comparing utility accounts across properties, and bookkeepers sanity checking long bill histories before they go into a spreadsheet.

## Requirements

Python 3.8 or newer. Standard library only. No installation, no network.

## Input format

Each input is a CSV file with header `date,amount`. Dates are `YYYY-MM` month labels and amounts are decimal numbers, one row per month:

```
date,amount
2020-01,54.00
2020-02,146.00
```

Rows with a malformed date or amount, and duplicate months after the first occurrence, are excluded and listed at the end of the report under Findings; the run then exits with code 1. A file with a missing header column or zero valid rows is an error (exit 2).

## Usage

```
python3 bill_overlap.py FILE_A FILE_B [--labels A,B] [--axis lead|tie|trail|gap] [--stat share|median|iqr|average|census|longest|minimum|range|total|mode|detail] [--denominator span|history|window] [--neighbor] [--mode-rung 1-9] [--bookends] [--out FILE]
```

With no optional flags the report is the original OverlapLeadRunOutlierWindowShare report (lead axis, run family, outlier layer, window share).

### Options

| Flag | Values | Default | Meaning |
| --- | --- | --- | --- |
| `--labels A,B` | two comma separated labels | file basenames | Labels printed for bill A and bill B. |
| `--axis` | lead, tie, trail, gap | lead | Subject: the first bill's leads, tied months, the second bill's leads, or the pair's gaps directly. |
| `--stat` | share, median, iqr, average, census, longest, minimum, range, total, mode, detail | share | Statistic rung printed on top of the common report. Mode uses `--mode-rung`; detail locates every attaining entry. |
| `--denominator` | span, history, window | window | Share denominator: span is the overlap window, history is the whole paired record, window is the overlap window frame of the lead run family. |
| `--neighbor` | switch | off | Neighbor bounded outlier layer: statistics run over the gap list bounded by outlier neighbor runs. |
| `--mode-rung` | 1 to 9 | 1 | Mode ladder rung; only valid with `--stat mode`. |
| `--bookends` | switch | off | Bookends mode: the first and last overlap segments report of the batch 74 to 79 bookend tools. `--stat` selects the bookend tool: share, average, median, census on the lead axis; share and detail on the gap axis. |
| `--out FILE` | path | stdout | Write the report to a file instead of stdout. |
| `--family` | run, gap, plain, early, bookend | inferred | Extension flag, see below. |
| `--layer` | plain, outlier, neighbor, outlier-neighbor, neighbor-outlier | inferred | Extension flag, see below. |
| `--detail` | switch | off | Extension flag: the detail layer, see below. |
| `--gen N` | integer | latest | Extension flag: generation selector, see below. |

### Extension flags and validation rules

The consolidated interface in the publish census (axis, stat, denominator, neighbor, mode rung, bookends) cannot by itself name all 300 absorbed tools, for three measured reasons, each proven by running the originals (see EQUIVALENCE.md):

1. The lead axis carries two lineages, lead runs and lead gaps, with the same statistic names. `--family` separates them (run, gap, plain, early, bookend).
2. Detail tools and their non-detail twins share every census flag. `--detail` separates them.
3. The neighbor ladder was built in three naming generations (neighbor, outlier-neighbor, neighbor-outlier) whose reports differ cumulatively, and 10 flag combinations were built more than once as the report grew. `--layer` names the generation and `--gen` picks among repeated builds of one combination (default: the latest build).

Validation rules (all failures print `error: ...` on stderr and exit 2):

- A flag combination that matches no absorbed variant is an error; the message lists the combination.
- `--mode-rung` with any `--stat` other than mode is an error.
- `--bookends` combined with `--neighbor` or with `--stat mode` is an error.
- `--labels` must give exactly two non-empty labels separated by a comma.
- A missing or unreadable input file, a malformed CSV header, and a file with zero valid rows are errors, reported by the selected variant engine with the same messages the original tools printed.
- Unknown flag values are rejected by the argument parser with exit 2.

Exit codes: 0 for a clean report, 1 when the report lists Findings (excluded malformed or duplicate rows), 2 for the errors above.

## Examples

Default report on the bundled sample pair (electric versus gas, 72 paired months):

```
$ python3 bill_overlap.py sample-electric.csv sample-gas.csv --labels Electric,Gas
OverlapLeadRunOutlierWindowShare Report
=======================================
Bill A file: sample-electric.csv
Bill A label: Electric
Bill B file: sample-gas.csv
Bill B label: Gas
```

The full default report is shipped as `sample-report.txt`. Its closing section reads:

```
Outlier lead run window share inside overlap window
---------------------------------------------------
  Bill: Electric
    Months led inside overlap window: 43
    Run count inside overlap window: 20
    Outlier lead run count inside overlap window: 3
    Outlier lead run total inside overlap window: 21 months
    Overlap window length: 70 paired months
    Denominator: the share's denominator is the overlap window in paired months (70 paired months), while the outlier total is a calendar count (21 months)
    Outlier lead run window share inside overlap window: 30.0%
  Bill: Gas
    Months led inside overlap window: 17
    Run count inside overlap window: 17
    Outlier lead run count inside overlap window: 0
    Outlier lead run total inside overlap window: 0 months
    Overlap window length: 70 paired months
    Denominator: the share's denominator is the overlap window in paired months (70 paired months), while the outlier total is a calendar count (0 months)
    Outlier lead run window share inside overlap window: 0.0%
```

Tie axis, span denominator (the OverlapTieSpanShare variant):

```
$ python3 bill_overlap.py sample-electric.csv sample-gas.csv --labels Electric,Gas --axis tie --stat share --denominator span --family plain
```

Its closing section on the sample pair:

```
Tie span share
--------------
  Tie months inside overlap window: 10
  Overlap window length: 70 paired months
  Tie share of overlap window: 14.3%
  Denominator: the share's denominator is the overlap window in paired months.
```

Ninth mode of the neighbor bounded outlier detail ladder (lead gap axis, history denominator):

```
$ python3 bill_overlap.py sample-electric.csv sample-gas.csv --labels Electric,Gas --axis lead --family gap --layer neighbor-outlier --neighbor --detail --stat mode --mode-rung 9 --denominator history
```

Bookends mode (the BookendShare variant):

```
$ python3 bill_overlap.py sample-electric.csv sample-gas.csv --labels Electric,Gas --bookends --stat share
```

## Rules and rounding notes

- A month is paired when both files have a valid row for it. The paired span, union window, and overlap window are computed over paired months only.
- The leader of a paired month is the bill with the larger amount. An exactly tied month leads for neither bill and is never a window endpoint.
- A month present in only one file is unpaired and does not count toward span or window lengths, but a calendar month strictly between two consecutive led months still counts toward the gap between them, because gaps are calendar counts.
- Gaps are whole calendar months strictly between two consecutive led months inside the overlap window (calendar distance minus one). Ties for the longest gap go to the earliest gap.
- Runs are consecutive led months on the paired-month sequence restricted to the overlap window; tied months, months led by the other bill, and unpaired months all break a run.
- Quartiles use the median-of-halves rule: the median is the middle value for an odd count or the mean of the two middle values for an even count; quartiles are medians of the lower and upper halves. The interquartile range is the upper quartile minus the lower quartile.
- Outlier fences are the quartiles plus or minus 1.5 times the interquartile range. A value exactly at a fence is not an outlier; the test uses exact fence values, not the printed rounded ones.
- Percents and averages are computed with Decimal, printed to 1 decimal place, rounded once, independently, and never adjusted, so printed shares may sum to 99.9 or 100.1 percent.
- A statistic with nothing to summarize prints n/a plainly, never 0. A share with a real zero numerator prints 0.0 percent.
- Census buckets for run and gap lengths are: length 1; 2 to 3; 4 to 6; 7 or more.

## Variant mapping summary

All 300 absorbed tools (293 paired-bill ladder tools from batches 92 to 227, the 3 ninth-mode tools of batch 228, and the 4 bookend tools of batches 74 to 79) are one flag combination each. The full table, with the batch and slug of every absorbed tool and its exact flags, is in EQUIVALENCE.md, together with the byte-for-byte equivalence results. In short: `--axis` picks the subject, `--family` picks the lineage, `--stat` and `--mode-rung` pick the rung, `--denominator` picks the share denominator, `--layer` (or `--neighbor`) picks the bounded layer generation, `--detail` adds the detail layer, `--gen` picks among repeated builds, and `--bookends` selects bookends mode.

## Files

- `bill_overlap.py`: the consolidated tool (single file, standard library only). Each absorbed tool's engine is preserved verbatim in a compressed variant library inside the file; the unified command line validates the flags, selects the matching variant, and runs it, so every variant report is reproduced byte for byte.
- `smoke_test.py`: option surface smoke suite (axes, stats, denominators, neighbor, detail, bookends, mode rungs 1 to 9, error paths, help).
- `sample-electric.csv` and `sample-gas.csv`: the canonical sample pair.
- `sample-report.txt`: a fresh run of the default command on the sample pair with `--labels Electric,Gas`.
- `EQUIVALENCE.md`: full variant mapping and equivalence results.
- `RELEASE_NOTES.md` and `X_POST.md`: release notes and the announcement draft.
