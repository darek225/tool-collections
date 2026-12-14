# QuietZones

QuietZones reports the spans of one media file that sit far under
the file's own peak: the buried passages. It measures the peak
level of every decoded audio frame, sets a threshold relative to
the file peak, and lists the zones that stay at or below that
threshold, with each zone's start, end, length, average level, and
lowest level. It measures and reports only: it never modifies any
media file.

## Requirements

- Python 3 (standard library only)
- ffmpeg and ffprobe on PATH (developed and verified against ffmpeg 8.1.2)

## Measurement method

Duration comes from ffprobe (the format duration). Frame peaks come
from one ffmpeg run, using the same measure as PeakHunt
(batch42/peak-hunt), copied verbatim into quiet_zones.py:

    ffmpeg -i <file> -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level -f null -

With reset=1, the astats filter reports each decoded audio frame's
own peak in dBFS, and ametadata prints it next to the frame
timestamp. The tool parses the pts_time and
lavfi.astats.Overall.Peak_level pairs from that output, giving a
series of (timestamp seconds, peak dBFS) frames. A peak of -inf is
digital silence. On a 44.1 kHz WAV the frames hold 4096 samples, a
step of about 0.0929 s; the report header prints the measured frame
step, the median step between consecutive frame timestamps actually
parsed.

## Analysis method

This is the exact method the tool implements; the report header
states it in short form.

- Overall peak P = max frame peak. Threshold T = P - depth, where
  depth comes from --depth (default 20 dB). A frame is quiet when
  its peak is <= T; -inf frames are quiet, so true silence
  qualifies.
- A run is a maximal span of consecutive quiet frames. A run's
  start is its first frame's timestamp; its end is its last
  frame's timestamp plus one frame step (the measured median frame
  step), so lengths are real durations.
- Runs separated by a gap of less than --merge-gap seconds (gap =
  next run start - previous run end, default 1.0) join into one
  zone.
- A zone is reported when its length (end - start) is at least
  --min-duration seconds (default 2.0).
- Guard: if every frame is quiet (possible only when the file is
  digital silence throughout, peak -inf), the tool reports zero
  zones and prints a note that a zone must be bounded by louder
  material; it never reports one file-long zone.
- Per zone the report prints start, end, and length in seconds
  with 3 decimals, the average level (the arithmetic mean of the
  zone's finite frame peaks, 1 decimal; -inf when the zone has no
  finite frame peaks), and the lowest level (the min frame peak
  in the zone). It also prints the total zoned seconds and their
  percent of the probed duration (1 decimal).
- The threshold is relative to the file's own peak. The sibling
  tool SilenceMap flags silence with ffmpeg silencedetect at an
  absolute -45 dB threshold; QuietZones instead asks how far
  under this file's own peak a passage sits, so a passage at
  -40 dBFS counts as buried in a file peaking at -6 dBFS and as
  loud in a file peaking at -50 dBFS.

## Usage

    python3 quiet_zones.py MEDIA [--depth DB] [--min-duration SECONDS] [--merge-gap SECONDS]

One media file only.

Options:

- --depth: depth in dB below the file peak. Default 20.0. Must be
  a finite number above 0.
- --min-duration: minimum zone length in seconds. Default 2.0.
  Must be a finite number at or above 0.
- --merge-gap: quiet runs separated by a gap of less than this
  many seconds join into one zone. Default 1.0. Must be a finite
  number at or above 0.

## Report

The plain text report on stdout contains:

- A header with the file name, the duration in seconds, the file
  peak in dBFS, the depth and the resulting threshold, the min
  duration, the merge gap, the method in short form, the measure
  line, the measured frame step, and a note line stating that true
  silence qualifies and how the rule differs from SilenceMap's
  absolute -45 dB silencedetect rule.
- A "Zones: N" line, then one numbered line per zone: start, end,
  length, average level, and lowest level.
- When there are no zones, a no-zones line instead; when the
  guard applies (every frame quiet), the guard note as well.
- A total line: the total zoned seconds and their percent of the
  probed duration.

## Exit codes

- 0: a report completed, even when it finds no zones.
- 1: an analysis failure, including a missing file, an
  unprobeable or corrupt file, no audio frames, or an ffmpeg
  failure.
- 2: a usage error, including an invalid depth, min-duration, or
  merge-gap value, or bad command line arguments.
- Every error is one clean line starting with "error:" on stderr,
  with no traceback.

## Examples

