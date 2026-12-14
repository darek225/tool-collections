# BenchPress

BenchPress runs a command a set number of times and reports timing statistics for it. It is a single Python 3 file, `bench_press.py`, and uses only the standard library. Nothing is installed and nothing is sent anywhere.

## How to run

```
python3 bench_press.py [--runs N] [--warmup W] [--csv FILE] [--shell] -- <command...>
```

The chosen form puts the command after `--`, for example:

```
python3 bench_press.py --runs 10 -- python3 -c "pass"
```

The command also works without `--` (`python3 bench_press.py --runs 2 python3 -c "pass"`), and a single quoted command string (`-- "python3 -c pass"`) is split with `shlex` before it runs. The `--` form is the documented one because it keeps command flags from being read as BenchPress flags.

## Flags

- `--runs N`: number of measured runs. Default 10.
- `--warmup W`: number of warmup runs before the measured runs. Default 0. Warmup runs are executed and timed, then discarded: they are excluded from every statistic and from the failure count.
- `--csv FILE`: also write per-run rows to FILE as CSV with the header `run,seconds,exit_code`, one row per measured run. The stdout report is printed either way.
- `--shell`: run the command through the shell as one string, so pipes and redirects work. Without `--shell` (the default) the command runs in list form with no shell, so shell metacharacters in the command are passed to the program as plain arguments, not interpreted.

Each run is timed with `time.perf_counter`. The command's stdout and stderr are discarded, so command output never mixes into the report.

## Report

The report prints one line per measured run (run number, time in seconds, `ok` or `FAIL`), then a summary block: runs ok, failures, median, mean, min, max, and spread. Times are in seconds with 3 decimal places. Spread is defined as max minus min, and the line is labeled `spread (max-min)`.

## Failure semantics

A run whose exit code is nonzero counts as a failure. Failed runs are excluded from the timing statistics (median, mean, min, max, spread are computed over successful runs only) and counted in the `failures` line. If some runs succeed, the report still prints normally and BenchPress exits 0. If every measured run fails, the summary says "All runs failed. No timing statistics.", the statistics lines show `n/a`, and BenchPress exits nonzero (1). A command that cannot be started at all, for example a program that does not exist, is recorded as exit code 127 for that run.

## Real example

Command:

```
python3 bench_press.py --runs 5 --warmup 1 -- python3 -c "pass"
```

Actual output:

```
BenchPress: python3 -c pass
Warmup runs: 1 (excluded from stats)

 Run   Time (s)  Status
   1      0.030  ok
   2      0.029  ok
   3      0.030  ok
   4      0.029  ok
   5      0.029  ok

Summary:
  runs ok: 5
  failures: 0
  median: 0.029 s
  mean: 0.029 s
  min: 0.029 s
  max: 0.030 s
  spread (max-min): 0.001 s
```

This times Python interpreter startup on a near-empty program, so the roughly 29 ms per run is startup cost, not program work. A later run will show slightly different numbers.

## Tests

```
python3 smoke_test.py
```

The smoke test runs three cases against the real tool: (a) a fast succeeding command (`sys.executable -c "pass"`) with `--runs 5` and `--csv`, asserting exit 0, the statistics lines, a summary count of 5 ok runs and 0 failures, and a CSV file with a header plus exactly 5 data rows; (b) a failing command (`sys.executable -c "import sys; sys.exit(3)"`) with `--runs 3`, asserting failures are reported as 3 and the exit code is nonzero; (c) `--runs 4 --warmup 2`, asserting the summary counts 4 measured runs, so warmup runs are excluded. It prints PASS or FAIL per check and exits nonzero on any failure. Current result: 22 of 22 checks pass.
