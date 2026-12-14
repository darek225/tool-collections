# CueSheet

CueSheet turns a podcast chapters file into a cue sheet: each
chapter's length, its percent of the episode, flags for chapters that
are too short, out of order, or duplicated, and a tie-out that proves
the chapter lengths sum to the episode total. Single Python file,
standard library only. No audio is opened and nothing is measured;
the episode end is an input you supply.

## Format shared with PodcastChapterCheck

The chapters format is the one PodcastChapterCheck
(batch25/podcast-chapter-check) uses, and the parsing code is copied
verbatim from it (TIMESTAMP_RE, parse_timestamp, fmt_hms, fmt_ts,
parse_chapters), so the two tools cannot disagree about a timestamp.
The smoke test checks that with an AST parity comparison.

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
the two-part form the first part is minutes. Minutes and seconds
parts must be 0-59. Hours may be 1 or 2 digits.

Blank lines and lines starting with `#` are skipped. A line whose
timestamp does not parse is listed under UNPARSEABLE with its line
number, excluded from the math (the report states that), and never
silently dropped.

## How lengths, percents, and the tie-out work

- Length: a chapter's length is the next chapter's start minus its
  start. The last chapter's length is the episode end minus its
  start, when an end is given.
- All arithmetic is exact integer seconds.
- Percent: length divided by the denominator, times 100, rounded
  half-up to one decimal place. Rounded percents may not sum to
  exactly 100.0; that is rounding, not an error.
- Percent when the end is known: the denominator is the episode
  total (the `--end` value).
- Percent when no end is given (the honest approach this tool takes):
  the denominator is the known span, defined as the sum of the known
  chapter lengths (the last start minus the first start when the
  chapters are in order). The report header says so in words, and
  the last chapter's length and percent are both shown as unknown,
  because its length is unknown.
- Tie-out: the final TIE-OUT section prints the sum of chapter
  lengths, the episode total, and whether they match exactly. When
  an end is given and the first chapter starts at 0:00 they match by
  construction; the check is printed anyway as proof. If the first
  chapter starts after 0:00, the tie-out also prints the uncovered
  time before it and counts that toward the match. With no end, the
  tie-out prints the sum of the known lengths and says the total
  cannot be verified. It never prints a guessed total.

## Findings and exit codes

Findings are flagged inline on the chapter row and listed in the
FINDINGS section:

- TOO SHORT: a chapter with a known length over 0 and under
  `--min-length` seconds (default 30).
- OUT OF ORDER: a chapter whose start is before the previous
  chapter's start.
- DUPLICATE START: a chapter whose start equals the previous
  chapter's start.
- ZERO OR NEGATIVE LENGTH: a chapter whose computed length is 0 or
  negative, for example the chapter before an out-of-order or
  duplicate start, or a last chapter at or past the episode end.
  It is printed as a finding, never hidden.
- UNPARSEABLE lines also count as findings.

Exit codes:

- 0: clean, no findings.
- 1: findings exist (unparseable, too-short, out-of-order,
  duplicate, or zero or negative length).
- 2: usage or IO error. One line on stderr, never a traceback.

## How to run

```
python3 cue_sheet.py CHAPTERS.txt --end 48:30
python3 cue_sheet.py CHAPTERS.txt --end 2910
python3 cue_sheet.py CHAPTERS.txt
python3 cue_sheet.py CHAPTERS.txt --end 48:30 --min-length 60
```

Options:

- `--end TIMESTAMP_OR_SECONDS`: the episode end, as a timestamp in
  the chapters format (`M:SS` or `H:MM:SS`) or as a plain seconds
  count. Optional.
- `--min-length SECONDS`: flag chapters shorter than this many
  seconds (default 30).

## Example

`sample-report.txt` is the real output of this run on
`demo-chapters.txt` (9 chapters, episode end 48:30):

```
python3 cue_sheet.py demo-chapters.txt --end 48:30
```

```
CueSheet report
Chapters: demo-chapters.txt
Episode end: 48:30 (2910s)
Percent: share of the episode total (2910s), round-half-up to one decimal
Chapter count: 9
Unparseable lines: 0
Min length: 30s (chapters shorter than this are flagged)
Findings: 0

#   Start      Start      Title                                 Length           Percent  Flags
    (given)    (normal)                                         (and seconds)
1   0:00       0:00       Cold open                             1:15 (75s)       2.6%
2   1:15       1:15       Intro and guest welcome               3:25 (205s)      7.0%
3   4:40       4:40       How Maya got started in urban farming 7:40 (460s)      15.8%
4   12:20      12:20      The rooftop greenhouse build          8:45 (525s)      18.0%
5   21:05      21:05      Costs, permits, and mistakes          8:45 (525s)      18.0%
6   29:50      29:50      What the harvest actually yields      8:25 (505s)      17.4%
7   38:15      38:15      Listener questions                    5:45 (345s)      11.9%
8   44:00      44:00      Advice for a first season             2:45 (165s)      5.7%
9   46:45      46:45      Outro and credits                     1:45 (105s)      3.6%

UNPARSEABLE: 0

FINDINGS: 0
- none

TIE-OUT
Sum of chapter lengths: 2910s (48:30)
Episode total: 2910s (48:30)
Match: YES, sum of chapter lengths equals the episode total exactly
```

Note: the file copy above trims trailing spaces on table rows; the
bytes in `sample-report.txt` are the exact run output.

## Limits

- The episode end is an input, not a measurement. CueSheet does not
  open audio, does not call ffprobe, and cannot tell you whether the
  end you gave is the real end of the episode. PodcastChapterCheck
  is the tool that checks a chapters file against a measured audio
  duration.
- With no `--end`, the last chapter's length is unknown and the
  episode total cannot be verified. The report says both, plainly.
- Chapter titles are carried through as written. The tool does not
  judge titles, spellings, or whether a chapter break is in the
  right place editorially.

## Files

- `cue_sheet.py`: the tool.
- `smoke_test.py`: AST parity against PodcastChapterCheck, a
  hand-computed fixture (lengths 120, 210, 390 and percents 16.7,
  29.2, 54.2 at an end of 12:00), too-short checks at the default
  and a custom minimum, the no-end case, and unparseable plus
  out-of-order cases. Run it with `python3 smoke_test.py`.
- `demo-chapters.txt`: demo chapters, a 9 chapter interview episode.
- `sample-report.txt`: the output of the example run above.

## Requirements

Python 3, standard library only. No network, no accounts.
