# GapFill

GapFill turns the silence in one media file into a cut list of the
parts worth keeping. It detects the silent spans, inverts them, and
reports the non-silent keep segments in play order, each with an
ffmpeg command sketch for cutting that segment out. By default it
reports only: it never modifies any media file and it never runs the
sketches. With --out it also does the edit for real and writes the
edited audio, the keep segments concatenated into one file (see
"Exporting the edited audio" below). The input file is never
modified either way.

## Requirements

- Python 3 (standard library only)
- ffmpeg and ffprobe on PATH (developed and verified against
  ffmpeg 8.1.2)

## How it works

GapFill gets the duration from ffprobe:

    ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 <file>

and the silence spans from ffmpeg's silencedetect filter:

    ffmpeg -i <file> -af silencedetect=noise=<N>dB:d=<D> -f null -

It parses ffmpeg's stderr for silence_start, silence_end, and
silence_duration lines. Each silence_end closes the open span; the
span length is the reported silence_duration (or silence_end minus
silence_start when no duration is printed). If a silence_start has no
matching silence_end by the end of the stream, the span is closed at
the file duration from ffprobe. The silence spans are then clipped
to the file, merged where they overlap or touch, and inverted: the
keep segments are everything that is not silence, in play order.

The silencedetect invocation, the span parsing, and the duration
probing are copied verbatim from SilenceShare (batch38) so GapFill
and SilenceShare can never disagree about a silence boundary. The
smoke test checks that parity with an AST comparison of the copied
functions against silence_share.py.

If ffprobe fails, ffmpeg fails, or the file cannot be read, the file
is reported as FAILED with a short reason taken from the failing
tool's output. A failed file is never given a faked cut list.

## Usage

    python3 gap_fill.py [--noise-db -45] [--min-silence 2.0] [--out <file>] <file>

Exactly one media file per run.

Options:

- --noise-db: silence threshold in dB. Audio below this level counts
  as silence. Default -45.
- --min-silence: minimum silence length in seconds. Only stretches at
  least this long are detected. Default 2.0.
- --out: also write the edited audio (the keep segments
  concatenated) to this path. The output format follows the path's
  extension, as with any ffmpeg output file. The path must differ
  from the input file; naming the input is a usage error (exit 2).

## Report

The plain text report on stdout contains:

- A header: the file as given on the command line, the settings line
  restating the threshold and minimum length (with the exact
  silencedetect parameters), a line noting that durations come from
  ffprobe and silence spans from ffmpeg silencedetect, and the file
  duration.
- The cut list: each keep segment numbered from 1, with its start,
  end, and length in seconds, followed by one ffmpeg command sketch
  line for that segment.
- Totals: total keep time, total cut (silence) time, and a
  keep-plus-cut line next to the duration so a reader can check the
  arithmetic.
- With --out only: one Export line after the totals (wrote,
  skipped, or FAILED). Without --out the report is exactly the
  report above, byte for byte.

All timestamps and lengths are printed at one decimal place, the
same precision SilenceShare uses. At that precision the total keep
time plus the total cut time equals the duration.

Edge cases:

- No silence detected: the cut list has exactly one keep segment,
  the whole file, and the total cut is 0.0s.
- Fully silent file: the cut list has zero keep segments and the
  report prints the explicit line "Nothing is kept: the whole file
  is silence." The totals still print, with total keep 0.0s.
- Unreadable file: the report prints a FAILED line with the reason
  and no cut list.

## Exporting the edited audio

With --out, after the totals the report gains one Export line and
GapFill runs ffmpeg once to build the edited file:

    ffmpeg -i <file> -filter_complex "<per-segment atrim/asetpts chains>concat=n=<N>:v=0:a=1[out]" -map "[out]" <out>

