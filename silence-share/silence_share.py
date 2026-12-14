#!/usr/bin/env python3
"""SilenceShare: measure how much of each media file is silence.

For each file this gets the duration from ffprobe and the silence spans
from ffmpeg's silencedetect filter:

    ffmpeg -i <file> -af silencedetect=noise=<N>dB:d=<D> -f null -

and parses silence_start / silence_end / silence_duration lines from
ffmpeg's stderr. A silence_start with no matching silence_end by the end
of the stream is closed at the file duration reported by ffprobe.

The tool measures and reports only. It never modifies any media file.
Standard library only, plus ffmpeg/ffprobe subprocess calls.
"""

import argparse
import os
import re
import subprocess
import sys

FFPROBE_TIMEOUT_SECONDS = 60
FFMPEG_TIMEOUT_SECONDS = 120

SILENCE_START_RE = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
SILENCE_END_RE = re.compile(
    r"silence_end:\s*(-?\d+(?:\.\d+)?)"
    r"(?:\s*\|\s*silence_duration:\s*(-?\d+(?:\.\d+)?))?")


class CleanArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that fails with one clean 'error:' line and exit 2."""

    def error(self, message):
        sys.stderr.write("error: %s\n" % message)
        raise SystemExit(2)


def fail(message):
    sys.stderr.write("error: %s\n" % message)
    raise SystemExit(2)


def fmt_plain(value):
    """One decimal, avoiding '-0.0'."""
    rounded = round(value, 1)
    if rounded == 0:
        rounded = 0.0
    return "%.1f" % rounded


def fmt_number(value):
    """Integer values without a decimal point, others trimmed."""
    if value == int(value):
        return str(int(value))
    return ("%f" % value).rstrip("0").rstrip(".")


def last_error_line(stderr_text):
    """Pick a short failure reason from a tool's stderr."""
    lines = [line.strip() for line in stderr_text.splitlines() if line.strip()]
    for line in reversed(lines):
        if "error" in line.lower() or "invalid" in line.lower():
            return line[:160]
    if lines:
        return lines[-1][:160]
    return "no output from tool"


def probe_duration(path):
    """Return (duration_seconds, None) or (None, reason)."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=FFPROBE_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return None, "ffprobe not found on PATH"
    except subprocess.TimeoutExpired:
        return None, "ffprobe timed out after %d seconds" % FFPROBE_TIMEOUT_SECONDS
    except OSError as exc:
        return None, "could not run ffprobe: %s" % exc

    stderr_text = proc.stderr or ""
    if proc.returncode != 0:
        return None, "ffprobe error: %s" % last_error_line(stderr_text)
    text = (proc.stdout or "").strip()
    try:
        duration = float(text.splitlines()[0].strip())
    except (ValueError, IndexError):
        return None, "ffprobe error: no duration in ffprobe output"
    if duration < 0:
        return None, "ffprobe error: negative duration in ffprobe output"
    return duration, None


def parse_silence_spans(stderr_text, duration):
    """Parse silencedetect output into a list of (start, length) spans.

    A silence_start with no matching silence_end by end of stream is
    closed at the file duration.
    """
    spans = []
    open_start = None
    for line in stderr_text.splitlines():
        start_match = SILENCE_START_RE.search(line)
        if start_match:
            try:
                open_start = float(start_match.group(1))
            except ValueError:
                open_start = None
            continue
        end_match = SILENCE_END_RE.search(line)
        if end_match and open_start is not None:
            try:
                end = float(end_match.group(1))
            except ValueError:
                end = None
            length = None
            if end_match.group(2):
                try:
                    length = float(end_match.group(2))
                except ValueError:
                    length = None
            if length is None and end is not None:
                length = end - open_start
            if length is not None and length > 0:
                spans.append((open_start, length))
            open_start = None
    if open_start is not None and duration > open_start:
        spans.append((open_start, duration - open_start))
    return spans


def detect_silence(path, noise_db, min_silence, duration):
    """Return (spans, None) on success or (None, reason) on failure."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-af", "silencedetect=noise=%sdB:d=%s" % (
            fmt_number(noise_db), fmt_number(min_silence)),
        "-f", "null", "-",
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
        return None, "ffmpeg error: %s" % last_error_line(stderr_text)
    return parse_silence_spans(stderr_text, duration), None


def measure_file(path, noise_db, min_silence):
    """Return ((duration, total_silence, longest_span), None) or
    (None, reason). longest_span is (start, length) or None."""
    duration, reason = probe_duration(path)
    if duration is None:
        return None, reason
    spans, reason = detect_silence(path, noise_db, min_silence, duration)
    if spans is None:
        return None, reason
    total = sum(length for _, length in spans)
    longest = None
    for span in spans:
        if longest is None or span[1] > longest[1]:
            longest = span
    return (duration, total, longest), None


def collect_files(paths):
    """Expand paths into a file list, preserving input order.

    A folder expands non-recursively to the files inside it, sorted by
    name. Files given directly are included as given.
    """
    files = []
    for raw in paths:
        if os.path.isdir(raw):
            for entry in sorted(os.listdir(raw)):
                full = os.path.join(raw, entry)
                if os.path.isfile(full):
                    files.append(full)
        elif os.path.isfile(raw):
            files.append(raw)
        else:
            fail("path not found: %s" % raw)
    return files


def main(argv=None):
    parser = CleanArgumentParser(
        prog="silence_share.py",
        description="Measure the share of each media file that is "
                    "silence, using ffprobe duration and ffmpeg "
                    "silencedetect.",
    )
    parser.add_argument("paths", nargs="+",
                        help="media files or folders to analyze")
    parser.add_argument("--noise-db", type=float, default=-45.0,
                        help="silence threshold in dB (default -45)")
    parser.add_argument("--min-silence", type=float, default=2.0,
                        help="minimum silence length in seconds "
                             "(default 2.0)")
    args = parser.parse_args(argv)

    if args.min_silence <= 0:
        fail("min-silence must be greater than 0")

    files = collect_files(args.paths)
    if not files:
        fail("no analyzable files found in the given paths")

    analyzed = []  # (name, duration, total_silence, percent, longest)
    failed = []    # (name, reason)
    for path in files:
        name = os.path.basename(path)
        result, reason = measure_file(path, args.noise_db, args.min_silence)
        if result is None:
            failed.append((name, reason))
        else:
            duration, total, longest = result
            percent = (total / duration * 100.0) if duration > 0 else 0.0
            analyzed.append((name, duration, total, percent, longest))

    out = []
    out.append("SilenceShare report")
    out.append("Settings: silence is below %s dB for at least %s s "
               "(silencedetect noise=%sdB, d=%s)" % (
                   fmt_number(args.noise_db), fmt_plain(args.min_silence),
                   fmt_number(args.noise_db), fmt_plain(args.min_silence)))
    out.append("Durations from ffprobe; silence spans from ffmpeg "
               "silencedetect.")
    for name, duration, total, percent, longest in analyzed:
        line = "%s: duration %ss, silence %ss (%s%%)" % (
            name, fmt_plain(duration), fmt_plain(total), fmt_plain(percent))
        if longest is None:
            line += ", longest stretch none"
        else:
            line += ", longest stretch %ss starting at %ss" % (
                fmt_plain(longest[1]), fmt_plain(longest[0]))
        out.append(line)
    if failed:
        out.append("FAILED:")
        for name, reason in failed:
            out.append("%s: %s" % (name, reason))
    out.append("Analyzed %d files, %d failed." % (len(analyzed), len(failed)))

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
