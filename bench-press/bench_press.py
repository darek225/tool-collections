#!/usr/bin/env python3
"""BenchPress: run a command N times and report timing stats.

Single file, standard library only.

Usage:
    python3 bench_press.py [--runs N] [--warmup W] [--csv FILE] [--shell] -- <command...>

The command after -- is executed in list form (no shell) by default.
If the command arrives as a single quoted string, it is split with
shlex before execution. With --shell, the command tokens are joined
into one string and run through the shell instead.

Warmup runs are executed and timed but excluded from all statistics.
A measured run with a nonzero exit code counts as a failure: it is
excluded from the timing statistics and reported in the failure count.
If every measured run fails, BenchPress says so plainly and exits 1.
"""

import argparse
import csv
import shlex
import statistics
import subprocess
import sys
import time


def parse_args(argv):
    """Split argv on the first '--': options before it, command after it.

    If there is no '--', argparse's REMAINDER captures the command from
    the first non-option token onward.
    """
    if "--" in argv:
        idx = argv.index("--")
        opt_argv = argv[:idx]
        command_tokens = argv[idx + 1:]
    else:
        opt_argv = argv
        command_tokens = None

    parser = argparse.ArgumentParser(
        prog="bench_press.py",
        description="Run a command N times and report timing stats.",
    )
    parser.add_argument("--runs", type=int, default=10,
                        help="number of measured runs (default: 10)")
    parser.add_argument("--warmup", type=int, default=0,
                        help="number of warmup runs, excluded from stats (default: 0)")
    parser.add_argument("--csv", metavar="FILE", default=None,
                        help="also write per-run rows (run, seconds, exit_code) to FILE")
    parser.add_argument("--shell", action="store_true",
                        help="run the command through the shell as one string")
    if command_tokens is None:
        parser.add_argument("command", nargs=argparse.REMAINDER,
                            help="the command to run")
        args = parser.parse_args(opt_argv)
        command_tokens = args.command
    else:
        args = parser.parse_args(opt_argv)

    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.warmup < 0:
        parser.error("--warmup must be 0 or more")
    if not command_tokens:
        parser.error("no command given (put it after --)")
    return args, command_tokens


def build_command(tokens, shell):
    """Return (display_string, args_for_subprocess_run_kwargs).

    Default: list form, no shell. A single token is shlex-split first,
    so a quoted command string works. --shell: join into one string.
    """
    if shell:
        cmd_str = " ".join(tokens)
        return cmd_str, {"args": cmd_str, "shell": True}
    if len(tokens) == 1:
        parts = shlex.split(tokens[0])
        if not parts:
            raise ValueError("empty command")
        return tokens[0], {"args": parts, "shell": False}
    return shlex.join(tokens), {"args": list(tokens), "shell": False}


def run_once(run_kwargs):
    """Run the command once. Return (elapsed_seconds, exit_code).

    The command's stdout and stderr are discarded so they cannot
    interleave into the report. A command that cannot be started at
    all (for example, not found) is reported with exit code 127.
    """
    start = time.perf_counter()
    try:
        result = subprocess.run(
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            **run_kwargs,
        )
        exit_code = result.returncode
    except OSError:
        exit_code = 127
    elapsed = time.perf_counter() - start
    return elapsed, exit_code


def fmt(seconds):
    return f"{seconds:.3f}"


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    args, tokens = parse_args(argv)
    try:
        display, run_kwargs = build_command(tokens, args.shell)
    except ValueError:
        print("error: empty command", file=sys.stderr)
        return 2

    # Warmup runs: timed by run_once but discarded, excluded from stats.
    for _ in range(args.warmup):
        run_once(run_kwargs)

    rows = []  # (run_number, elapsed, exit_code)
    for i in range(1, args.runs + 1):
        elapsed, exit_code = run_once(run_kwargs)
        rows.append((i, elapsed, exit_code))

    ok_times = [elapsed for _, elapsed, code in rows if code == 0]
    failures = sum(1 for _, _, code in rows if code != 0)

    print(f"BenchPress: {display}")
    if args.warmup:
        print(f"Warmup runs: {args.warmup} (excluded from stats)")
    print()
    print(f"{'Run':>4}  {'Time (s)':>9}  Status")
    for run_no, elapsed, code in rows:
        if code == 0:
            print(f"{run_no:>4}  {fmt(elapsed):>9}  ok")
        else:
            print(f"{run_no:>4}  {fmt(elapsed):>9}  FAIL (exit {code})")
    print()
    print("Summary:")
    print(f"  runs ok: {len(ok_times)}")
    print(f"  failures: {failures}")
    if ok_times:
        print(f"  median: {fmt(statistics.median(ok_times))} s")
        print(f"  mean: {fmt(statistics.fmean(ok_times))} s")
        print(f"  min: {fmt(min(ok_times))} s")
        print(f"  max: {fmt(max(ok_times))} s")
        print(f"  spread (max-min): {fmt(max(ok_times) - min(ok_times))} s")
    else:
        print("  median: n/a")
        print("  mean: n/a")
        print("  min: n/a")
        print("  max: n/a")
        print("  spread (max-min): n/a")
        print("All runs failed. No timing statistics.")

    if args.csv:
        try:
            with open(args.csv, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["run", "seconds", "exit_code"])
                for run_no, elapsed, code in rows:
                    writer.writerow([run_no, fmt(elapsed), code])
        except OSError as exc:
            print(f"error: could not write csv file: {exc}", file=sys.stderr)
            return 2

    if not ok_times:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
