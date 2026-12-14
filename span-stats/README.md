# SpanStats

SpanStats measures how a media sequence drifts out of its starting band, its excursions, steps, and outlier stretches.

SpanStats is a data and statistics tool for anyone with a folder of audio or video files whose loudness should stay near where it started: podcast episodes, field recordings, broadcast segments, or a batch of mixes. It measures each file's integrated loudness with ffmpeg, works out the steps between consecutive files, and describes the sequence in plain numbers: how many excursions left the starting band, how long they lasted, what share of the sequence they took, how the in-band runs inside the span look, and which outlier excursions are freaks. It reports only; it never modifies any media file.

SpanStats consolidates 60 earlier single-job tools (the Excursion, InSpan, OutlierStep, and OutlierLength families, batches 81 to 153) into one program. Every absorbed tool is one flag combination of the interface below, and `--variant SLUG` selects any absorbed tool directly by its original slug. The default run, with no optional flags, reproduces the ExcursionShare report exactly.

## Requirements

- Python 3.12, standard library only.
- ffmpeg on PATH (developed against ffmpeg 8.1.2). Each file is measured with `ffmpeg -nostats -i <file> -vn -af ebur128 -f null -` and the last Integrated loudness I value is used.

## How to run

```
python3 span_stats.py PATH [options]
```

`PATH` is a folder of media files (a single media file is also accepted). Files are measured in filename order. Supported extensions: mp3, m4a, wav, flac, ogg, oga, opus, mp4, mkv, mov, webm, aac.

Options:

- `--subject excursion|span|run|step|length`: what is measured. `excursion` is excursions away from the start band, `span` is the wander span from the first excursion's start step through the last excursion's end step, `run` is the in-band runs inside the span, `step` is the steps of outlier excursions, and `length` is the lengths of outlier excursions. Default `excursion`.
- `--framing plain|in-span|outlier|in-span-outlier`: which subset is framed. `plain` is the whole record, `in-span` restricts to inside the span, `outlier` restricts to outlier excursions, and `in-span-outlier` is the outlier runs inside the span. Default `plain`.
- `--stat share|median|iqr|average|census|peak|wait|span|streak|wander|runs|outliers`: the statistic printed on top of the base census. Default `share`.
- `--denominator span|record`: the share denominator. `span` is the span length in steps; `record` is the whole record, all computed steps. Default `record`.
- `--variant SLUG`: select an absorbed tool directly by its original slug, for example `excursion-share` or `outlier-step-median`. Overrides the four flags above.
- `--tolerance LU` / `--flat-tolerance LU`: the tolerance band around the start level, in LU. A file whose rounded LUFS deviates from the start level by more than this is outside the band. Default 0.5. The two spellings mean the same thing; `--flat-tolerance` is the family alias.
- `--out FILE`: write the report to a file instead of stdout.

Not every combination of the four flags corresponds to an absorbed tool. An invalid combination exits 2 with a clean `error:` line naming the combination; the valid combinations are the 60 rows in the variant mapping summary below and in full in EQUIVALENCE.md.

## How it works

The start level is the first measured file's LUFS, on the printed 1-decimal value. Steps are computed between consecutive files where both measured, on the 1-decimal rounded LUFS values (each LUFS rounded to 1 decimal first, then subtracted), and numbered in computed order starting at 1. An excursion is a maximal run of consecutive measured files outside the tolerance band. Its length is the count of computed steps from its start step through its end (return) step inclusive; for an excursion that never returns, the count through the last computed step. A failed file breaks the step sequence: no step is computed across it, any open excursion ends at the break, and the two sides count as separate excursions. Levels after a break are still compared against the original start level. Outlier excursions are the excursions fenced by the quartile rule of the relevant parent distribution, exactly as each original tool defined them; each report states its own counting rule in full at the top.

Exit codes: 0 on any completed report, including a report where at least one file failed measurement; 2 on a usage error such as a missing folder, an empty folder, a bad tolerance value, or an invalid flag combination. Usage errors print one clean `error:` line on stderr, with no traceback.

## Variant mapping summary

The 60 absorbed tools map onto the flag surface as follows (full table in EQUIVALENCE.md):

