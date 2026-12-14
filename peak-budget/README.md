# PeakBudget

PeakBudget measures the peak level of every media file in a folder and reports how much gain reduction each file needs to fit under a peak ceiling. It is measure only: it never writes, converts, or modifies any audio or video file.

For each file it prints the filename, the current peak in dBFS (1 decimal), and the gain reduction needed to reach the ceiling (peak minus ceiling, 1 decimal). A file already at or under the ceiling reports a reduction of exactly 0.0. For files over the ceiling it also prints the ffmpeg command that would apply the reduction. That command is printed only and is never run.

Peak reduction is a ceiling fix, not loudness normalization. It turns a whole file down by one fixed gain so the loudest sample fits under the ceiling. It does not measure or target loudness, and it does not change the balance inside a file.

Rows are ranked by reduction needed, largest first. Files that fail to measure are listed in a FAILED section with the reason, never a traceback.

## Usage

```
python3 peak_budget.py <folder> [--ceiling DBFS]
```

- `<folder>`: folder of media files to measure. The scan is non recursive and covers common audio and video extensions (mp3, m4a, wav, flac, ogg, opus, mp4, mov, mkv, webm, and similar).
- `--ceiling`: peak ceiling in dBFS. Default is -1.0 dBFS.

Requirements: Python 3 standard library only, plus ffmpeg and ffprobe on PATH. Peaks are measured with ffmpeg astats per frame (astats=metadata=1:reset=1 with ametadata printing lavfi.astats.Overall.Peak_level); the file peak is the maximum per frame value. The measurement code is copied verbatim from PeakHunt (batch42) and the smoke test verifies that with an AST parity check.

## Example

Demo media: three 2 second WAV tones generated with ffmpeg aevalsrc at amplitudes 0.99, 0.5, and 0.25 (peaks near -0.1, -6.0, and -12.0 dBFS).

Command:

```
python3 peak_budget.py demo-media
```

Actual output:

```
PeakBudget report
Folder: demo-media
Ceiling: -1.0 dBFS
Files measured: 3
Files over ceiling: 1
Peak reduction is a ceiling fix, not loudness normalization: each over-ceiling file would be turned down by one fixed gain so its peak fits the ceiling.
Measure only: no files are written or modified. Fix commands below are printed, never run.

demo-loud.wav: peak -0.1 dBFS, reduction 0.9 dB
  ffmpeg -i "demo-media/demo-loud.wav" -af volume=-0.9dB "demo-media/demo-loud-fixed.wav"
demo-medium.wav: peak -6.0 dBFS, reduction 0.0 dB
demo-quiet.wav: peak -12.0 dBFS, reduction 0.0 dB
```

## Errors

A missing folder, a folder with no media files, or a missing ffmpeg or ffprobe each produce one clean error line and a nonzero exit. No tracebacks.

## Smoke test

```
python3 smoke_test.py
```

Generates its own tones at known amplitudes, checks measured peaks and reductions within 0.2 dB, checks the over ceiling count, checks that under ceiling files report exactly 0.0 and get no fix command, checks the clean error paths, and checks AST parity of the copied measurement functions against peak_hunt.py.
