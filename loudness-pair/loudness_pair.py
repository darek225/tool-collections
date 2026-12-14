#!/usr/bin/env python3
"""LoudnessPair: compare integrated loudness between two folders.

Aligns the files in two folders by exact filename (top level only,
regular files) and, for each filename present in both, measures the
integrated loudness in LUFS of each copy with ffmpeg's ebur128 filter
and reports the delta (loudness B minus loudness A, in LU). Files
present in only one folder are listed, and files that cannot be
measured land in a FAILED section with the reason.

The tool measures and reports only. It never modifies any media file.
Standard library only, plus ffmpeg subprocess calls.

The loudness measurement functions below (parse_integrated_loudness,
last_error_line, measure_file, and the fmt helpers) are copied verbatim
from LoudnessCheck (loudness_check.py, batch37), so LoudnessPair and
LoudnessCheck can never disagree about a file's integrated loudness.
The smoke test verifies the copy with an AST parity check.

Exit codes: 0 clean; 1 when any file lands in FAILED or any matched
pair differs by 3.0 LU or more in absolute delta (a finding: the two
copies are far enough apart to be worth a human look); 2 for usage
errors, reported with one clean error line and no traceback.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys

FFMPEG_TIMEOUT_SECONDS = 120

I_VALUE_RE = re.compile(r"\bI:\s*(-?\d+(?:\.\d+)?)\s*LUFS")
SECTION_RE = re.compile(r"Integrated loudness:")

FINDING_DELTA_LU = 3.0


class CleanArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that fails with one clean 'error:' line and exit 2."""

    def error(self, message):
        sys.stderr.write("error: %s\n" % message)
        raise SystemExit(2)


def fail_usage(message):
    sys.stderr.write("error: %s\n" % message)
    raise SystemExit(2)


def fmt_signed(value):
    """Format a float with sign and one decimal, avoiding '-0.0'."""
    rounded = round(value, 1)
    if rounded == 0:
        rounded = 0.0
    return "%+.1f" % rounded


def fmt_plain(value):
    rounded = round(value, 1)
    if rounded == 0:
        rounded = 0.0
    return "%.1f" % rounded


def parse_integrated_loudness(stderr_text):
    """Return the I value (LUFS) from the LAST ebur128 summary, or None."""
    result = None
    for match in SECTION_RE.finditer(stderr_text):
        tail = stderr_text[match.end():match.end() + 400]
        value_match = I_VALUE_RE.search(tail)
        if value_match:
            try:
                result = float(value_match.group(1))
            except ValueError:
                pass
    return result


def last_error_line(stderr_text):
    """Pick a short failure reason from ffmpeg's stderr."""
    lines = [line.strip() for line in stderr_text.splitlines() if line.strip()]
    for line in reversed(lines):
        if "error" in line.lower() or "invalid" in line.lower():
            return line[:160]
    if lines:
        return lines[-1][:160]
    return "ffmpeg produced no output"


