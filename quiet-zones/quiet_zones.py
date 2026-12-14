#!/usr/bin/env python3
"""QuietZones: report the spans of one media file that sit far
under the file's own peak: the buried passages.

The per-frame measure below (probe_duration, parse_frames,
measure_frames, and the fmt/error helpers they depend on) is copied
verbatim from PeakHunt (batch42/peak-hunt/peak_hunt.py): ffmpeg's
astats filter with reset=1 reports every decoded audio frame's own
peak level in dBFS, paired with the frame timestamp. A peak of -inf
is digital silence.

On top of that series the analysis is:

- Overall peak P = max frame peak. Threshold T = P - depth, where
  depth comes from --depth (default 20 dB). A frame is quiet when
  its peak is <= T; -inf frames are quiet, so true silence
  qualifies.
- A run is a maximal span of consecutive quiet frames. A run's
  start is its first frame's timestamp; its end is its last
  frame's timestamp plus one frame step (the measured median
  frame step from measured_resolution), so lengths are real
  durations.
- Runs separated by a gap of less than --merge-gap seconds (gap =
  next run start - previous run end, default 1.0) join into one
  zone.
- A zone is reported when its length (end - start) is at least
  --min-duration seconds (default 2.0).
- Guard: if every frame is quiet (possible only when the file is
  digital silence throughout, peak -inf), zero zones are reported
  and a note states that a zone must be bounded by louder
  material; the tool never reports one file-long zone.
- Per zone: start, end, length, the average level (arithmetic
  mean of the zone's finite frame peaks, or -inf when the zone
  has no finite frame peaks), and the lowest level (min frame
  peak in the zone). The report also prints the total zoned
  seconds and their percent of the probed duration.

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

def find_zones(frames, threshold, step, merge_gap):
    """Group quiet frames into zones (before the min duration cut).

    A frame is quiet when its peak is at or below the threshold;
    -inf peaks are quiet. A run is a maximal span of consecutive
    quiet frames; its end is its last frame's timestamp plus one
    frame step. Runs separated by a gap of less than merge_gap
    seconds (gap = next run start - previous run end) join into
    one zone. Each zone is (start, end, peaks), with peaks the
    frame peaks inside the zone.
    """
    runs = []
    current = None
    for timestamp, peak in frames:
        if peak <= threshold:
            if current is None:
                current = [timestamp, timestamp, [peak]]
            else:
                current[1] = timestamp
                current[2].append(peak)
        else:
            if current is not None:
                runs.append(current)
                current = None
    if current is not None:
        runs.append(current)

    zones = []
    for start, last, peaks in runs:
        end = last + step
        if zones and start - zones[-1][1] < merge_gap:
            zones[-1][1] = end
            zones[-1][2].extend(peaks)
        else:
            zones.append([start, end, list(peaks)])
    return [(start, end, peaks) for start, end, peaks in zones]


def zone_stats(peaks):
    """Return (average, lowest) for one zone's frame peaks.

    The average is the arithmetic mean of the zone's finite frame
    peaks, or -inf when the zone has no finite frame peaks. The
    lowest is the minimum frame peak in the zone.
    """
    finite = [peak for peak in peaks if math.isfinite(peak)]
    if finite:
        average = sum(finite) / len(finite)
    else:
        average = float("-inf")
    return average, min(peaks)


def main(argv=None):
    parser = CleanArgumentParser(
        prog="quiet_zones.py",
        description="List the spans of one media file that sit far "
                    "below the file's own peak, from per-frame "
                    "ffmpeg astats peaks.",
    )
    parser.add_argument("media", help="one media file to measure")
    parser.add_argument("--depth", type=float, default=20.0,
                        help="depth in dB below the file peak "
                             "(default 20.0); a frame is quiet when "
                             "its peak is at or below the file peak "
                             "minus this depth")
    parser.add_argument("--min-duration", type=float, default=2.0,
                        dest="min_duration",
                        help="minimum zone length in seconds "
                             "(default 2.0); shorter zones are not "
                             "reported")
    parser.add_argument("--merge-gap", type=float, default=1.0,
                        dest="merge_gap",
                        help="merge gap in seconds (default 1.0); "
                             "quiet runs separated by a gap of less "
                             "than this join into one zone")
    args = parser.parse_args(argv)

    if not math.isfinite(args.depth) or args.depth <= 0:
        fail_usage("depth must be a finite number above 0 dB")
    if not math.isfinite(args.min_duration) or args.min_duration < 0:
        fail_usage("min-duration must be a finite number at or "
                   "above 0 seconds")
    if not math.isfinite(args.merge_gap) or args.merge_gap < 0:
        fail_usage("merge-gap must be a finite number at or "
                   "above 0 seconds")
    if not os.path.isfile(args.media):
        fail_analysis("file not found: %s" % args.media)

    name = os.path.basename(args.media)
    duration, reason = probe_duration(args.media)
    if duration is None:
        fail_analysis("could not probe %s: %s" % (name, reason))

    frames, reason = measure_frames(args.media)
    if frames is None:
        fail_analysis("could not measure %s: %s" % (name, reason))

    step = measured_resolution(frames)
    peak = max(frame_peak for _, frame_peak in frames)
    threshold = peak - args.depth
    all_quiet = all(frame_peak <= threshold
                    for _, frame_peak in frames)
    if all_quiet:
        zones = []
    else:
        zones = [
            zone for zone in find_zones(
                frames, threshold, step, args.merge_gap)
            if zone[1] - zone[0] + 1e-9 >= args.min_duration
        ]
    total = sum(end - start for start, end, _ in zones)
    percent = total / duration * 100.0 if duration > 0 else 0.0

    out = []
    out.append("QuietZones report")
    out.append("File: %s" % name)
    out.append("Duration: %s seconds" % fmt_plain(duration))
    out.append("Peak: %s dBFS" % fmt_peak(peak))
    out.append("Depth: %s dB below the file peak"
               % fmt_param(args.depth))
    out.append("Threshold: %s dBFS" % fmt_peak(threshold))
    out.append("Min duration: %s seconds"
               % fmt_param(args.min_duration))
    out.append("Merge gap: %s seconds" % fmt_param(args.merge_gap))
    out.append("Method: threshold T = file peak P minus depth; a "
               "frame is quiet when its peak is at or below T; a "
               "zone is a maximal run of quiet frames ending one "
               "frame step after its last frame, with runs split "
               "by a gap under the merge gap joined into one zone, "
               "kept when its length reaches the min duration")
    out.append("Measure: ffmpeg astats per-frame peak "
               "(ffmpeg -i <file> -af astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.Peak_level "
               "-f null -); with reset=1 each decoded audio frame "
               "reports its own peak in dBFS")
    out.append("Frame step: %s seconds (median step between "
               "consecutive frame timestamps); a run ends one "
               "frame step after its last quiet frame"
               % fmt_time(step))
    out.append("Note: true digital silence (-inf) counts as quiet, "
               "so silent spans qualify; SilenceMap, the sibling "
               "tool, flags silence with ffmpeg silencedetect at "
               "an absolute -45 dB threshold, while QuietZones "
               "sets its threshold relative to this file's own "
               "peak")
    out.append("")
    out.append("Zones: %d" % len(zones))
    if zones:
        for index, (start, end, peaks) in enumerate(zones, start=1):
            average, lowest = zone_stats(peaks)
            out.append("%d: %s to %s s, length %s s, average level "
                       "%s dBFS, lowest level %s dBFS" % (
                           index, fmt_time(start), fmt_time(end),
                           fmt_time(end - start), fmt_peak(average),
                           fmt_peak(lowest)))
    else:
        out.append("No zones: no span of at least %s seconds stays "
                   "at or below the threshold."
                   % fmt_param(args.min_duration))
    if all_quiet:
        out.append("Guard: every frame in this file is quiet (the "
                   "file is digital silence throughout); a zone "
                   "must be bounded by louder material, so no "
                   "file-long zone is reported.")
    out.append("Total zoned: %s seconds (%s%% of the duration)"
               % (fmt_time(total), fmt_plain(percent)))
    sys.stdout.write("\n".join(out) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(2)
