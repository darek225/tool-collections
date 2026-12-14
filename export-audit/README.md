# ExportAudit

ExportAudit checks that the media files in a folder share one export profile. It probes every media file in the folder with ffprobe, builds the modal profile of the batch (the most common video codec, resolution, fps, and audio value), and flags every file that disagrees with that profile as an outlier. It is meant for catching the one clip in an export batch that came out at the wrong resolution, the wrong frame rate, or with no audio track.

Privacy: ExportAudit reads only the local folder you give it. It makes no network calls.

## How to run

```
python3 export_audit.py FOLDER
```

- `FOLDER`: a folder of media files. Files are scanned by extension (`.mp3`, `.m4a`, `.wav`, `.flac`, `.ogg`, `.mp4`, `.mkv`) and processed sorted by name. Subfolders are not scanned.

Python 3, standard library only, plus ffprobe (from ffmpeg) on PATH.

## What the report shows

- A per-file table: file name, video codec, resolution (WxH), fps, duration in whole seconds, and audio (the audio codec name, or `none` when the file has no audio stream).
- The modal profile: one value per profile field.
- An OUTLIERS section: every probeable file that disagrees with the modal profile on any profile field, with the differing fields listed per file in the form `field: file value vs modal value`.
- An UNPROBEABLE section: every file ffprobe cannot read, with the reason. Unprobeable files are excluded from the modal computation and never crash the run.

## Rules

- Fps comes from the ffprobe `avg_frame_rate`, computed as a float and rounded to 2 decimals. The rounded value is used for both display and comparison.
- Duration is the ffprobe format duration in whole seconds, rounded half up. Duration is reported per file only and is NOT part of the modal comparison.
- Modal rule: for each profile field (video codec, resolution, fps, audio), the modal value is the most common value across probeable files. Ties are broken by the value of the earliest file in name order among those tied.
- Scope: the comparison is inside the folder only. The modal profile comes from the batch itself, so a batch that is uniformly wrong in the same way passes its own audit.

## Exit codes

- `0`: at least one file was probed.
- `1`: no file could be probed (empty folder, or every file unprobeable).
- `2`: usage or input error, such as a missing folder. The error is one clean line on stderr, starting with `error: `.

## Example

The included `demo-media/` folder holds 6 generated clips, each about 2 s: four identical clips (640x360, h264 at 30 fps, aac audio), one 1280x720 clip (`clip-05-720p.mp4`), and one 640x360 clip with no audio (`clip-06-silent.mp4`).

Command:

```
python3 export_audit.py demo-media
```

Output (also saved as `sample-report.txt`):

```
ExportAudit report
Folder: demo-media (6 media files, 6 probed, 0 unprobeable)
Scope: this audit compares files inside this folder only. The modal profile comes from the batch itself, so a batch that is uniformly wrong in the same way passes its own audit.
Modal rule: for each profile field (video codec, resolution, fps, audio), the modal value is the most common value across probeable files. Ties are broken by the value of the earliest file in name order among those tied.
Duration rule: duration is the ffprobe format duration in whole seconds (rounded half up), reported per file only. Duration is not part of the modal comparison.

Per-file table:
  #  Name                Video       Resolution     Fps  Duration  Audio
---  ----                ----------  ----------  ------  --------  -----
  1  clip-01.mp4         h264        640x360      30.00       2s  aac
  2  clip-02.mp4         h264        640x360      30.00       2s  aac
  3  clip-03.mp4         h264        640x360      30.00       2s  aac
  4  clip-04.mp4         h264        640x360      30.00       2s  aac
  5  clip-05-720p.mp4    h264        1280x720     30.00       2s  aac
  6  clip-06-silent.mp4  h264        640x360      30.00       2s  none

MODAL PROFILE:
- video codec: h264
- resolution: 640x360
- fps: 30.00
- audio: aac

OUTLIERS:
- clip-05-720p.mp4: resolution: 1280x720 vs modal 640x360
- clip-06-silent.mp4: audio: none vs modal aac

UNPROBEABLE:
none
```

## Limits

- The audit is relative to the folder, not to an external spec. It cannot tell you the batch should have been 1080p if every file in it is 720p.
- Only the first video stream and the first audio stream of each file are considered.
- Files with no video stream (for example an audio-only file) are reported as unprobeable, with the reason `no video stream found`.
- The folder scan is by file extension and is not recursive.