def measure_file(path):
    """Return (lufs, None) on success or (None, reason) on failure."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-vn", "-af", "ebur128", "-f", "null", "-",
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=FFMPEG_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return None, "ffmpeg not found on PATH"
    except subprocess.TimeoutExpired:
        return None, "ffmpeg timed out after %d seconds" % FFMPEG_TIMEOUT_SECONDS
    except OSError as exc:
        return None, "could not run ffmpeg: %s" % exc

    stderr_text = proc.stderr or ""
    if proc.returncode != 0:
        return None, last_error_line(stderr_text)
    value = parse_integrated_loudness(stderr_text)
    if value is None:
        return None, "no integrated loudness in ffmpeg output"
    return value, None


def list_files(folder):
    """Sorted names of the regular files at the top level of a folder."""
    names = []
    for name in sorted(os.listdir(folder)):
        if os.path.isfile(os.path.join(folder, name)):
            names.append(name)
    return names


def main(argv=None):
    parser = CleanArgumentParser(
        prog="loudness_pair.py",
        description="Compare integrated loudness between two folders "
                    "of media files, matched by exact filename. "
                    "Measure only; nothing is modified.",
    )
    parser.add_argument("folder_a", help="first folder of media files")
    parser.add_argument("folder_b", help="second folder of media files")
    parser.add_argument("--out", default=None,
                        help="write the report to this file instead of "
                             "standard output")
    args = parser.parse_args(argv)

    if shutil.which("ffmpeg") is None:
        fail_usage("ffmpeg not found on PATH")
    if not os.path.isdir(args.folder_a):
        fail_usage("folder not found: %s" % args.folder_a)
    if not os.path.isdir(args.folder_b):
        fail_usage("folder not found: %s" % args.folder_b)

    names_a = list_files(args.folder_a)
    names_b = list_files(args.folder_b)
    if not names_a and not names_b:
        fail_usage("no files found in either folder")
    set_a = set(names_a)
    set_b = set(names_b)
    matched_names = sorted(set_a & set_b)
    only_a = sorted(set_a - set_b)
    only_b = sorted(set_b - set_a)

    loudness_a = {}
    loudness_b = {}
    failed = []
    for name in names_a:
        value, reason = measure_file(os.path.join(args.folder_a, name))
        if value is None:
            failed.append((name, "A", reason))
        else:
            loudness_a[name] = value
    for name in names_b:
        value, reason = measure_file(os.path.join(args.folder_b, name))
        if value is None:
            failed.append((name, "B", reason))
        else:
            loudness_b[name] = value

    rows = []
    for name in matched_names:
        if name in loudness_a and name in loudness_b:
            value_a = loudness_a[name]
            value_b = loudness_b[name]
            rows.append((name, value_a, value_b, value_b - value_a))

    largest = None
    for row in rows:
        if largest is None or abs(row[3]) > abs(largest[3]):
            largest = row
    findings = [row for row in rows if abs(row[3]) >= FINDING_DELTA_LU]

    out = []
    out.append("LoudnessPair report")
    out.append("Folder A: %s" % args.folder_a)
    out.append("Folder B: %s" % args.folder_b)
    out.append("Matching is by exact filename.")
    out.append("Method: ffmpeg ebur128 integrated loudness "
               "(ffmpeg -nostats -i <file> -vn -af ebur128 -f null -); "
               "the reported value is the integrated loudness I in "
               "LUFS. Measurement code copied verbatim from "
               "LoudnessCheck (batch37).")
    out.append("Measure only: no files are written or modified.")
    out.append("Delta is loudness B minus loudness A, in LU.")
    out.append("Matched pairs: %d" % len(rows))
    out.append("Only in A: %d" % len(only_a))
    out.append("Only in B: %d" % len(only_b))
    out.append("Failed files: %d" % len(failed))
    if largest is not None:
        out.append("Largest absolute delta: %s at %s LU" % (
            largest[0], fmt_signed(largest[3])))
    else:
        out.append("Largest absolute delta: none (no matched pairs "
                   "could be measured)")
    out.append("")
    out.append("MATCHED")
    if rows:
        width = max(len("file"), max(len(row[0]) for row in rows))
        out.append("%-*s  %10s  %10s  %8s" % (
            width, "file", "loudness A", "loudness B", "delta"))
        out.append("%-*s  %10s  %10s  %8s" % (
            width, "", "(LUFS)", "(LUFS)", "(LU)"))
        for name, value_a, value_b, delta in rows:
            out.append("%-*s  %10s  %10s  %8s" % (
                width, name, fmt_plain(value_a), fmt_plain(value_b),
                fmt_signed(delta)))
    else:
        out.append("No matched pairs could be measured.")
    if only_a:
        out.append("")
        out.append("ONLY IN A")
        for name in only_a:
            out.append(name)
    if only_b:
        out.append("")
        out.append("ONLY IN B")
        for name in only_b:
            out.append(name)
    if failed:
        out.append("")
        out.append("FAILED")
        for name, side, reason in failed:
            out.append("%s (folder %s): %s" % (name, side, reason))
    text = "\n".join(out) + "\n"
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            fail_usage("could not write report file: %s" % exc)
    else:
        sys.stdout.write(text)
    return 1 if (failed or findings) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
