#!/usr/bin/env python3
"""GapFill: invert ffmpeg silencedetect spans into a keep cut list.

Given one media file this gets the duration from ffprobe and the
silence spans from ffmpeg's silencedetect filter:

    ffmpeg -i <file> -af silencedetect=noise=<N>dB:d=<D> -f null -

and parses silence_start / silence_end / silence_duration lines from
ffmpeg's stderr. A silence_start with no matching silence_end by the end
of the stream is closed at the file duration reported by ffprobe.

The silence spans are then inverted: the keep segments are the
non-silent parts of the file, in play order. The report prints the
keep segments and, per segment, an ffmpeg command sketch. The sketches
are printed only and are never run.

With --out, the tool also does the edit for real: it runs ffmpeg once
with an atrim/asetpts chain per keep segment feeding the concat
filter, and writes the concatenated keep segments to the --out file.
The input file is never modified; --out must name a different path.
Without --out the tool is report-only, exactly as before.

The silencedetect invocation, the span parsing, and the duration
probing are copied verbatim from SilenceShare
(batch38/silence-share/silence_share.py) so the two tools can never
disagree about a silence boundary. Standard library only, plus
ffmpeg/ffprobe subprocess calls.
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


def invert_spans(spans, duration):
    """Invert silence spans into keep segments.

    Returns (keeps, total_cut) where keeps is a list of (start, end)
    non-silent segments in play order and total_cut is the total
    clipped, merged silence length in seconds. Silence intervals are
    clipped to [0, duration] and overlapping or touching intervals are
    merged, so total keep plus total cut equals the duration.
    """
    silences = []
    for start, length in spans:
        clipped_start = max(0.0, start)
        clipped_end = min(duration, start + length)
        if clipped_end > clipped_start:
            silences.append((clipped_start, clipped_end))
    silences.sort()
    merged = []
    for start, end in silences:
        if merged and start <= merged[-1][1]:
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    keeps = []
    cursor = 0.0
    for start, end in merged:
        if start > cursor:
            keeps.append((cursor, start))
        if end > cursor:
            cursor = end
    if cursor < duration:
        keeps.append((cursor, duration))
    total_cut = sum(end - start for start, end in merged)
    return keeps, total_cut


def analyze_file(path, noise_db, min_silence):
    """Return ((duration, keeps, total_cut), None) or (None, reason)."""
    duration, reason = probe_duration(path)
    if duration is None:
        return None, reason
    spans, reason = detect_silence(path, noise_db, min_silence, duration)
    if spans is None:
        return None, reason
    keeps, total_cut = invert_spans(spans, duration)
    return (duration, keeps, total_cut), None


def export_keeps(path, keeps, out_path):
    """Write the keep segments, concatenated in play order, to out_path.

    One ffmpeg run: each keep segment is cut with atrim at full float
    precision (not the report's one-decimal rounding) and its
    timestamps are reset with asetpts, then the concat filter joins
    the segments into a single audio stream. Returns None on success
    or a short reason string on failure.
    """
    chains = []
    labels = []
    for index, (start, end) in enumerate(keeps):
        chains.append(
            "[0:a]atrim=start=%.6f:end=%.6f,asetpts=PTS-STARTPTS[k%d]"
            % (start, end, index))
        labels.append("[k%d]" % index)
    chains.append("%sconcat=n=%d:v=0:a=1[out]" % (
        "".join(labels), len(keeps)))
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-y", "-i", path,
        "-filter_complex", ";".join(chains),
        "-map", "[out]", out_path,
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
        return "ffmpeg not found on PATH"
    except subprocess.TimeoutExpired:
        return "ffmpeg timed out after %d seconds" % FFMPEG_TIMEOUT_SECONDS
    except OSError as exc:
        return "could not run ffmpeg: %s" % exc
    if proc.returncode != 0:
        return "ffmpeg error: %s" % last_error_line(proc.stderr or "")
    if not os.path.isfile(out_path):
        return "ffmpeg reported success but %s was not created" % out_path
    return None


def main(argv=None):
    parser = CleanArgumentParser(
        prog="gap_fill.py",
        description="Invert ffmpeg silencedetect silence spans into "
                    "a keep cut list for one media file, using "
                    "ffprobe duration and ffmpeg silencedetect.",
    )
    parser.add_argument("path",
                        help="the one media file to analyze")
    parser.add_argument("--noise-db", type=float, default=-45.0,
                        help="silence threshold in dB (default -45)")
    parser.add_argument("--min-silence", type=float, default=2.0,
                        help="minimum silence length in seconds "
                             "(default 2.0)")
    parser.add_argument("--out", default=None, metavar="PATH",
                        help="also write the edited audio (the keep "
                             "segments concatenated) to PATH via ffmpeg")
    args = parser.parse_args(argv)

    if args.min_silence <= 0:
        fail("min-silence must be greater than 0")
    if not os.path.isfile(args.path):
        fail("path not found: %s" % args.path)
    if args.out is not None and os.path.abspath(args.out) == \
            os.path.abspath(args.path):
        fail("--out must differ from the input file: %s" % args.out)

    path = args.path
    result, reason = analyze_file(path, args.noise_db, args.min_silence)

    out = []
    out.append("GapFill report")
    out.append("File: %s" % path)
    out.append("Settings: silence is below %s dB for at least %s s "
               "(silencedetect noise=%sdB, d=%s)" % (
                   fmt_number(args.noise_db), fmt_plain(args.min_silence),
                   fmt_number(args.noise_db), fmt_plain(args.min_silence)))
    out.append("Durations from ffprobe; silence spans from ffmpeg "
               "silencedetect.")
    if result is None:
        out.append("FAILED: %s: %s" % (os.path.basename(path), reason))
        sys.stdout.write("\n".join(out) + "\n")
        return 0

    duration, keeps, total_cut = result
    total_keep = sum(end - start for start, end in keeps)
    extension = os.path.splitext(path)[1]

    out.append("Duration: %ss" % fmt_plain(duration))
    out.append("Keep segments are the non-silent parts, in play order.")
    out.append("Cut list:")
    if not keeps:
        out.append("Nothing is kept: the whole file is silence.")
    for index, (start, end) in enumerate(keeps, start=1):
        out.append("%d: start %ss, end %ss, length %ss" % (
            index, fmt_plain(start), fmt_plain(end),
            fmt_plain(end - start)))
        out.append("  sketch: ffmpeg -ss %s -to %s -i %s -c copy "
                   "segment-%02d%s" % (
                       fmt_plain(start), fmt_plain(end), path,
                       index, extension))
    out.append("Total keep: %ss" % fmt_plain(total_keep))
    out.append("Total cut (silence): %ss" % fmt_plain(total_cut))
    out.append("Keep plus cut: %ss (duration %ss)" % (
        fmt_plain(total_keep + total_cut), fmt_plain(duration)))

    if args.out is not None:
        if not keeps:
            out.append("Export skipped: nothing is kept, so no output "
                       "file was written.")
        else:
            reason = export_keeps(path, keeps, args.out)
            if reason is not None:
                out.append("Export FAILED: %s: %s" % (args.out, reason))
            else:
                out_duration, _ = probe_duration(args.out)
                if out_duration is not None:
                    out.append("Export: wrote %s (keep segments "
                               "concatenated, duration %ss)" % (
                                   args.out, fmt_plain(out_duration)))
                else:
                    out.append("Export: wrote %s (keep segments "
                               "concatenated)" % args.out)

    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
