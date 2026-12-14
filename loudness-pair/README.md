# LoudnessPair

LoudnessPair aligns two folders of media files by exact filename and compares the integrated loudness of each matched pair. For every filename present in both folders it measures the loudness of the copy in folder A and the copy in folder B, in LUFS, and reports the delta (loudness B minus loudness A, in LU). Files present in only one folder are listed on their own, and files that cannot be measured land in a FAILED section with the reason. It is the tool for questions like "did the re-export come out quieter than the originals, and by how much, episode by episode".

The tool is measure only: it never writes, renames, or modifies any media file.

## How it differs from its siblings

- LoudnessCheck (batch37) measures one set of files against a target loudness. LoudnessPair compares two folders file by file and reports the per-file delta instead.
- PeakPair (batch54) does the same two-folder comparison for peak level in dBFS. LoudnessPair does it for integrated loudness in LUFS, which is the number that decides how loud a file actually sounds overall.

## Usage

```
python3 loudness_pair.py FOLDER_A FOLDER_B [--out FILE]
```

- `FOLDER_A`, `FOLDER_B`: the two folders to compare. Matching is by exact filename, top level only, regular files only. Subfolders are ignored.
- `--out FILE`: write the report to FILE instead of standard output.

Requirements: Python 3 standard library only, plus ffmpeg on PATH.

## Method

Each file's integrated loudness is measured with ffmpeg's ebur128 filter (ffmpeg -nostats -i <file> -vn -af ebur128 -f null -), taking the integrated loudness I value in LUFS from the summary block. The measurement functions (measure_file, parse_integrated_loudness, last_error_line, and the fmt helpers) are copied verbatim from LoudnessCheck (batch37), so LoudnessPair and LoudnessCheck can never disagree about a file's loudness. The smoke test proves the copy with an AST parity check that parses both files and compares the function dumps.

Loudness values print to 1 decimal. The delta is loudness B minus loudness A in LU, printed with its sign to 1 decimal.

## Report rules

- The header names both folders, states that matching is by exact filename, states the method and the counts (matched pairs, only in A, only in B, failed files), and names the file with the largest absolute delta together with its delta.
- The MATCHED table lists each matched pair with its loudness in A, its loudness in B, and the delta, sorted by filename.
- ONLY IN A and ONLY IN B list the filenames found in just one folder.
- FAILED lists every file that could not be measured in either folder, tagged with the folder it failed in and the reason. A matched filename that fails on one side has no MATCHED row.

## Example

Demo media: two folders, demo-a and demo-b, each holding 3 second WAV tones generated with ffmpeg aevalsrc at exact amplitudes. Three episodes are present in both (ep03.wav is planted 4 LU quieter in B), and one file is present only in A.

Command:

```
python3 loudness_pair.py demo-a demo-b
```

Actual output (also saved as sample-report.txt):

```
LoudnessPair report
Folder A: demo-a
Folder B: demo-b
Matching is by exact filename.
Method: ffmpeg ebur128 integrated loudness (ffmpeg -nostats -i <file> -vn -af ebur128 -f null -); the reported value is the integrated loudness I in LUFS. Measurement code copied verbatim from LoudnessCheck (batch37).
Measure only: no files are written or modified.
Delta is loudness B minus loudness A, in LU.
Matched pairs: 3
Only in A: 1
Only in B: 0
Failed files: 0
Largest absolute delta: ep03.wav at -4.0 LU

MATCHED
file      loudness A  loudness B     delta
              (LUFS)      (LUFS)      (LU)
ep01.wav        -9.7        -9.7      +0.0
ep02.wav        -6.7        -8.7      -2.0
ep03.wav        -5.8        -9.8      -4.0

ONLY IN A
only-a.wav
```

This demo run exits 1: ep03.wav is 4.0 LU apart, which is a finding under the rule below. The report itself is complete either way.

## Before and after workflow

The shipped demo folders are a complete before and after story: a set of originals, a re-export that drifted, the pair report that proves it, a gain fix, and the pair report that proves the fix. All three folders sit in this directory: `demo-a` (the originals), `demo-b` (the re-export), and `demo-b-fixed` (the re-export after adjustment).

