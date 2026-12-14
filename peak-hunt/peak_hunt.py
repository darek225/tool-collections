#!/usr/bin/env python3
"""PeakHunt: timestamped loudest moments in one media file.

Runs ffmpeg's astats filter with reset=1 so every decoded audio frame
reports its own peak level in dBFS, pairs each peak with its frame
timestamp, and groups hot frames (peak at or above a threshold) into
moments. Runs of hot frames separated by a gap no larger than the merge
window are reported as one moment.

The tool measures and reports only. It never modifies any media file.
Standard library only, plus ffmpeg and ffprobe subprocess calls.
"""

import argparse
import math
import os
import re
import statistics
import subprocess
import sys

FFMPEG_TIMEOUT_SECONDS = 300

PTS_TIME_RE = re.compile(r"pts_time:(-?\d+(?:\.\d+)?)")
PEAK_RE = re.compile(
    r"lavfi\.astats\.Overall\.Peak_level=(-inf|inf|-?\d+(?:\.\d+)?)")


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


def fmt_time(seconds):
    return "%.3f" % seconds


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


def measured_resolution(frames):
    """Median step in seconds between consecutive frame timestamps."""
    steps = [frames[i + 1][0] - frames[i][0] for i in range(len(frames) - 1)]
    if not steps:
        return 0.0
    return statistics.median(steps)


def find_moments(frames, threshold, merge):
    """Group hot frames into moments.

    A frame is hot when its peak is at or above the threshold; -inf
    peaks are never hot. A moment is a maximal run of hot frames, and
    two runs merge when the gap between the first run's last hot frame
    and the next run's first hot frame is <= merge seconds.
    Each moment is (start, end, peak, peak_time).
    """
    runs = []
    current = None
    for timestamp, peak in frames:
        hot = not math.isinf(peak) and peak >= threshold
        if hot:
            if current is None:
                current = [timestamp, timestamp, peak, timestamp]
            else:
                current[1] = timestamp
                if peak > current[2]:
                    current[2] = peak
                    current[3] = timestamp
        else:
            if current is not None:
                runs.append(current)
                current = None
    if current is not None:
        runs.append(current)

    moments = []
    for run in runs:
        if moments and run[0] - moments[-1][1] <= merge + 1e-9:
            prev = moments[-1]
            prev[1] = run[1]
            if run[2] > prev[2]:
                prev[2] = run[2]
                prev[3] = run[3]
        else:
            moments.append(list(run))
    return [tuple(moment) for moment in moments]


def main(argv=None):
    parser = CleanArgumentParser(
        prog="peak_hunt.py",
        description="List the timestamped loudest moments in one media "
                    "file from per-frame ffmpeg astats peaks.",
    )
    parser.add_argument("media", help="one media file to measure")
    parser.add_argument("--threshold", type=float, default=-1.0,
                        help="hot frame threshold in dBFS (default -1.0); "
                             "a frame is hot when its peak is at or above "
                             "this value")
    parser.add_argument("--merge", type=float, default=0.5,
                        help="merge window in seconds (default 0.5); runs "
                             "of hot frames separated by a gap no larger "
                             "than this are reported as one moment")
    args = parser.parse_args(argv)

    if not math.isfinite(args.threshold) or args.threshold > 0:
        fail_usage("threshold must be a finite number at or below 0 dBFS")
    if not math.isfinite(args.merge) or args.merge < 0:
        fail_usage("merge must be a finite number at or above 0 seconds")
    if not os.path.isfile(args.media):
        fail_analysis("file not found: %s" % args.media)

    name = os.path.basename(args.media)
    duration, reason = probe_duration(args.media)
    if duration is None:
        fail_analysis("could not probe %s: %s" % (name, reason))

    frames, reason = measure_frames(args.media)
    if frames is None:
        fail_analysis("could not measure %s: %s" % (name, reason))

    resolution = measured_resolution(frames)
    loudest_time, loudest_peak = max(frames, key=lambda frame: frame[1])
    moments = find_moments(frames, args.threshold, args.merge)

    out = []
    out.append("PeakHunt report")
    out.append("File: %s" % name)
    out.append("Duration: %s seconds" % fmt_plain(duration))
    out.append("Threshold: %s dBFS" % fmt_param(args.threshold))
    out.append("Merge window: %s seconds" % fmt_param(args.merge))
    out.append("Method: ffmpeg astats per-frame peak "
               "(ffmpeg -i <file> -af astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.Peak_level "
               "-f null -); with reset=1 each decoded audio frame "
               "reports its own peak in dBFS")
    out.append("Resolution: %s seconds (median step between consecutive "
               "frame timestamps)" % fmt_time(resolution))
    out.append("")
    out.append("Loudest: %s dBFS at %s s" % (
        fmt_peak(loudest_peak), fmt_time(loudest_time)))
    out.append("")
    out.append("Moments: %d" % len(moments))
    if moments:
        for index, (start, end, peak, peak_time) in enumerate(
                moments, start=1):
            out.append("%d: %s to %s s, peak %s dBFS at %s s" % (
                index, fmt_time(start), fmt_time(end),
                fmt_peak(peak), fmt_time(peak_time)))
    else:
        out.append("No moments at or above the threshold.")
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
