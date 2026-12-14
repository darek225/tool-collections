# PodcastChapterCheck

PodcastChapterCheck validates a podcast chapters file against the real
duration of the episode audio. It reads the duration with ffprobe, parses
the chapters file, and flags chapters that start in the wrong place:
too late at the open, out of order, past the end of the episode, too far
apart, or too close to the end to hold anything. Single Python file,
standard library only, plus an ffprobe subprocess call.

It checks placement only. It never judges whether a chapter title is
any good.

## Chapters file format

One chapter per line:

```
TIMESTAMP Title text
```

Example:

```
0:00 Cold open and intro
0:45 Theme and welcome
2:30 News segment
1:05:00 Long interview segment
```

Accepted timestamp forms: `M:SS`, `MM:SS`, `H:MM:SS`, `HH:MM:SS`. In
the two-part form the first part is minutes. Minutes and seconds parts
must be 0-59. Hours may be 1 or 2 digits.

Blank lines and lines starting with `#` are skipped. A line whose
timestamp does not parse is listed as unparseable by line number. It is
never guessed and never silently dropped.

## Checks

Each flag names the chapter line involved.

1. START: the first chapter's start must be within `--start-tolerance`
   seconds of 0:00 (default 5). A first chapter that starts later is
   flagged.
2. ORDER: each chapter start must be strictly greater than the previous
   chapter start. Out-of-order and equal timestamps are flagged.
3. PAST END: any chapter start at or past the episode duration is
   flagged as past the end of the episode.
4. GAP: a gap between consecutive chapter starts over `--max-gap`
   minutes (default 20) is flagged as a long stretch with no chapters.
   The stretch after the last chapter is not judged by this rule; it is
   judged by the tail rule below, and a long tail is reported under GAP
   as the final stretch.
5. TAIL: two statements, kept separate.
   - Short tail: if (episode duration minus the last chapter's start)
     is less than `--min-tail` seconds (default 30), the last chapter
     is flagged, because it starts too close to the end to hold
     anything.
   - Long tail: if (episode duration minus the last chapter's start)
     is more than `--max-gap` minutes, that final stretch is flagged
     under GAP as a long tail with no chapters.
6. DUPLICATE: two chapters at the same start second are flagged as
   duplicates. Equal timestamps are also caught by the ORDER check;
   duplicates are listed explicitly as their own group.

Unparseable lines are counted in the flag total.

## Report and exit codes

The report prints the episode duration formatted H:MM:SS, the chapter
count, the unparseable line count, the flags grouped by type with
chapter titles, and a verdict line: `OK (no flags)` or `N flags`.

Exit code is 0 whenever both inputs parse, even when flags are found.
Flags are findings, not errors. The exit code is nonzero only for a
missing or unreadable input file or an ffprobe failure, and those cases
print a one-line error to stderr with no traceback.

## How to run

```
python3 podcast_chapter_check.py EPISODE.mp3 CHAPTERS.txt
python3 podcast_chapter_check.py EPISODE.mp3 CHAPTERS.txt --max-gap 5
python3 podcast_chapter_check.py EPISODE.mp3 CHAPTERS.txt --start-tolerance 10 --min-tail 60
```

Options:

- `--start-tolerance SECONDS`: how far from 0:00 the first chapter may
  start (default 5).
- `--max-gap MINUTES`: max allowed gap between consecutive chapter
  starts, and the long-tail threshold (default 20).
- `--min-tail SECONDS`: min episode time that must remain after the
  last chapter start (default 30).

## Sample run

`sample-report.txt` is the real output of this run:

```
python3 podcast_chapter_check.py sample-episode.mp3 sample-chapters.txt --max-gap 5
```

The sample episode is 0:12:00 long (720 seconds) with 7 chapters. The
run found 3 flags: 1 chapter past the end (a bonus chapter marked at
12:45 in a 12:00 episode), 1 gap (375 seconds between the news segment
at 2:30 and the interview at 8:45, over the 5 minute max gap used for
this run), and 1 short tail (the past-the-end chapter is the last mark,
so it leaves no episode after its start).

```
PodcastChapterCheck report
Audio: sample-episode.mp3
Chapters: sample-chapters.txt
Episode duration: 0:12:00
Chapter count: 7
Unparseable lines: 0
Settings: start tolerance 5s, max gap 5.0 min, min tail 30s

Flags: 3

PAST END (1)
- line 8, 12:45 "Bonus chapter pasted from the next episode": start 12:45 is at or past the episode end 0:12:00

GAP (1)
- line 5, 8:45 "Interview with the guest": 375s gap since the previous chapter (line 4), over the max gap

TAIL (1)
- line 8, 12:45 "Bonus chapter pasted from the next episode": last chapter leaves -45s of episode after its start, under the 30s min tail

Verdict: 3 flags
```

## Files

- `podcast_chapter_check.py`: the tool.
- `smoke_test.py`: generates a 180 second silent mp3 with ffmpeg in a
  temp dir, runs the tool on a fixture with planted problems (first
  chapter at 0:12, one out-of-order chapter, one chapter past the end,
  one unparseable line, gaps planted with `--max-gap 1`), and checks
  every flag, the duration read, and the verdict. Run it with
  `python3 smoke_test.py`.
- `sample-episode.mp3`: demo episode, 12 minutes of low-bitrate sine
  tone generated with ffmpeg. Demo evidence kept in this folder; it is
  not inside the release zip.
- `sample-chapters.txt`: sample chapters for the demo episode.
- `sample-report.txt`: the output of running the tool on the sample
  pair.

## Requirements

Python 3, standard library only. ffprobe (from ffmpeg) must be on the
PATH; the tool calls it as a subprocess to read the episode duration.
No network, no accounts.