Step 1, the before report. The demo media are 3 second WAV tones generated with ffmpeg (a sine at a chosen amplitude: `ffmpeg -f lavfi -i "aevalsrc=<amplitude>*sin(2*PI*440*t):d=3:sample_rate=44100" -c:a pcm_s16le ep01.wav`). The re-export was made quieter on two episodes: ep02 by 2 LU and ep03 by 4 LU. Compare the folders:

```
python3 loudness_pair.py demo-a demo-b
```

That is the sample report above: ep01 matches at +0.0 LU, ep02 is -2.0 LU, ep03 is -4.0 LU, largest absolute delta ep03.wav at -4.0 LU, and the run exits 1 because a pair 3.0 LU or more apart is a finding.

Step 2, the adjustment. The report says exactly how far each file is off and in which direction, so the fix is a per-file gain on the B copies, applied with ffmpeg's volume filter into a new folder (the tool itself never modifies media; the fix is yours):

```
mkdir demo-b-fixed
ffmpeg -i demo-b/ep01.wav -af volume=0dB demo-b-fixed/ep01.wav
ffmpeg -i demo-b/ep02.wav -af volume=2dB demo-b-fixed/ep02.wav
ffmpeg -i demo-b/ep03.wav -af volume=4dB demo-b-fixed/ep03.wav
```

Each gain is the negative of that file's reported delta: ep02 was -2.0 LU, so it gets +2 dB; ep03 was -4.0 LU, so it gets +4 dB; ep01 was already matched and is copied through at 0 dB.

Step 3, the after report. Compare the originals against the adjusted copies:

```
python3 loudness_pair.py demo-a demo-b-fixed
```

Actual output:

```
LoudnessPair report
Folder A: demo-a
Folder B: demo-b-fixed
Matching is by exact filename.
Method: ffmpeg ebur128 integrated loudness (ffmpeg -nostats -i <file> -vn -af ebur128 -f null -); the reported value is the integrated loudness I in LUFS. Measurement code copied verbatim from LoudnessCheck (batch37).
Measure only: no files are written or modified.
Delta is loudness B minus loudness A, in LU.
Matched pairs: 3
Only in A: 1
Only in B: 0
Failed files: 0
Largest absolute delta: ep01.wav at +0.0 LU

MATCHED
file      loudness A  loudness B     delta
              (LUFS)      (LUFS)      (LU)
ep01.wav        -9.7        -9.7      +0.0
ep02.wav        -6.7        -6.7      +0.0
ep03.wav        -5.8        -5.8      +0.0

ONLY IN A
only-a.wav
```

Every matched pair now sits at +0.0 LU and the run exits 0. The same three steps work on a real show: folder A is the masters, folder B is whatever a new export, a new encoder, or a platform upload produced, the first report sizes the drift episode by episode, you correct by the reported deltas (in your editor or with ffmpeg as above), and the second report is the verification. The `only-a.wav` file rides along in both reports to show the unmatched listing: a file with no counterpart is named, never silently dropped.

## Exit codes

- 0: clean run. No failed files, and every matched pair is within 3.0 LU.
- 1: a finding. Either one or more files landed in FAILED, or at least one matched pair differs by 3.0 LU or more in absolute delta (a pair that far apart is worth a human look). The full report is still printed.
- 2: usage error, such as a missing folder, two folders with no files at all, a missing ffmpeg, or an unwritable --out file. Each is reported with one clean error line and no traceback.

## Smoke test

```
python3 smoke_test.py
```

Asserts: the AST parity check on the five copied functions against loudness_check.py; a run on the shipped demo pair with per-file loudness within 1.0 LU of values the test measures independently with its own ffmpeg ebur128 run, and deltas within 1.0 LU of the planted gain differences; the only-in-A file listed; the largest absolute delta naming ep03.wav; a corrupt file landing in FAILED for both folders with a reason; --out writing the same report as stdout; and the exit codes on the clean, finding, failed, and usage error paths. 42 assertions.
