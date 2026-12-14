# FadeAudit

FadeAudit estimates the fade-in at the head and the fade-out at the
tail of one media file. It measures the peak level of every decoded
audio frame, applies a fixed stated method to the first and last few
seconds, and reports an estimated fade duration for each end plus
flags for the no-fade and still-hot-at-the-end cases. It measures
and reports only: it never modifies any media file.

## Requirements

- Python 3 (standard library only)
- ffmpeg and ffprobe on PATH (developed and verified against ffmpeg 8.1.2)

## Measurement method

Duration comes from ffprobe (the format duration). Frame peaks come
from one ffmpeg run, using the same measure as PeakHunt
(batch42/peak-hunt), copied verbatim into fade_audit.py:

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

- Windows: head = first W seconds, tail = last W seconds, where W
  comes from --window (default 3). Floor F comes from --floor
  (default -60 dB). The near-peak band is within 1 dB of the window
  reference level.
- Head reference level H = max peak over the head window. Fade-in
  start = timestamp of the first frame in the head window with
  level > F (0.0 if the first frame is already > F). Fade-in end =
  timestamp of the first frame at or after start with level
  >= H - 1 dB. Estimated fade-in duration = end - start.
- Tail reference level T = max peak over the tail window. Fade-out
  start = timestamp of the LAST frame in the tail window with level
  >= T - 1 dB. Fade-out end = timestamp of the last frame in the
  tail window with level > F. Estimated fade-out duration =
  end - start.
- Flags: NO FADE IN when the estimated fade-in duration is at or
  under one frame step (the measured frame spacing defined above);
  NO FADE OUT likewise for the fade-out; CLIPPED TAIL when the
  final frame of the file is >= T - 1 dB, meaning the level is
  still hot at the end. A file that starts hot reports a 0.0 head
  fade, never a guessed curve.
- Trajectory: the report prints the level trajectory in the head
  and tail windows as bucketed lines, buckets of 0.25 s, each line
  showing the bucket start time and the max frame level in that
  bucket. A bucket with no audible frame prints -inf, which means
  digital silence.

## Usage

    python3 fade_audit.py MEDIA [--window SECONDS] [--floor DB]

One media file only.

Options:

- --window: head and tail window length in seconds. Default 3.0.
  Must be a finite number above 0 and no longer than the file.
- --floor: silence floor in dBFS. Default -60.0. Must be a finite
  number at or below 0. A frame counts as audible when its peak is
  above the floor.

## Report

The plain text report on stdout contains:

- A header with the file name, the duration in seconds, the window,
  the floor, the method in short form, the measure line, and the
  measured frame step with the no-fade rule stated.
- The head reference level and the fade-in line: start time, end
  time, and estimated duration in seconds with 3 decimals.
- The tail reference level and the fade-out line, same format.
- A flags line listing NO FADE IN, NO FADE OUT, and CLIPPED TAIL as
  they apply, or "none".
- The head and tail trajectories as 0.25 s bucket lines.

## Exit codes

- 0: a report completed, even when both ends are flagged no fade.
- 2: any error, including a missing file, an unprobeable or corrupt
  file, no audio frames, an ffmpeg failure, or an invalid window or
  floor value. One clean line starting with "error:" goes to stderr
  and there is no traceback.

## Examples

The demo files are 10 second 44.1 kHz WAVs generated with ffmpeg
from a 440 Hz tone at -6 dBFS:

    ffmpeg -f lavfi -i "aevalsrc=sin(2*PI*440*t):d=10:sample_rate=44100" -af "volume=-6dB,afade=t=in:st=0:d=2:curve=tri,afade=t=out:st=8:d=2:curve=tri" -c:a pcm_s16le demo-faded.wav
    ffmpeg -f lavfi -i "aevalsrc=sin(2*PI*440*t):d=10:sample_rate=44100" -af "volume=-6dB" -c:a pcm_s16le demo-flat.wav

demo-faded.wav has a planted linear 2 s fade-in at 0 s and a planted
linear 2 s fade-out at 8 s (afade curve=tri is the linear curve).
demo-flat.wav has no fades. Running the tool on the faded file with
the defaults:

    $ python3 fade_audit.py demo-faded.wav

