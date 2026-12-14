# GitGarden

GitGarden prints a branch hygiene report for a local git repository:
every branch with its last commit date, age in days, whether it is
merged into a base branch, and a stale flag, plus the uncommitted
change count, the stash count, and a short list of prune candidates.

It is read-only, and that is the product. GitGarden never deletes,
prunes, fetches, checks out, or writes anything to the repo. Prune
candidates are printed with the exact manual command a human could
run; the tool itself never runs it.

## The read-only guarantee

The tool runs only these git commands, all in list form through
Python's subprocess module, never with a shell:

- `git rev-parse --is-inside-work-tree`
- `git symbolic-ref --short HEAD`
- `git branch --format=...` (branch names and last commit dates)
- `git branch --merged <base> --format=...`
- `git status --porcelain`
- `git stash list`

Nothing else. No fetch, no checkout, no branch -d, no gc, no writes
of any kind. The smoke test verifies the fixture repo is byte-for-byte
unchanged in branch list and stash after a run.

## Usage

```
python3 git_garden.py [REPO] [--base BRANCH] [--stale-days N] [--today YYYY-MM-DD]
```

- `REPO` defaults to the current directory.
- `--base` names the branch merged checks run against. Default: the
  repo's current branch (HEAD). The report prints which base was used.
- `--stale-days` sets the stale threshold, default 90. A branch is
  stale when its last commit is older than the threshold.
- `--today` fixes the reference date for ages, for tests and demos.
  Default: the real today.

The demo in this folder was produced with:

```
python3 git_garden.py ~/workspace/backseat-dev --today 2026-12-12
```

## Rules

- The branch table marks the current branch with `*`.
- Merged means the branch tip is reachable from the base branch,
  exactly what `git branch --merged <base>` reports.
- PRUNE CANDIDATES are branches that are BOTH merged AND stale. That
  intersection is the only safe prune set, so it is the only list that
  carries a delete command, and the command is printed for a human to
  run by hand: `git branch -d <branch>`.
- Stale but unmerged branches go in a separate REVIEW list. They are
  not prune candidates.
- The base branch itself is never a candidate in either list.
- Uncommitted changes are the count of changed and untracked entries
  from `git status --porcelain`. Stashes are the count of entries
  from `git stash list`.

## Known limit: squash merges

Merged is judged by the ancestor rule. A branch that was merged with
a squash merge lands on the base as a new commit, so the branch tip
is not an ancestor and reads as unmerged here even though its work is
in. Treat unmerged as a prompt to look, not a verdict.

## Demo

`sample-report.txt` is a real run against `~/workspace/backseat-dev`
with `--today 2026-12-12`. Headline facts: 12 branches, base branch
`main`, 8 branches merged into main and 4 not, newest branch activity
2026-10-26 (47 days before the reference date), nothing stale at the
90 day threshold, so zero prune candidates and zero review entries,
1 uncommitted changed or untracked entry, and 0 stashes.

## Files

- `git_garden.py`: the tool, single file, Python 3 standard library only.
- `smoke_test.py`: builds a fixture repo with scripted commit dates
  and asserts the exact stale set, merged flags, prune list, review
  list, stash count, and uncommitted count.
- `sample-report.txt`: the demo run described above.
