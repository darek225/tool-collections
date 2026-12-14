# SilenceShare

SilenceShare measures how much of each media file is silence: total
silent seconds, the silent share as a percent of the duration, and the
single longest silent stretch. It is built for spotting dead air in
episodes before they ship. It measures and reports only: it never
modifies any media file.

## Requirements

- Python 3 (standard library only)
- ffmpeg and ffprobe on PATH (developed and verified against
  ffmpeg 8.1.2)

## Measurement method

For each file, SilenceShare gets the duration from ffprobe:

    ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 <file>

and the silence spans from ffmpeg's silencedetect filter:

    ffmpeg -i <file> -af silencedetect=noise=<N>dB:d=<D> -f null -

It parses ffmpeg's stderr for silence_start, silence_end, and
silence_duration lines. Each silence_end closes the open span; the
span length is the reported silence_duration (or silence_end minus
silence_start when no duration is printed). If a silence_start has no
matching silence_end by the end of the stream, the span is closed at
the file duration from ffprobe. Total silence is the sum of all span
lengths, the percent is total silence divided by duration, and the
longest stretch is the longest single span. All numbers come from the
tools' own outputs; nothing is estimated or invented.

If ffprobe fails, ffmpeg fails, or a file cannot be read, the file is
FAILED: it is listed with a short reason taken from the failing tool's
output, it is never counted as silent, and it appears only in the
FAILED section.

## Usage

    python3 silence_share.py [--noise-db -45] [--min-silence 2.0] <path> [<path> ...]

Each path is a media file or a folder. A folder expands
non-recursively to the files inside it, sorted by name. Files are
reported in input order.

Options:

- --noise-db: silence threshold in dB. Audio below this level counts
  as silence. Default -45.
- --min-silence: minimum silence length in seconds. Only stretches at
  least this long are detected. Default 2.0.

## Report

The plain text report on stdout contains:

- A title line, a settings line restating the threshold and minimum
  length (with the exact silencedetect parameters), and a line noting
  that durations come from ffprobe and silence spans from ffmpeg
  silencedetect.
- One line per successfully analyzed file, in input order: file name,
  duration in seconds, total silence in seconds and as a percent of
  the duration, and the longest stretch with its start time. All
  values carry one decimal. A file with no detected silence prints
  "longest stretch none" instead of the stretch details.
- A FAILED section listing each failed file with its reason (the
  section is omitted when nothing failed).
- A footer: "Analyzed <n> files, <m> failed."

## Exit codes

- 0: a report completed, even when some files failed.
- 2: usage errors only (no paths, a path that does not exist, no
  analyzable files at all, bad flag values). Errors print one line
  starting with "error:" to stderr, with no traceback.

## Example

The demo-media folder holds media generated with ffmpeg: ep-tone.wav
(a 10 second 440 Hz tone, no silence), ep-gap.wav (5 seconds of tone,
5 seconds of true silence from anullsrc, 5 seconds of tone),
ep-mostly-silent.wav (3 seconds of tone, then 12 seconds of true
silence), and broken.mp3 (a text file with an .mp3 name). Running the
tool on the folder from this folder with default flags:

    $ python3 silence_share.py demo-media

Actual output (also saved in sample-report.txt):

    SilenceShare report
    Settings: silence is below -45 dB for at least 2.0 s (silencedetect noise=-45dB, d=2.0)
    Durations from ffprobe; silence spans from ffmpeg silencedetect.
    ep-gap.wav: duration 15.0s, silence 5.0s (33.3%), longest stretch 5.0s starting at 5.0s
    ep-mostly-silent.wav: duration 15.0s, silence 12.0s (80.0%), longest stretch 12.0s starting at 3.0s
    ep-tone.wav: duration 10.0s, silence 0.0s (0.0%), longest stretch none
    FAILED:
    broken.mp3: ffprobe error: demo-media/broken.mp3: Invalid data found when processing input
    Analyzed 3 files, 1 failed.

The tone episode has no dead air, the gap episode is one third
silence from a single 5 second hole in the middle, and the mostly
silent episode is 80.0 percent silence. The corrupt file lands in
FAILED with the ffprobe reason and is never counted as silent.

## Smoke test

    python3 smoke_test.py

The smoke test generates its own fixture media with ffmpeg in a temp
dir (it does not rely on demo-media for the numeric assertions) and
checks, with a stated tolerance of 0.35 s on detected silence lengths
and start times: a pure tone file reads 0.0 s and 0.0 percent silence
with no longest stretch; a planted 5.0 s gap is detected with the
right total, start, and length; a mostly silent file (3 s tone plus
12 s silence) reads within 2.0 points of 80.0 percent; a corrupt file
appears in FAILED with a reason and never in the analyzed lines; the
no-paths invocation exits 2 with a clean "error:" line; and a run on
demo-media matches sample-report.txt byte for byte.