- Excursion family (subject `excursion`, framing `plain`): share (the default), peak, wait, span, census, median, iqr, outliers; plus framing `outlier` share at denominator `record` (ExcursionOutlierShare) and `span` (ExcursionOutlierSpanShare).
- Span family (subject `span`, framing `in-span`): streak, share, wander, runs; plus framing `in-span-outlier` share at denominator `span` (InSpanOutlierSpanShare).
- Run family (subject `run`, framing `in-span`): census, median, iqr, outliers; plus framing `in-span-outlier` share (InSpanRunOutlierShare).
- Step family (subject `step`): framing `outlier` gives share, average, median, iqr, census at denominator `record`, and share, average, median, iqr, census at denominator `span`. Framing `in-span-outlier` gives the same five statistics at both denominators.
- Length family (subject `length`): framing `outlier` gives median, census, iqr, average, share at denominator `record`, and share, iqr, median, average, census at denominator `span`. Framing `in-span-outlier` gives average, median, share, iqr, census at denominator `record`, and share, census, average, iqr, median at denominator `span`.

## Real example

The `demo-media/` folder holds 9 numbered wav tones planting two excursions, one peaking about +12 LU above the start level and one about +6 LU, both returning. Running:

```
python3 span_stats.py demo-media
```

gives (this is the shipped `sample-report.txt`, byte-identical to a fresh run):

```
ExcursionShare report
Counting rule: total steps is the number of computed steps. Out-of-band steps is the sum of the excursion lengths, where an excursion length is the count of computed steps from the excursion start step through its end step inclusive. In-band steps is total steps minus out-of-band steps. The out-of-band share is out-of-band steps divided by total steps, times 100, to 1 decimal. The longest excursion share is the longest excursion length divided by total steps, times 100, to 1 decimal. Shares are rounded independently and never adjusted. A failed file breaks the step sequence: no step is computed across it, so its adjacent steps count in neither total.
Total steps: 8
Out-of-band steps: 5
In-band steps: 3
Out-of-band share: 62.5 percent
Longest excursion: 3 steps
Longest excursion share: 37.5 percent
Steps: 8 total
Start level: -57.1 LUFS (01.wav)
Excursion count: 2
Excursion 1: start step 2, end step 4 (return), length 3 steps, peak deviation 12.0 LU at 04.wav, files 03.wav to 04.wav
Excursion 2: start step 6, end step 7 (return), length 2 steps, peak deviation 6.0 LU at 07.wav, file 07.wav
Tolerance: 0.5 LU
Method: ffmpeg ebur128 integrated loudness (ffmpeg -nostats -i <file> -vn -af ebur128 -f null -)
```

The report continues with the full method note, the per-file listing with each step, and a summary line: `Summary: 9 measured, 0 failed, 8 steps. Excursions: 2. Out-of-band steps: 5 of 8 steps, 62.5 percent. Longest excursion: 3 steps, 37.5 percent of all steps.` Of the 8 steps, 5 were spent out of band: excursion 1 runs from step 2 to step 4 and peaks 12.0 LU above the start level of -57.1 LUFS, and excursion 2 runs from step 6 to step 7 and peaks 6.0 LU above it.

More examples:

```
python3 span_stats.py demo-media --subject step --framing outlier --stat median
python3 span_stats.py demo-media --subject length --framing in-span-outlier --stat census --denominator span
python3 span_stats.py demo-media --variant outlier-step-span-share --tolerance 1.0 --out report.txt
```

## Files

- `span_stats.py` - the tool, single-file Python 3, standard library only plus ffmpeg subprocess calls.
- `smoke_test.py` - run `python3 smoke_test.py` to verify the unified option surface; it generates its own tiny fixtures with ffmpeg.
- `demo-media/` - nine ffmpeg-generated wav tones planting two returning excursions. The product's canonical sample input.
- `sample-report.txt` - the output of the default example command above, byte-identical to a fresh run.
- `EQUIVALENCE.md` - the full 60-tool mapping table and the byte-for-byte equivalence results.
- `RELEASE_NOTES.md`, `X_POST.md` - release notes and the announcement draft.