The demo file is a 14 second 44.1 kHz WAV generated with ffmpeg:
a 440 Hz tone at -6 dBFS for 0-4 s, the same tone at -40 dBFS for
4-10 s (the buried passage), and -6 dBFS again for 10-14 s, built
from three generated segments joined with the concat filter:

    ffmpeg -hide_banner -loglevel error -y -f lavfi -i "aevalsrc=sin(2*PI*440*t):d=4:sample_rate=44100" -f lavfi -i "aevalsrc=sin(2*PI*440*t):d=6:sample_rate=44100" -f lavfi -i "aevalsrc=sin(2*PI*440*t):d=4:sample_rate=44100" -filter_complex "[0:a]volume=-6dB[a0];[1:a]volume=-40dB[a1];[2:a]volume=-6dB[a2];[a0][a1][a2]concat=n=3:v=0:a=1[out]" -map "[out]" -c:a pcm_s16le demo-buried.wav

Running the tool on it with the defaults:

    $ python3 quiet_zones.py demo-buried.wav

Actual output (also saved in sample-report.txt):

    QuietZones report
    File: demo-buried.wav
    Duration: 14.0 seconds
    Peak: -6.0 dBFS
    Depth: 20.0 dB below the file peak
    Threshold: -26.0 dBFS
    Min duration: 2.0 seconds
    Merge gap: 1.0 seconds
    Method: threshold T = file peak P minus depth; a frame is quiet when its peak is at or below T; a zone is a maximal run of quiet frames ending one frame step after its last frame, with runs split by a gap under the merge gap joined into one zone, kept when its length reaches the min duration
    Measure: ffmpeg astats per-frame peak (ffmpeg -i <file> -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level -f null -); with reset=1 each decoded audio frame reports its own peak in dBFS
    Frame step: 0.093 seconds (median step between consecutive frame timestamps); a run ends one frame step after its last quiet frame
    Note: true digital silence (-inf) counts as quiet, so silent spans qualify; SilenceMap, the sibling tool, flags silence with ffmpeg silencedetect at an absolute -45 dB threshold, while QuietZones sets its threshold relative to this file's own peak

    Zones: 1
    1: 4.087 to 9.938 s, length 5.851 s, average level -40.0 dBFS, lowest level -40.0 dBFS
    Total zoned: 5.851 seconds (41.8% of the duration)

The zone starts at 4.087 s against the planted 4.0 s boundary and
measures 5.851 s against the planted 6.0 s. That gap is frame
quantization, not an error: a frame that straddles a boundary
contains loud samples and peaks loud, so a run holds only the
frames fully inside the quiet segment, up to one frame step
(about 0.093 s) short at each end.

## Honest limits

- The threshold is relative to the file's own peak, so one loud
  click anywhere in the file raises the bar for the whole file: a
  single transient at 0 dBFS makes every passage above -20 dBFS
  read as loud at the default depth, even if the programme
  material sits far lower.
- Timing resolution is one decoded audio frame, about 0.093 s on
  a 44.1 kHz WAV, and each frame reports its loudest sample, so a
  zone boundary can land up to one frame step inside the planted
  passage at each end, and a zone's measured length can come up
  short by up to about two frame steps.
- Peaks are per-frame sample peaks in dBFS, not true peak and not
  a loudness measure. A passage with a low peak but dense content
  can sound louder than a sparse passage with the same peak.
- The average level is an arithmetic mean of frame peaks in dB,
  not an energy average; it describes the zone's frame peaks, not
  its perceived loudness.
- Only the first audio stream ffmpeg decodes by default is
  measured.

## Smoke test

    python3 smoke_test.py

The smoke test generates its own media with ffmpeg in a temp dir
(it does not rely on the demo file) and checks: an AST parity
check that the copied measure functions in quiet_zones.py are
identical to the originals in batch42/peak-hunt/peak_hunt.py; a
buried fixture (440 Hz at -6 dBFS for 0-3 s, at -40 dBFS for
3-8 s, at -6 dBFS for 8-11 s) reporting exactly 1 zone with start
within 3.0 +/- 0.3 s, length within 5.0 +/- 0.4 s, and average
level within -40 +/- 1.5 dB (tolerances justified in the test
docstring from the frame step, about 0.093 s at 44.1 kHz); a
uniformly loud fixture reporting 0 zones; a silence fixture
(2 s loud, 3 s true digital silence, 2 s loud) reporting exactly
1 zone whose average level prints -inf; a merge fixture (loud
2 s, quiet 2 s, loud 0.5 s, quiet 2 s, loud 2 s) reporting
exactly 1 zone at the default merge gap 1.0 and exactly 2 zones
at merge gap 0.25 (that rerun also sets min duration 1.0, because
each planted 2 s run measures only about 1.9 s and would be
filtered out by the default 2.0 min duration before the merge
behavior could show); the buried fixture rerun with min duration
6 reporting 0 zones; a missing file exiting 1 with one clean
error line; and bad depth values (-5 and 0) exiting 2, with no
tracebacks anywhere. 30 assertions in total.
