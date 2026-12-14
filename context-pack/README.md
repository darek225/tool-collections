# ContextPack

Pack a codebase into one LLM-ready context file, with a manifest of what was included and what was skipped.

![Terminal demo of a ContextPack run](assets/demo.png)

## Run it

No install. Python 3.8 or newer, standard library only.

```
python3 contextpack.py <repo> --budget 100k
```

That writes two files into the repo root by default:

- `context.md`: each included file under a header with its repo relative path, in a fenced code block.
- `manifest.txt`: included files with token counts and a total, plus skipped files with reasons.

Options:

- `--budget <tokens>`: token budget, estimated as chars/4. Plain integer or k/m suffix, for example `100k` or `1m`. Default 100000.
- `--out <dir>`: output directory. Default is the repo root.

## Example

Fixture repo used here: `app.py`, `src/helpers.py`, `notes.md`, a `.gitignore` with `*.log`, plus `debug.log` and `logo.png`. Real run, captured 2026-12-12:

```
$ python3 contextpack.py demo-fixture --budget 100k --out demo-out
ContextPack complete
  Files included: 4
  Files skipped:  2
  Tokens:         49 / 100000 budget
  Context:        demo-out/context.md
  Manifest:       demo-out/manifest.txt
```

Excerpt from the actual `manifest.txt` from that run:

```
ContextPack manifest
Root: /tmp/demo-fixture
Budget (tokens): 100000

Included:
.gitignore             2
src/helpers.py        12
notes.md              14
app.py                21

Total included tokens: 49
Files included: 4

Skipped:
debug.log  gitignored
logo.png   binary
Files skipped: 2
```

A larger real run, on a local repo with a 20000 token budget, included 26 files at 16923 estimated tokens and skipped 29 files. The manifest total stayed under the budget.

## What it does

- Walks the tree respecting `.gitignore`. Supported subset: exact names, simple globs, directory patterns (trailing `/`), leading `/` anchoring, `!` negation, comments, and blank lines. Only the root `.gitignore` is read. `.git` is always skipped.
- Skips binary files, by extension and by a NUL byte content check, and files over 1,000,000 bytes.
- Estimates tokens per file as chars/4, rounded up.
- Sorts candidate files by size, smallest first, so the budget covers the most files, and includes files until the token budget runs out. Files that do not fit are listed as over budget.
- User errors print one line to stderr and exit nonzero, with no traceback: missing path, path that is not a directory, negative budget, and an output location that cannot be written.

## Symlinks

Symlinks are not followed out of the packed tree.

- A symlink to a file outside the tree is skipped and listed in the manifest as `symlink outside tree (not followed)`.
- A symlinked directory is skipped and listed as `symlink (not followed)`.
- A symlink to a file inside the tree is packed like a regular file.

## Requirements

- Python 3.8 or newer.
- No third party packages. Standard library only.

## Smoke test

```
python3 smoke_test.py
```

It builds a fixture tree with a `.gitignore` and binary files, runs the tool against it, and prints PASS or FAIL. It checks gitignore exclusion, binary skip, and that the manifest total respects a small test budget.

## License

MIT.
