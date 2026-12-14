#!/usr/bin/env python3
"""FadeAudit: estimate head and tail fade durations in one media file.

The per-frame measure below (probe_duration, parse_frames,
measure_frames, and the fmt/error helpers they depend on) is copied
verbatim from PeakHunt (batch42/peak-hunt/peak_hunt.py): ffmpeg's
astats filter with reset=1 reports every decoded audio frame's own
peak level in dBFS, paired with the frame timestamp. A peak of -inf
is digital silence.

On top of that series the analysis is:

- Windows: head = first W seconds, tail = last W seconds, where W is
  --window (default 3). Floor F is --floor (default -60 dB). The
  near-peak band is within 1 dB of the window reference level.
- Head reference level H = max peak over the head window. Fade-in
  start = timestamp of the first frame in the head window with level
  > F (0.0 if the first frame is already > F). Fade-in end =
  timestamp of the first frame at or after start with level
  >= H - 1 dB. Estimated fade-in duration = end - start.
- Tail reference level T = max peak over the tail window. Fade-out
  start = timestamp of the LAST frame in the tail window with level
  >= T - 1 dB. Fade-out end = timestamp of the last frame in the
  tail window with level > F. Estimated fade-out duration =
  end - start.
- Flags: NO FADE IN when the estimated fade-in duration is at or
  under one frame step (the measured frame spacing, the median step
  between consecutive frame timestamps); NO FADE OUT likewise for
  the fade-out; CLIPPED TAIL when the final frame of the file is
  >= T - 1 dB (the level is still hot at the end). A file that
  starts hot reports a 0.0 head fade, never a guessed curve.

The tool measures and reports only. It never modifies any media
file. Standard library only, plus ffmpeg and ffprobe subprocess
calls.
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

BUCKET_SECONDS = 0.25
NEAR_PEAK_DB = 1.0
FALLBACK_STEP_SECONDS = 0.05


def window_frames(frames, window, from_tail):
    """Frames in the head (first window seconds) or tail window."""
    if from_tail:
        edge = frames[-1][0] - window
        return [frame for frame in frames if frame[0] > edge]
    edge = frames[0][0] + window
    return [frame for frame in frames if frame[0] < edge]


def analyze_head(frames, head, floor_level):
    """Return (reference, start, end, duration) for the head fade-in."""
    reference = max(peak for _, peak in head)
    above = [t for t, peak in head if peak > floor_level]
    if not above:
        stamp = head[-1][0]
        return reference, stamp, stamp, 0.0
    if head[0][1] > floor_level:
        start = 0.0
    else:
        start = above[0]
    end = None
    for timestamp, peak in frames:
        if timestamp >= start and peak >= reference - NEAR_PEAK_DB:
            end = timestamp
            break
    if end is None:
        end = start
    return reference, start, end, end - start


def analyze_tail(tail, floor_level):
    """Return (reference, start, end, duration) for the tail fade-out."""
    reference = max(peak for _, peak in tail)
    hot = [t for t, peak in tail if peak >= reference - NEAR_PEAK_DB]
    above = [t for t, peak in tail if peak > floor_level]
    if not hot or not above:
        stamp = tail[0][0]
        return reference, stamp, stamp, 0.0
    start = hot[-1]
    end = above[-1]
    return reference, start, end, end - start


def bucket_lines(frames, origin, window):
    """Bucketed trajectory: one line per 0.25 s bucket, max peak."""
    count = int(math.ceil(window / BUCKET_SECONDS))
    buckets = [None] * count
    for timestamp, peak in frames:
        index = int((timestamp - origin) / BUCKET_SECONDS)
        if 0 <= index < count:
            if buckets[index] is None or peak > buckets[index]:
                buckets[index] = peak
        elif index >= count and buckets:
            if buckets[-1] is None or peak > buckets[-1]:
                buckets[-1] = peak
    lines = []
    for index, peak in enumerate(buckets):
        stamp = origin + index * BUCKET_SECONDS
        level = float("-inf") if peak is None else peak
        lines.append("%s s: %s dBFS" % (fmt_time(stamp), fmt_peak(level)))
    return lines


def main(argv=None):
    parser = CleanArgumentParser(
        prog="fade_audit.py",
        description="Estimate the head fade-in and tail fade-out "
                    "durations of one media file from per-frame "
                    "ffmpeg astats peaks.",
    )
    parser.add_argument("media", help="one media file to measure")
    parser.add_argument("--window", type=float, default=3.0,
                        help="head and tail window length in seconds "
                             "(default 3.0)")
    parser.add_argument("--floor", type=float, default=-60.0,
                        help="silence floor in dBFS (default -60.0); "
                             "a frame counts as audible when its peak "
                             "is above this level")
    args = parser.parse_args(argv)

    if not math.isfinite(args.window) or args.window <= 0:
        fail_usage("window must be a finite number above 0 seconds")
    if not math.isfinite(args.floor) or args.floor > 0:
        fail_usage("floor must be a finite number at or below 0 dBFS")
    if not os.path.isfile(args.media):
        fail_usage("file not found: %s" % args.media)

    name = os.path.basename(args.media)
    duration, reason = probe_duration(args.media)
    if duration is None:
        fail_usage("could not probe %s: %s" % (name, reason))
    if args.window > duration:
        fail_usage("window %s seconds is longer than the file "
                   "duration %s seconds" % (
                       fmt_param(args.window), fmt_plain(duration)))

    frames, reason = measure_frames(args.media)
    if frames is None:
        fail_usage("could not measure %s: %s" % (name, reason))

    step = measured_resolution(frames)
    if step <= 0:
        step = FALLBACK_STEP_SECONDS

    head = window_frames(frames, args.window, from_tail=False)
    tail = window_frames(frames, args.window, from_tail=True)
    h_ref, in_start, in_end, in_dur = analyze_head(
        frames, head, args.floor)
    t_ref, out_start, out_end, out_dur = analyze_tail(tail, args.floor)

    flags = []
    if in_dur <= step:
        flags.append("NO FADE IN")
    if out_dur <= step:
        flags.append("NO FADE OUT")
    if frames[-1][1] >= t_ref - NEAR_PEAK_DB:
        flags.append("CLIPPED TAIL")

    out = []
    out.append("FadeAudit report")
    out.append("File: %s" % name)
    out.append("Duration: %s seconds" % fmt_plain(duration))
    out.append("Window: %s seconds" % fmt_param(args.window))
    out.append("Floor: %s dBFS" % fmt_param(args.floor))
    out.append("Method: head = first window seconds, tail = last "
               "window seconds; each window reference level is its "
               "max frame peak; a fade runs from the first frame "
               "above the floor (head) or the last frame above the "
               "floor (tail) to the near-peak band within 1 dB of "
               "the reference level")
    out.append("Measure: ffmpeg astats per-frame peak "
               "(ffmpeg -i <file> -af astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.Peak_level "
               "-f null -); with reset=1 each decoded audio frame "
               "reports its own peak in dBFS")
    out.append("Frame step: %s seconds (median step between "
               "consecutive frame timestamps); a fade at or under "
               "one frame step counts as no fade" % fmt_time(step))
    out.append("")
    out.append("Head reference level: %s dBFS" % fmt_peak(h_ref))
    out.append("Fade in: start %s s, end %s s, estimated duration "
               "%s s" % (fmt_time(in_start), fmt_time(in_end),
                         fmt_time(in_dur)))
    out.append("Tail reference level: %s dBFS" % fmt_peak(t_ref))
    out.append("Fade out: start %s s, end %s s, estimated duration "
               "%s s" % (fmt_time(out_start), fmt_time(out_end),
                         fmt_time(out_dur)))
    out.append("Flags: %s" % (", ".join(flags) if flags else "none"))
    out.append("")
    out.append("Head trajectory (0.25 s buckets, max frame peak per "
               "bucket, -inf is digital silence):")
    out.extend(bucket_lines(head, frames[0][0], args.window))
    out.append("")
    out.append("Tail trajectory (0.25 s buckets, max frame peak per "
               "bucket, -inf is digital silence):")
    out.extend(bucket_lines(
        tail, frames[-1][0] - args.window, args.window))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
