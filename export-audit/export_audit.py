#!/usr/bin/env python3
"""ExportAudit: check that the media files in a folder share one profile.

Every media file in the folder is probed once with ffprobe (one
subprocess call per file, list form, no shell). The tool builds the
modal profile of the folder (the most common video codec,
resolution, fps, and audio value across the probeable files) and
flags every file that disagrees with it as an outlier. Files ffprobe
cannot read are listed as unprobeable and excluded from the modal
computation.
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys

MEDIA_EXTENSIONS = {".mp3", ".m4a", ".wav", ".flac", ".ogg",
                    ".mp4", ".mkv"}

PROFILE_FIELDS = ("video codec", "resolution", "fps", "audio")

SCOPE_NOTE = (
    "Scope: this audit compares files inside this folder only. "
    "The modal profile comes from the batch itself, so a batch "
    "that is uniformly wrong in the same way passes its own audit."
)

MODAL_RULE = (
    "Modal rule: for each profile field (video codec, resolution, "
    "fps, audio), the modal value is the most common value across "
    "probeable files. Ties are broken by the value of the earliest "
    "file in name order among those tied."
)

DURATION_RULE = (
    "Duration rule: duration is the ffprobe format duration in "
    "whole seconds (rounded half up), reported per file only. "
    "Duration is not part of the modal comparison."
)


def round_half_up(value):
    return int(math.floor(value + 0.5))


def parse_frame_rate(text):
    """Parse an ffprobe frame rate ("30/1", "30000/1001", "30").

    Returns the rate as a float rounded to 2 decimals, or None when
    the text is missing, malformed, or has a zero denominator.
    """
    if not text:
        return None
    text = text.strip()
    try:
        if "/" in text:
            num, den = text.split("/", 1)
            den_f = float(den)
            if den_f == 0:
                return None
            return round(float(num) / den_f, 2)
        return round(float(text), 2)
    except ValueError:
        return None


def format_fps(fps):
    return "%.2f" % fps


def probe_file(path):
    """Probe one file. Return (profile, None) or (None, reason).

    The profile is a dict with keys: video codec, resolution, fps
    (float, 2 decimals), duration (whole seconds), audio (codec
    name or "none").
    """
    if not os.path.isfile(path):
        return None, "file not found"
    cmd = ["ffprobe", "-v", "error",
           "-show_entries",
           "stream=codec_type,codec_name,width,height,"
           "avg_frame_rate,r_frame_rate",
           "-show_entries", "format=duration",
           "-of", "json",
           path]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=60)
    except OSError:
        return None, "ffprobe could not be run"
    except subprocess.TimeoutExpired:
        return None, "ffprobe timed out"
    if proc.returncode != 0:
        return None, "ffprobe could not read the file"
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None, "ffprobe could not read the file"
    streams = data.get("streams") or []
    if not streams:
        return None, "ffprobe found no streams"

    video = None
    audio = None
    for stream in streams:
        if stream.get("codec_type") == "video" and video is None:
            video = stream
        elif stream.get("codec_type") == "audio" and audio is None:
            audio = stream
    if video is None:
        return None, "no video stream found"

    width = video.get("width")
    height = video.get("height")
    if not width or not height:
        return None, "ffprobe could not read a resolution"

    fps = parse_frame_rate(video.get("avg_frame_rate"))
    if fps is None:
        fps = parse_frame_rate(video.get("r_frame_rate"))
    if fps is None:
        return None, "ffprobe could not read a frame rate"

    raw_duration = (data.get("format") or {}).get("duration")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError):
        return None, "ffprobe could not read a duration"
    if duration < 0:
        return None, "ffprobe could not read a duration"

    profile = {
        "video codec": video.get("codec_name") or "unknown",
        "resolution": "%dx%d" % (width, height),
        "fps": fps,
        "duration": round_half_up(duration),
        "audio": (audio.get("codec_name") or "unknown")
                 if audio is not None else "none",
    }
    return profile, None


def collect_from_folder(folder):
    names = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if os.path.isfile(full) and \
                os.path.splitext(name)[1].lower() in MEDIA_EXTENSIONS:
            names.append(name)
    names.sort()
    return [os.path.join(folder, name) for name in names]


def modal_value(probed, field):
    """Most common value of field across probed (name order).

    Ties are broken by the value of the earliest file in name
    order among those tied.
    """
    counts = {}
    for _name, profile in probed:
        value = profile[field]
        counts[value] = counts.get(value, 0) + 1
    best = max(counts.values())
    for _name, profile in probed:
        if counts[profile[field]] == best:
            return profile[field]
    return None  # unreachable when probed is non-empty


def display_value(field, value):
    if field == "fps":
        return format_fps(value)
    return str(value)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="export_audit.py",
        description="Audit the media files in a folder against "
                    "the folder's modal profile, using ffprobe.")
    parser.add_argument(
        "folder",
        help="a folder of media files to audit")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.folder):
        print("error: %s is not a folder" % args.folder,
              file=sys.stderr)
        return 2

    paths = collect_from_folder(args.folder)
    ffprobe_ok = shutil.which("ffprobe") is not None

    probed = []        # (name, profile), name order
    unprobeable = []   # (name, reason), name order
    for path in paths:
        name = os.path.basename(path)
        if not ffprobe_ok:
            unprobeable.append((name, "ffprobe not found on PATH"))
            continue
        profile, reason = probe_file(path)
        if profile is None:
            unprobeable.append((name, reason))
        else:
            probed.append((name, profile))

    lines = []
    lines.append("ExportAudit report")
    lines.append("Folder: %s (%d media files, %d probed, "
                 "%d unprobeable)"
                 % (args.folder, len(paths), len(probed),
                    len(unprobeable)))
    lines.append(SCOPE_NOTE)
    lines.append(MODAL_RULE)
    lines.append(DURATION_RULE)
    lines.append("")
    lines.append("Per-file table:")
    name_width = max([len(name) for name, _ in probed] + [4])
    header = "%3s  %-*s  %-10s  %-10s  %6s  %8s  %s" % (
        "#", name_width, "Name", "Video", "Resolution", "Fps",
        "Duration", "Audio")
    lines.append(header)
    lines.append("%3s  %-*s  %-10s  %-10s  %6s  %8s  %s" % (
        "---", name_width, "-" * 4, "-" * 10, "-" * 10, "-" * 6,
        "-" * 8, "-" * 5))
    for index, (name, profile) in enumerate(probed, 1):
        lines.append("%3d  %-*s  %-10s  %-10s  %6s  %6ds  %s" % (
            index, name_width, name, profile["video codec"],
            profile["resolution"], format_fps(profile["fps"]),
            profile["duration"], profile["audio"]))
    if not probed:
        lines.append("(no probeable files)")

    lines.append("")
    lines.append("MODAL PROFILE:")
    modal = {}
    if probed:
        for field in PROFILE_FIELDS:
            modal[field] = modal_value(probed, field)
            lines.append("- %s: %s"
                         % (field, display_value(field, modal[field])))
    else:
        lines.append("none (no probeable files)")

    lines.append("")
    lines.append("OUTLIERS:")
    outliers = []
    if probed:
        for name, profile in probed:
            diffs = []
            for field in PROFILE_FIELDS:
                if profile[field] != modal[field]:
                    diffs.append("%s: %s vs modal %s" % (
                        field,
                        display_value(field, profile[field]),
                        display_value(field, modal[field])))
            if diffs:
                outliers.append((name, diffs))
    if outliers:
        for name, diffs in outliers:
            lines.append("- %s: %s" % (name, "; ".join(diffs)))
    else:
        lines.append("none (every probeable file matches the "
                     "modal profile)")

    lines.append("")
    lines.append("UNPROBEABLE:")
    if unprobeable:
        for name, reason in unprobeable:
            lines.append("- %s: %s" % (name, reason))
    else:
        lines.append("none")

    print("\n".join(lines))
    if not probed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
