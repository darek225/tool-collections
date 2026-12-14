#!/usr/bin/env python3
"""PeakBudget: peak headroom report for a folder of media files.

For each media file in a folder, measures the current peak level in
dBFS with ffmpeg's astats filter and reports the gain reduction needed
to bring that peak down to a ceiling (default -1.0 dBFS). For files
over the ceiling it prints, but never runs, the ffmpeg command that
would apply the reduction.

Peak reduction is a ceiling fix, not loudness normalization: it turns
the whole file down by one fixed gain so the loudest sample fits under
the ceiling. It does not change the loudness balance inside the file.

The tool measures and reports only. It never writes or modifies any
media file. Standard library only, plus ffmpeg and ffprobe subprocess
calls.

The peak measurement functions below (probe_duration, parse_frames,
measure_frames, and their helpers) are copied verbatim from PeakHunt
(peak_hunt.py, batch42).
"""

import argparse
import math
import os
import re
import shutil
import subprocess
import sys

FFMPEG_TIMEOUT_SECONDS = 300

PTS_TIME_RE = re.compile(r"pts_time:(-?\d+(?:\.\d+)?)")
PEAK_RE = re.compile(
    r"lavfi\.astats\.Overall\.Peak_level=(-inf|inf|-?\d+(?:\.\d+)?)")

MEDIA_EXTENSIONS = {
    ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".oga", ".opus",
    ".aif", ".aiff", ".mp4", ".m4v", ".mov", ".mkv", ".webm",
}


class CleanArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that fails with one clean 'error:' line and exit 2."""

    def error(self, message):
        sys.stderr.write("error: %s\n" % message)
        raise SystemExit(2)


def fail_usage(message):
    sys.stderr.write("error: %s\n" % message)
    raise SystemExit(2)


def fail_analysis(message):
    sys.stderr.write("error: %s\n" % message)
    raise SystemExit(1)


def fmt_plain(value):
    rounded = round(value, 1)
    if rounded == 0:
        rounded = 0.0
    return "%.1f" % rounded


def fmt_param(value):
    """Format a CLI parameter compactly: -1.0 stays -1.0, 0.25 stays 0.25."""
    if value == int(value):
        return "%.1f" % value
    text = "%.3f" % value
    return text.rstrip("0").rstrip(".")


def fmt_peak(value):
    """Format a peak in dBFS to 1 decimal; -inf prints as -inf."""
    if math.isinf(value):
        return "-inf" if value < 0 else "inf"
    return fmt_plain(value)


def last_error_line(stderr_text):
    """Pick a short failure reason from ffmpeg's stderr."""
    lines = [line.strip() for line in stderr_text.splitlines() if line.strip()]
    for line in reversed(lines):
        if "error" in line.lower() or "invalid" in line.lower():
            return line[:160]
    if lines:
        return lines[-1][:160]
    return "ffmpeg produced no output"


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
            timeout=FFMPEG_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return None, "ffprobe not found on PATH"
    except subprocess.TimeoutExpired:
        return None, "ffprobe timed out after %d seconds" % FFMPEG_TIMEOUT_SECONDS
    except OSError as exc:
        return None, "could not run ffprobe: %s" % exc
    if proc.returncode != 0:
        return None, last_error_line(proc.stderr or "")
    text = (proc.stdout or "").strip()
    try:
        duration = float(text.splitlines()[0].strip())
    except (ValueError, IndexError):
        return None, "no duration in ffprobe output"
    if duration <= 0:
        return None, "ffprobe reported a non-positive duration"
    return duration, None


def parse_frames(stderr_text):
    """Parse (timestamp, peak_dbfs) pairs from ametadata print output.

    ametadata prints a frame header line carrying pts_time, followed by
    the lavfi.astats.Overall.Peak_level line for that frame. A peak of
    -inf (digital silence) is kept as float('-inf').
    """
    frames = []
    pending_time = None
    for line in stderr_text.splitlines():
        time_match = PTS_TIME_RE.search(line)
        if time_match:
            pending_time = float(time_match.group(1))
            continue
        peak_match = PEAK_RE.search(line)
        if peak_match and pending_time is not None:
            frames.append((pending_time, float(peak_match.group(1))))
            pending_time = None
    return frames