Actual output (also saved in sample-report.txt):

    FadeAudit report
    File: demo-faded.wav
    Duration: 10.0 seconds
    Window: 3.0 seconds
    Floor: -60.0 dBFS
    Method: head = first window seconds, tail = last window seconds; each window reference level is its max frame peak; a fade runs from the first frame above the floor (head) or the last frame above the floor (tail) to the near-peak band within 1 dB of the reference level
    Measure: ffmpeg astats per-frame peak (ffmpeg -i <file> -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level -f null -); with reset=1 each decoded audio frame reports its own peak in dBFS
    Frame step: 0.093 seconds (median step between consecutive frame timestamps); a fade at or under one frame step counts as no fade

    Head reference level: -6.0 dBFS
    Fade in: start 0.000 s, end 1.765 s, estimated duration 1.765 s
    Tail reference level: -6.0 dBFS
    Fade out: start 8.173 s, end 9.938 s, estimated duration 1.765 s
    Flags: none

    Head trajectory (0.25 s buckets, max frame peak per bucket, -inf is digital silence):
    0.000 s: -23.1 dBFS
    0.250 s: -17.1 dBFS
    0.500 s: -13.6 dBFS
    0.750 s: -11.8 dBFS
    1.000 s: -9.7 dBFS
    1.250 s: -8.1 dBFS
    1.500 s: -7.1 dBFS
    1.750 s: -6.0 dBFS
    2.000 s: -6.0 dBFS
    2.250 s: -6.0 dBFS
    2.500 s: -6.0 dBFS
    2.750 s: -6.0 dBFS

    Tail trajectory (0.25 s buckets, max frame peak per bucket, -inf is digital silence):
    6.938 s: -6.0 dBFS
    7.188 s: -6.0 dBFS
    7.438 s: -6.0 dBFS
    7.688 s: -6.0 dBFS
    7.938 s: -6.0 dBFS
    8.188 s: -7.2 dBFS
    8.438 s: -8.2 dBFS
    8.688 s: -10.0 dBFS
    8.938 s: -12.1 dBFS
    9.188 s: -13.9 dBFS
    9.438 s: -17.6 dBFS
    9.688 s: -24.2 dBFS

The estimates read 1.765 s against the planted 2 s fades. That gap
is the method working as stated, not an error: the estimate stops
at the near-peak band, and a linear fade reaches within 1 dB of
full level at gain 0.891, about 1.78 s into a 2 s fade, with the
crossing frame able to start up to one frame step earlier.

Running the tool on the flat file:

    $ python3 fade_audit.py demo-flat.wav

reports fade-in and fade-out durations of 0.000 s and the flags
NO FADE IN, NO FADE OUT, CLIPPED TAIL: the tone starts hot, ends
hot, and never fades at either end.

## Honest limits

- The durations are estimates against a stated floor and a stated
  near-peak band, not measurements of the fade curve itself. A fade
  that never drops below the floor at the head, or never falls
  within the window at the tail, reads as shorter than it is or as
  no fade at all. Lower --floor or widen --window to see more of a
  quiet fade.
- The method assumes the loudest frame in each window is the level
  the fade is heading to or coming from. A loud transient inside a
  window (a click, a drum hit) moves the reference level and skews
  the estimate.
- Timing resolution is one decoded audio frame, about 0.093 s on a
  44.1 kHz WAV, and each frame reports its loudest sample, so a
  boundary can land up to one frame step early.
- The fade shape is not identified. Linear, sine, and logarithmic
  fades of the same length give different estimates because they
  cross the floor and the near-peak band at different times.
- Only the first audio stream ffmpeg decodes by default is
  measured. Peaks are per frame sample peaks in dBFS, not true peak
  and not a loudness measure.
- If the head or tail window contains no frame above the floor at
  all, that end reports a 0.0 duration and the NO FADE flag; the
  tool does not guess what happens beyond the window.

## Smoke test

    python3 smoke_test.py

The smoke test generates its own media with ffmpeg in a temp dir
(it does not rely on the demo files) and checks: a 10 second file
with planted 2 s linear fades at both ends, with each estimate in
the stated band 1.2 to 2.2 s (the planted 2.0 s plus or minus the
stated 0.6 s tolerance, justified in the test from the method: a
linear fade reaches the 1 dB near-peak band at about 1.78 s); a
flat file flagged NO FADE IN, NO FADE OUT, and CLIPPED TAIL with
both durations 0.0; a fade-out-only file flagged NO FADE IN with
its fade-out in band and no CLIPPED TAIL; an AST parity check that
the copied measure functions in fade_audit.py are identical to the
originals in batch42/peak-hunt/peak_hunt.py; and missing, corrupt,
and bad-option cases each exiting 2 with one clean error line and
no traceback. 41 assertions in total.
