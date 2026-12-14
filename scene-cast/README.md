# SceneCast

SceneCast reads a manuscript (one file, or a folder of chapter files) and reports who appears in every scene. For each chapter it splits the body into scenes, then prints a roster per scene: the reported names in that scene with their mention counts. A NAMES section then gives, per name, its total mentions, how many scenes and chapters it is present in, and the full scene list. A FINDINGS section flags extraction mismatches: names that the whole-chapter scan finds in a chapter but that appear in no scene roster of that chapter, because their mentions there live only in frontmatter, fenced code, or dropped wordless segments.

Single file, Python 3, standard library only: scene_cast.py

## How to run

    python3 scene_cast.py <file-or-folder> [--min N]

- The input is a manuscript file, or a folder of chapter files (.md/.txt).
- --min N sets the minimum total mentions (on the whole-chapter scan) for a name to be reported. Default: 3. Names below the minimum are excluded and counted in the report header.
- Exit code 0 on success; findings do not change the exit code. Exit code 2 with one clean error line (no traceback) when no manuscript files are found or when --min is below 1.

## Example

Run from this folder:

    python3 scene_cast.py sample-chapters

Real output (also saved as sample-report.txt):

```text
SceneCast report
Input: sample-chapters
Minimum mentions: 3
Files scanned: 4
Total chapters: 4
Total scenes: 8
Distinct names found: 4
Names below the minimum (fewer than 3 mention(s)): 0
Extraction is heuristic: candidates are capitalized words (length 3 or more, first letter uppercase). Places and capitalized common words can appear. The sheet is a reference to prune, never a verdict.
Scene convention: a line whose entire content, ignoring spaces, is three or more asterisks or exactly ### is a scene break; scenes are the segments between break lines after frontmatter and fenced code removal, and a segment with 0 words is dropped and never counted; a chapter with no breaks is one scene.

SCENE ROSTERS
01-harbor.md scene 1: 2 name(s), 3 mention(s)
  Mara: 2
  Tomas: 1
01-harbor.md scene 2: 2 name(s), 3 mention(s)
  Tomas: 2
  Mara: 1
01-harbor.md scene 3: 2 name(s), 3 mention(s)
  Mara: 2
  Tomas: 1
02-letter.md scene 1: 2 name(s), 3 mention(s)
  Mara: 2
  Tomas: 1
02-letter.md scene 2: 2 name(s), 3 mention(s)
  Tomas: 2
  Mara: 1
03-quiet.md scene 1: 2 name(s), 4 mention(s)
  Mara: 2
  Tomas: 2
04-return.md scene 1: 2 name(s), 3 mention(s)
  Tomas: 2
  Mara: 1
04-return.md scene 2: 2 name(s), 3 mention(s)
  Mara: 2
  Tomas: 1

NAMES
Names reported: 4
1. Mara: 13 mention(s), 8 scene(s), 4 chapter(s)
   scenes: 01-harbor.md scene 1; 01-harbor.md scene 2; 01-harbor.md scene 3; 02-letter.md scene 1; 02-letter.md scene 2; 03-quiet.md scene 1; 04-return.md scene 1; 04-return.md scene 2
2. Tomas: 12 mention(s), 8 scene(s), 4 chapter(s)
   scenes: 01-harbor.md scene 1; 01-harbor.md scene 2; 01-harbor.md scene 3; 02-letter.md scene 1; 02-letter.md scene 2; 03-quiet.md scene 1; 04-return.md scene 1; 04-return.md scene 2
3. Rupert: 3 mention(s), 0 scene(s), 1 chapter(s)
   scenes: none
4. Zelda: 3 mention(s), 0 scene(s), 1 chapter(s)
   scenes: none

FINDINGS
Rupert: present in 02-letter.md (3 mention(s)) but in no scene roster
Zelda: present in 01-harbor.md (3 mention(s)) but in no scene roster
```

In the demo, 01-harbor.md has 3 scenes split by *** breaks and 03-quiet.md has no breaks, so it counts as 1 scene. Zelda appears only in the frontmatter of 01-harbor.md and Rupert appears only inside a fenced code block in 02-letter.md, so both land in FINDINGS: the chapter scan counts them, but no scene roster does.

## Rules

- Extraction: the extraction code (WORD_RE, collect_files, scan) is copied verbatim from CastList. A candidate is a word of length 3 or more whose first letter is uppercase (letters, optionally with an internal apostrophe). Places and capitalized common words can appear. The report is a reference to prune, never a verdict.
- Scenes: the scene functions (strip_frontmatter, strip_fenced_code_blocks, strip_markdown, count_words, count_body_words, is_scene_break) are copied verbatim from SceneLedger. A scene break is a line whose entire content, ignoring spaces, is three or more asterisks or exactly ###. Scenes are the segments between break lines after frontmatter and fenced-code removal; a segment with 0 words is dropped and never counted; a chapter with no breaks is one scene. Scenes are identified as (chapter file name, scene index within that chapter starting at 1).
- Chapters: chapters are the files in collect_files order; a single-file input is exactly 1 chapter. Chapter presence and total mentions use the copied scan() over the whole file text, including frontmatter and fenced code, exactly as CastList does.
- Minimum: a name is reported only when its total mentions (chapter-scan basis) reach --min (default 3). Names below the minimum are excluded from rosters and the NAMES section, and the report header counts them.
- Rosters: per chapter in order, per scene in order, a header line gives the count of reported names and their total mentions in that scene, followed by roster lines sorted by count descending, then name ascending. Only reported names appear in rosters.
- Names order: reported names are sorted by scenes present descending, then total mentions descending, then name ascending.
- Findings: a reported name that is present in a chapter (per the chapter scan) but appears in no scene roster of that chapter is an extraction mismatch, listed with its chapter mention count. Findings do not change the exit code.

## Siblings

ChapterCast rosters names per chapter. SceneLedger counts scenes and scene words per chapter. SceneCast rosters names per scene, one level finer than ChapterCast, and cross-checks the scene rosters against the whole-chapter scan so names stranded in frontmatter or code blocks surface as findings.

## Smoke test

    python3 smoke_test.py

It checks AST parity of the copied extraction functions against CastList and of the copied scene functions against SceneLedger, a temp fixture with planted scene rosters (including a wordless segment between two breaks that is not counted as a scene, and a chapter with no breaks counting as 1 scene), per-name scene and chapter totals, the two mismatch findings (a frontmatter-only name and a fenced-code-only name), a below-minimum name excluded, and the exit 2 paths (missing input, --min 0).