def measure_frames(path):
    """Return (frames, None) or (None, reason) from one ffmpeg astats run."""
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-vn",
        "-af", "astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.Peak_level",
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
        return None, last_error_line(stderr_text)
    frames = parse_frames(stderr_text)
    if not frames:
        return None, "no audio frames in ffmpeg output"
    return frames, None


def fixed_name(name):
    """Output filename a fix command would write: <stem>-fixed<ext>."""
    stem, ext = os.path.splitext(name)
    return "%s-fixed%s" % (stem, ext)


def main(argv=None):
    parser = CleanArgumentParser(
        prog="peak_budget.py",
        description="Report, for each media file in a folder, the peak "
                    "level and the gain reduction needed to reach a "
                    "peak ceiling. Measure only; nothing is modified.",
    )
    parser.add_argument("folder", help="folder of media files to measure")
    parser.add_argument("--ceiling", type=float, default=-1.0,
                        help="peak ceiling in dBFS (default -1.0)")
    args = parser.parse_args(argv)

    if not math.isfinite(args.ceiling) or args.ceiling > 0:
        fail_usage("ceiling must be a finite number at or below 0 dBFS")
    if shutil.which("ffmpeg") is None:
        fail_analysis("ffmpeg not found on PATH")
    if shutil.which("ffprobe") is None:
        fail_analysis("ffprobe not found on PATH")
    if not os.path.isdir(args.folder):
        fail_analysis("folder not found: %s" % args.folder)

    names = []
    for name in sorted(os.listdir(args.folder)):
        path = os.path.join(args.folder, name)
        if not os.path.isfile(path):
            continue
        if os.path.splitext(name)[1].lower() in MEDIA_EXTENSIONS:
            names.append(name)
    if not names:
        fail_analysis("no media files found in folder: %s" % args.folder)

    rows = []
    failed = []
    for name in names:
        path = os.path.join(args.folder, name)
        duration, reason = probe_duration(path)
        if duration is None:
            failed.append((name, reason))
            continue
        frames, reason = measure_frames(path)
        if frames is None:
            failed.append((name, reason))
            continue
        peak = max(frame_peak for _, frame_peak in frames)
        if math.isinf(peak):
            reduction = 0.0
        else:
            reduction = peak - args.ceiling
            if reduction <= 0:
                reduction = 0.0
        rows.append((name, path, peak, reduction))

    rows.sort(key=lambda row: (-row[3], row[0]))
    over = [row for row in rows if row[3] > 0]

    out = []
    out.append("PeakBudget report")
    out.append("Folder: %s" % args.folder)
    out.append("Ceiling: %s dBFS" % fmt_param(args.ceiling))
    out.append("Files measured: %d" % len(rows))
    out.append("Files over ceiling: %d" % len(over))
    out.append("Peak reduction is a ceiling fix, not loudness "
               "normalization: each over-ceiling file would be turned "
               "down by one fixed gain so its peak fits the ceiling.")
    out.append("Measure only: no files are written or modified. Fix "
               "commands below are printed, never run.")
    out.append("")
    if rows:
        for name, path, peak, reduction in rows:
            out.append("%s: peak %s dBFS, reduction %s dB" % (
                name, fmt_peak(peak), fmt_plain(reduction)))
            if reduction > 0:
                out.append('  ffmpeg -i "%s" -af volume=-%sdB "%s"' % (
                    path, fmt_plain(reduction),
                    os.path.join(args.folder, fixed_name(name))))
    else:
        out.append("No files could be measured.")
    if failed:
        out.append("")
        out.append("FAILED")
        for name, reason in failed:
            out.append("%s: %s" % (name, reason))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
