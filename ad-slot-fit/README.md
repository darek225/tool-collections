# AdSlotFit

AdSlotFit answers one question for a podcaster: given an episode chapters file and a target midroll time with a tolerance window, at which chapter boundary can the ad break actually land?

Breaks land only on chapter boundaries. The tool never suggests cutting inside a chapter.

## Usage

```
python3 ad_slot_fit.py <chapters.txt> --target 20:00 [--window 3:00]
```

- `--target` is required. It is a timestamp in M:SS or H:MM:SS form, for example `20:00` or `1:05:30`.
- `--window` is the tolerance around the target, in the same forms. Default is `3:00`. The window is [target - window, target + window], inclusive on both ends.
- The report goes to stdout. Errors print one line starting with `error:` to stderr and exit with code 2.

## Chapters file format

One chapter per line: a timestamp, then the chapter title.

```
0:00 Cold Open
2:15 News Roundup
18:42 Main Interview Part Two
```

Blank lines and lines starting with `#` are skipped. Lines that do not start with a parseable timestamp are listed in an UNPARSEABLE section of the report, never silently dropped.

## How the boundary is chosen

- Every chapter start is a candidate boundary, including the first chapter's start.
- Among boundaries inside the window, the one with the smallest absolute distance from the target wins. Ties go to the earlier boundary.
- If no boundary falls inside the window, the report says so plainly and names the nearest boundary outside the window (smallest absolute distance overall, ties to the earlier), with its time, chapter, and distance from the target.

## Example

The demo uses `sample-chapters.txt`, a 9 chapter episode of about 48 minutes. With a target of 20:00 and a window of 3:00, the window is 17:00 to 23:00, and exactly one boundary, 18:42, falls inside it.

Command:

```
python3 ad_slot_fit.py sample-chapters.txt --target 20:00 --window 3:00
```

Actual output (also saved as `sample-report.txt`):

```
AdSlotFit report
Chapters: sample-chapters.txt
Target: 20:00 (1200 seconds)
Window: 3:00 (180 seconds)
Window range: 17:00 to 23:00 (1020 to 1380 seconds)
Chapter count: 9

Result: FIT - an ad break can land on a chapter boundary inside the window
Boundary: 18:42 (0:18:42)
Chapter: line 5, 18:42 "Main Interview Part Two"
Distance: 78 seconds before target
```

So the midroll can land at 18:42, the start of Main Interview Part Two, 78 seconds before the 20:00 target.

## Smoke test

```
python3 smoke_test.py
```

It checks the fit, nearer-wins, tie, no-fit, and window-edge cases, the UNPARSEABLE listing, the clean error paths, and AST parity of the copied chapter parsing functions against the original PodcastChapterCheck source.

## Notes

- Single file, Python 3 standard library only. No network, no accounts.
- The chapter parsing functions are copied verbatim from PodcastChapterCheck (batch25) and verified by the AST parity checks in the smoke test.
