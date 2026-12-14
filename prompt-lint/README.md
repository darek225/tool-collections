# PromptLint

PromptLint runs mechanical checks on a prompt file or system prompt and reports the defects a text scan can actually prove: leftover placeholders, duplicated or empty sections, and file references that point at files which do not exist.

Single Python 3 file, standard library only.

## Run it

```bash
python3 prompt_lint.py FILE_OR_DIR [FILE_OR_DIR ...]
python3 prompt_lint.py --paste
```

Pass files, or folders (scanned recursively for `.md` and `.txt`). Exit code is 1 when anything is reported, 0 when clean, so it can gate a commit or a publish step.

## Paste mode

When the prompt exists only as text (copied out of a chat, a web form, or another tool), lint it without saving a file first:

```bash
python3 prompt_lint.py --paste
```

Paste the text, end with Ctrl-D (Ctrl-Z then Enter on Windows), or pipe it: `some-command | python3 prompt_lint.py --paste`. Passing `-` as the only argument does the same thing. Placeholder and structure checks run exactly as in file mode, with the same exit codes. File references are the one difference: pasted text has no folder to resolve them against, so they are never missing-file findings in this mode. They are counted and reported as one skipped line, for example `Skipped: 1 file reference(s) not checked in paste mode (no folder to resolve them against)`, and the summary reads `Summary: 1 pasted text checked, ...`.

Pasting the bundled `sample-prompt.md` text (instead of passing the file) reports the same TODO, bracket placeholder, duplicate section, and empty section findings, exits 1, and turns the `` `missing-guide.md` `` missing-file finding into the skipped line above: 4 findings, 1 skipped reference.

## What it checks

- **Placeholders.** Whole-word `TODO`, `FIXME`, and `TBD` markers; bracket placeholders like `[insert your audience here]` and `[COMPANY NAME]`; angle placeholders like `<your name>`; `{{ template }}` variables; lorem ipsum. Template variables are flagged "in case it is never filled at runtime": if your system fills them on purpose, that line is yours to ignore.
- **Structure.** The same Markdown section header used twice in one file, and sections whose header is followed by no content.
- **Missing files.** Backtick-quoted paths and local Markdown link targets, resolved relative to the prompt file's own folder. If the prompt tells an agent to read a file, this checks the file is actually there.

Fenced code blocks are treated as examples and skipped. Prompts quote placeholder syntax on purpose inside them, and flagging teaching examples would make the tool cry wolf.

## What it deliberately does not check

Contradictions, instructions that cancel each other out, and undefined terms are real prompt defects, but no text scan can judge what a sentence means. PromptLint claims nothing there. It proves the mechanical defects and leaves meaning to a human read.

One more limit, stated plainly: file references are resolved next to the prompt file. A prompt that points at files in a separate working folder will get missing-file findings for them. That is the rule working as documented, and the reader decides which findings are real.

## Example

Real output from running it on files on this machine:

```text
$ python3 prompt_lint.py ~/AGENTS.md ~/SOUL.md
/home/hatch/AGENTS.md: 10 finding(s)
  line 44   [missing-file] references 'setup-rea-browser.sh', not found next to this file
  line 99   [missing-file] references 'dist/backseat-latest.vsix', not found next to this file
  ...
Summary: 2 file(s) checked, 1 with findings, 10 total findings
```

Both findings above were checked by hand: AGENTS.md does tell the reader to run `setup-rea-browser.sh`, and that script is not in the home folder. SOUL.md came back clean. A wider run over a folder of 476 skill and prompt files reported 669 findings, most of them missing-file references, including files some skills create in a working folder at runtime. Those are the documented limit above, not 669 broken prompts.

## Smoke test

```bash
python3 smoke_test.py
```

Builds two fixtures: a prompt with one planted defect per rule (all seven must be reported, exit 1) and a clean prompt whose references point at a real file and whose placeholder syntax sits inside a code block (zero findings, exit 0). Prints PASS when both behave.
