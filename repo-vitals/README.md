# RepoVitals

RepoVitals is a pre-flight health report for a local git repo before a release. It checks the working tree, tags, README, LICENSE, .gitignore, test files, and the largest tracked files, then prints a verdict driven by stated rules. It is a single Python 3 file, `repo_vitals.py`, uses only the standard library, and drives the git CLI via subprocess in list form (never `shell=True`). Nothing is installed and nothing is sent anywhere.

## How to run

```
python3 repo_vitals.py [REPO_PATH] [--html PATH]
```

- `REPO_PATH`: the repo to check. Default is the current directory.
- `--html PATH`: where to write the HTML report. Default is `repovitals-report.html` in the current directory.

If the path is not a git repo (or is not a directory, or git is not available), RepoVitals prints a clean error to stderr and exits nonzero, with no traceback.

## Checks

1. Working tree state from `git status --porcelain`: counts of staged entries, unstaged entries, and untracked entries. Clean means zero total.
2. Last tag (`git describe --tags --abbrev=0`, tolerant of failure) and commits since that tag (`git rev-list --count TAG..HEAD`). If no tags exist, it says so and reports the total commit count instead.
3. Tag count and the latest tag name.
4. README: a README file at the repo root (any case, `.md`/`.rst`/`.txt` or bare), and whether it is non-trivial (more than 200 bytes).
5. LICENSE file present at the root (LICENSE, LICENCE, COPYING, any case or extension).
6. .gitignore present at the root.
7. Test files present: tracked files matching common test patterns (paths containing a `tests/` or `test/` directory, filenames like `test_*.py`, `*_test.py`, `*_test.go`, `*.test.js`, `*.spec.ts`, `smoke_test.py`). Reports the count and up to 5 example paths.
8. Largest tracked files in the working tree: top 10 by byte size (from `git ls-files` plus file sizes on disk), with human-readable sizes.
9. TODO/FIXME count across tracked text files (binaries skipped, scan capped at 2000 files). Info line only, it does not affect the verdict.
10. Branch count (local branches). Info line only, it does not affect the verdict.

The output is a plain terminal summary (repo path, branch, each check, the largest-files table, and the verdict block) plus a one-page HTML report. The HTML is a single self-contained page with inline CSS and no external assets, containing the same checks and verdict.

## Verdict rules

The verdict is computed from exactly these rules, and each failing or noted condition is printed as its own line so the verdict is auditable:

- NOT READY if any of: the working tree has any entries (dirty), OR the README is missing, OR the README is trivial (200 bytes or fewer).
- READY WITH NOTES if not NOT READY and any of: no LICENSE, no .gitignore, no tags, no test files found, zero commits since the last tag.
- READY otherwise.

## Failure semantics

Exit code is 1 if the verdict is NOT READY, and 0 otherwise (READY or READY WITH NOTES). A path that is not a git repo is a clean error and exits nonzero (2), with no traceback and no HTML report verdict. Individual git queries that can legitimately fail, such as `git describe` on a repo with no tags, are tolerated and reported as facts (for example, "no tags exist") rather than treated as errors.

## Real example

Run against the backseat-dev repo (`~/workspace/backseat-dev`), from a scratch directory so the HTML report landed there:

```
python3 repo_vitals.py ~/workspace/backseat-dev
```

Actual output:

```
RepoVitals report
Repo: /home/hatch/workspace/backseat-dev
Branch: main

Checks:
  Working tree: dirty (0 staged, 0 unstaged, 1 untracked)
  Last tag: v0.9.14 (1 commits since tag)
  Tags: 28 (latest: v0.9.14)
  README: README.md (6277 bytes, non-trivial)
  LICENSE: LICENSE
  .gitignore: present
  Test files: 3 found
    - vscode-bridge/test/logic.test.cjs
    - vscode-bridge/test/packaging.test.cjs
    - vscode-bridge/test/sidebar.test.cjs
  Branches (local): 12
  TODO/FIXME markers: 0

Largest tracked files:
      1.6 MB  dist/backseat-0.9.14.vsix
      1.6 MB  dist/backseat-latest.vsix
      1.6 MB  dist/backseat-0.9.13.vsix
      1.6 MB  dist/backseat-0.9.12.vsix
      1.5 MB  vscode-bridge/images/demo.gif
    284.5 KB  dist/backseat-0.9.11.vsix
    232.9 KB  vscode-bridge/images/logo.png
    115.3 KB  vscode-bridge/src/extension.ts
    109.9 KB  dist/backseat-0.9.10.vsix
    109.5 KB  dist/backseat-0.9.9.vsix

Verdict: NOT READY
  NOT READY: working tree is dirty (1 entries: 0 staged, 0 unstaged, 1 untracked)

HTML report: /tmp/repovitals-run/repovitals-report.html
```

The exit code was 1. The verdict is NOT READY for one stated reason: a single untracked entry in the working tree. Everything else in backseat-dev passed, including a non-trivial README, a LICENSE, a .gitignore, 28 tags, and 3 test files.

## Tests

```
python3 smoke_test.py
```

The smoke test builds three fixture git repos in a temp dir (git init, local user.email and user.name set, files committed): (a) a clean repo with a README over 200 bytes, LICENSE, .gitignore, a test file, one tag, and one commit after the tag, asserting verdict READY and exit 0; (b) the same kind of repo with an uncommitted modification, asserting verdict NOT READY and exit 1; (c) a clean tagged repo with no LICENSE, asserting verdict READY WITH NOTES and exit 0. It also asserts the HTML report is created and contains the verdict string for each repo, and that a non-repo path is a clean error with no traceback. It prints PASS or FAIL per check and exits nonzero on any failure. Current result: 14 of 14 checks pass.