Each keep segment is cut with atrim at full float precision (not
the report's one-decimal rounding) and its timestamps are reset
with asetpts, then the concat filter joins the segments in play
order. The export is a re-encode through the filter graph, not a
stream copy, so segment boundaries land on the detected silence
edges rather than on packet boundaries. The report's Export line
names the written file and its ffprobe duration, which matches the
total keep time (at the report's one-decimal precision).

Edge cases:

- Nothing kept (fully silent file): the report prints "Export
  skipped: nothing is kept, so no output file was written." and no
  file is created.
- The export itself fails (for example an unwritable path or an
  input with no audio stream): the report prints "Export FAILED:"
  with a short reason from ffmpeg, and the run still exits 0, the
  same discipline as a FAILED analysis.
- A FAILED analysis exports nothing: the report is the FAILED
  report, unchanged.

## The command sketches are sketches

Each keep segment is followed by a printed sketch of the form:

    ffmpeg -ss <start> -to <end> -i <file> -c copy segment-NN.<ext>

where NN is the segment number and <ext> is the input file's
extension. These sketches are printed only, for an editor to use or
adapt; GapFill never runs them. The boundaries in the report and in
the sketches are the raw silence edges at the printed one-decimal
precision. Whether to pad a boundary (for example to keep a breath
or a reverb tail) is an editor decision, not something GapFill makes.

## Exit codes

- 0: a report completed, including a report whose single file FAILED
  analysis (the failure and its reason are in the report).
- 2: usage errors only (no file given, a path that does not exist or
  is not a file, bad flag values, --out naming the input file).
  Errors print one line starting with "error:" to stderr, with no
  traceback. A failed export is not a usage error: it is reported in
  the report and the run exits 0.

## Example

The demo-media folder holds gap-demo.wav, generated with ffmpeg:
5 seconds of 440 Hz tone (aevalsrc, 0.5*sin(2*PI*440*t)), 5 seconds
of true silence from anullsrc, then 5 seconds of tone again. Running
the tool on it from this folder with default flags:

    $ python3 gap_fill.py demo-media/gap-demo.wav

Actual output (also saved in demo-media/sample-report.txt):

    GapFill report
    File: demo-media/gap-demo.wav
    Settings: silence is below -45 dB for at least 2.0 s (silencedetect noise=-45dB, d=2.0)
    Durations from ffprobe; silence spans from ffmpeg silencedetect.
    Duration: 15.0s
    Keep segments are the non-silent parts, in play order.
    Cut list:
    1: start 0.0s, end 5.0s, length 5.0s
      sketch: ffmpeg -ss 0.0 -to 5.0 -i demo-media/gap-demo.wav -c copy segment-01.wav
    2: start 10.0s, end 15.0s, length 5.0s
      sketch: ffmpeg -ss 10.0 -to 15.0 -i demo-media/gap-demo.wav -c copy segment-02.wav
    Total keep: 10.0s
    Total cut (silence): 5.0s
    Keep plus cut: 15.0s (duration 15.0s)

The 5 second hole in the middle is the only cut. Keeping the two
segments gives 10.0s of audio out of the 15.0s file, and keep plus
cut adds back up to the full duration.

The same run with --out writes the edited audio:

    $ python3 gap_fill.py demo-media/gap-demo.wav --out gap-demo-edited.wav

The report is the report above plus one final line:

    Export: wrote gap-demo-edited.wav (keep segments concatenated, duration 10.0s)

and gap-demo-edited.wav is a real 10.0s audio file (ffprobe reports
9.999977 s): the two 5 second tone segments back to back, with the
silent middle gone.

## Smoke test

    python3 smoke_test.py

The smoke test generates its own fixture media with ffmpeg in a temp
dir (tone via aevalsrc, silence via anullsrc; it does not rely on
demo-media for the numeric assertions) and checks, with a stated
tolerance of 0.35 s on keep segment boundaries, matching
SilenceShare's test tolerance: the AST parity of the six copied
functions against silence_share.py; a planted-gap file (5 s tone,
5 s silence, 5 s tone) yields exactly the two expected keep segments
with the right boundaries, lengths, and totals, keep plus cut equal
to the duration, and one sketch per segment; a no-silence file keeps
exactly one whole-file segment with cut 0.0s; an all-silence file
keeps zero segments and prints the explicit nothing-is-kept line; a
corrupt file is reported FAILED with a reason and no cut list; the
no-path invocation exits 2 with a clean "error:" line; a run on
demo-media/gap-demo.wav matches demo-media/sample-report.txt byte
for byte; and the --out checks verify the exported file exists,
probe its duration against the total keep time, confirm the report
without the Export lines is unchanged, reject --out equal to the
input with exit 2, and confirm an all-silence input skips the
export and writes no file.
