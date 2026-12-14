# GainStage

GainStage measures the peak level of every media file in a folder and reports the signed gain change each file needs to stage its peak exactly at a target (default -1.0 dBFS). A file under the target gets a positive gain change (turn it up), a file over the target gets a negative one (turn it down), and a file already at the target within the tolerance reports exactly 0.0. For each file needing a nonzero change it prints the ffmpeg command that would apply it. It is measure only: the commands are printed as text and never run, and no media file is ever written or modified.

The gain is computed from sample peaks, not loudness. Each file gets one fixed gain so its loudest sample lands on the target. That says nothing about how loud the file sounds overall, and it does not change the balance inside a file.

## How it differs from its siblings

- PeakBudget (batch45) only ever reduces gain: it reports the reduction needed to fit files under a ceiling and never turns anything up. GainStage stages in both directions, up and down, to land each peak on the target.
- ExportLevels (batch50) only reports a peak table for a folder of exports; it computes no gain change and prints no fix commands. GainStage starts from the same kind of peak measurement and turns it into a per file staging plan.

## Usage

```
python3 gain_stage.py <folder> [--target DBFS] [--tolerance DB]
```

- `<folder>`: folder of media files to measure. The scan is non recursive and covers common audio and video extensions (mp3, m4a, wav, flac, ogg, opus, mp4, mov, mkv, webm, and similar).
- `--target`: target peak in dBFS. Default is -1.0 dBFS. Must be finite and at or below 0.
- `--tolerance`: a file whose needed gain change is within this many dB of zero counts as already at target and reports 0.0. Default is 0.1 dB.

Requirements: Python 3 standard library only, plus ffmpeg and ffprobe on PATH. Peaks are measured with ffmpeg astats per frame (astats=metadata=1:reset=1 with ametadata printing lavfi.astats.Overall.Peak_level); the file peak is the maximum per frame value. The measurement code is copied verbatim from PeakHunt (batch42) and the smoke test verifies that with an AST parity check.

## Report rules

- The header states the target, the tolerance, that gain is computed from sample peaks and not loudness, and the counts of files needing gain up, gain down, at target, unstageable, and failed.
- Rows are ranked by gain change, largest first.
- A silent file (peak -inf) has no peak to stage. It is listed in an UNSTAGEABLE section, never crashed on and never given a gain change.
- A file that fails to probe or measure is listed in a FAILED section with the reason, never silently skipped and never a traceback.

## Example

Demo media: four 2 second WAV files generated with ffmpeg. Three are aevalsrc tones at amplitudes 0.3, 0.99, and 0.8912509381337456 (peaks near -10.5, -0.1, and -1.0 dBFS); the fourth is digital silence.

Command:

```
python3 gain_stage.py demo-media
```

Actual output:

```
GainStage report
Folder: demo-media
Target: -1.0 dBFS
Tolerance: 0.1 dB
Gain is computed from sample peaks, not loudness: each file gets one fixed gain so its loudest sample lands on the target. Positive gain turns a file up, negative gain turns it down.
Measure only: no files are written or modified. Staging commands below are printed, never run.
Files needing gain up: 1
Files needing gain down: 1
Files at target: 1
Unstageable files: 1
Failed files: 0

demo-quiet.wav: peak -10.5 dBFS, gain change 9.5 dB
  ffmpeg -i "demo-media/demo-quiet.wav" -af volume=9.5dB "demo-media/demo-quiet-staged.wav"
demo-target.wav: peak -1.0 dBFS, gain change 0.0 dB
demo-loud.wav: peak -0.1 dBFS, gain change -0.9 dB
  ffmpeg -i "demo-media/demo-loud.wav" -af volume=-0.9dB "demo-media/demo-loud-staged.wav"

UNSTAGEABLE
demo-silent.wav: peak -inf dBFS, unstageable (digital silence has no peak to stage)
```

## Exit codes

- 0: clean run, no failed files.
- 1: one or more files failed to probe or measure (they are listed in the FAILED section).
- 2: usage error, such as a missing folder, a folder with no media files, an invalid target or tolerance, or a missing ffmpeg or ffprobe. Each is reported with one clean error line and no traceback.

## Smoke test

```
python3 smoke_test.py
```

Generates its own tones at known amplitudes, checks measured peaks and signed gain changes within 0.2 dB (a file under target gets the right positive gain, a file over target gets the right negative gain), checks that a file at target within tolerance reports exactly 0.0, checks that a silent file is unstageable and a corrupt file lands in FAILED with a reason, checks the exit codes, checks the clean error paths, and checks AST parity of the copied measurement functions against peak_hunt.py.
