# PeakHunt

PeakHunt lists the timestamped loudest moments in one media file. It
measures the peak level of every decoded audio frame, groups the frames
that reach a threshold into moments, and reports each moment with its
start time, end time, peak level, and the time of that peak. It measures
and reports only: it never modifies any media file.

## Requirements

- Python 3 (standard library only)
- ffmpeg and ffprobe on PATH (developed and verified against ffmpeg 8.1.2)

## Measurement method

Duration comes from ffprobe (the format duration). Frame peaks come from
one ffmpeg run:

    ffmpeg -i <file> -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level -f null -

With reset=1, the astats filter reports each decoded audio frame's own
peak in dBFS, and ametadata prints it next to the frame timestamp. The
tool parses the pts_time and lavfi.astats.Overall.Peak_level pairs from
that output. On a 44.1 kHz WAV the frames hold 4096 samples, a step of
about 0.0929 s. The report header prints the measured resolution: the
median step between consecutive frame timestamps actually parsed, in
seconds.

A frame is hot when its peak is at or above the threshold. A moment is a
maximal run of hot frames. Two runs merge into one moment when the gap
between the first run's last hot frame and the next run's first hot
frame is less than or equal to the merge window. Frames of digital
silence read -inf dBFS; they never count as hot.

## Usage

    python3 peak_hunt.py MEDIA [--threshold DB] [--merge SECONDS]

One media file only.

Options:

- --threshold: hot frame threshold in dBFS. Default -1.0. Must be a
  finite number at or below 0.
- --merge: merge window in seconds. Default 0.5. Must be at or above 0.

## Report

The plain text report on stdout contains:

- A header with the file name, the duration in seconds, the threshold,
  the merge window, the method line, and the measured resolution.
- The loudest moment in the whole file: its peak in dBFS and the time
  of that peak. Always printed, even when it sits below the threshold.
- A MOMENTS count and one line per moment: start time and end time in
  seconds with 3 decimals, the moment's peak in dBFS with 1 decimal,
  and the time of that peak. When there are no moments, the report says
  so plainly.

## Exit codes

- 0: a report completed, even when there are no moments.
- 1: the file could not be analyzed (missing, unprobeable, or ffmpeg
  failed). One clean line starting with "error:" goes to stderr, with
  ffmpeg's last error line as the reason and no traceback.
- 2: a usage error, including an invalid threshold or merge value. One
  clean line starting with "error:" goes to stderr.

## Example

The demo file demo.wav is a 12 second 44.1 kHz WAV generated with
ffmpeg: a quiet 440 Hz tone at volume 0.03 throughout, with loud 880 Hz
bursts at volume 0.90 planted at 3.0 to 3.3 s, 3.55 to 3.75 s, and 8.0
to 8.4 s. The first two bursts sit 0.25 s apart, so the default 0.5 s
merge window joins them into one moment. Running the tool on it with
the defaults:

    $ python3 peak_hunt.py demo.wav

Actual output (also saved in sample-report.txt):

    PeakHunt report
    File: demo.wav
    Duration: 12.0 seconds
    Threshold: -1.0 dBFS
    Merge window: 0.5 seconds
    Method: ffmpeg astats per-frame peak (ffmpeg -i <file> -af astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Peak_level -f null -); with reset=1 each decoded audio frame reports its own peak in dBFS
    Resolution: 0.093 seconds (median step between consecutive frame timestamps)

    Loudest: -0.7 dBFS at 2.972 s

    Moments: 2
    1: 2.972 to 3.715 s, peak -0.7 dBFS at 2.972 s
    2: 7.988 to 8.359 s, peak -0.7 dBFS at 7.988 s

The bursts peak at -0.7 dBFS. The first moment starts at 2.972 s
because the frame that contains the 3.0 s burst start begins at
2.972 s, and it runs to 3.715 s because the 3.55 to 3.75 s burst merges
in. The 8.0 s burst stands alone as the second moment.

## Smoke test

    python3 smoke_test.py

The smoke test generates its own media with ffmpeg in a temp dir (it
does not rely on the demo file) and checks: a 6 second file with bursts
at 2.0 to 2.3 s and 5.0 to 5.3 s reported as exactly 2 moments with
starts within 0.15 s of the planted times and peaks within 0.5 dB of
the value an independent direct ffmpeg astats run measures on the same
file; a merge fixture with bursts 0.3 s apart reported as 1 moment at
the default merge and 2 moments with --merge 0.1; a quiet only file
reported as 0 moments with the loudest line still printed; a
nonexistent file and a corrupt file each exiting 1 with one clean error
line and no traceback; and invalid threshold and merge values exiting
2. 19 assertions in total.
