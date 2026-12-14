# WorktreeCensus

WorktreeCensus prints one row per git worktree in a repository: the
path, the branch (or `detached`), the date of the last commit on that
tree's HEAD, the age in days, the dirty state, and a STALE flag when
the HEAD is older than a threshold. A summary at the end counts the
worktrees, splits branch checkouts from detached ones, counts the
dirty and stale trees, and names the single oldest tree.

It is the companion to GitGarden: GitGarden censuses branches,
WorktreeCensus censuses the trees themselves. A forgotten worktree
can hold the only copy of a change; this is the report that finds it
before anyone prunes blind.

It is read-only, and that is the product. WorktreeCensus never prunes,
removes, adds, fetches, checks out, or writes anything to the repo.
Stale, locked, prunable, and missing trees are reported as facts for
a human to act on; the tool itself never acts.

## The read-only guarantee

The tool runs only these git commands, all in list form through
Python's subprocess module, never with a shell:

- `git -C <repo> rev-parse --is-inside-work-tree`
- `git -C <repo> worktree list --porcelain`
- `git -C <path> log -1 --format=%cs` (per worktree)
- `git -C <path> status --porcelain` (per worktree)

Nothing else. No `worktree prune`, no `worktree remove`, no fetch,
no checkout, no writes of any kind. The smoke test proves it: the
fixture repo's `git worktree list --porcelain` output is
byte-identical before and after a run.

## Usage

```
python3 worktree_census.py <repo-path> [--stale-days N] [--today YYYY-MM-DD]
```

- `<repo-path>` is any worktree of the repo; the census covers all
  of them.
- `--stale-days` sets the stale threshold, default 90, the same rule
  GitGarden uses. A worktree is stale when its HEAD commit is older
  than the threshold.
- `--today` fixes the reference date for ages, for tests and demos.
  Default: the real today.

The demo in this folder was produced with:

```
python3 worktree_census.py ~/workspace/darekanderson-site --today 2026-12-12
```

## Rules and edge cases

- The HEAD date is the committer date of the tip commit on that
  worktree's HEAD, read with `git log` inside that tree.
- A detached HEAD worktree is listed as `detached` and aged by its
  commit's own date. It is never forced into a branch reading.
- Dirty state is the count of changed and untracked entries from
  `git status --porcelain` in that tree: `clean`, or `N uncommitted`.
- Bare entries are marked `bare` and get no dirty check (there is no
  working tree to check). Locked entries are listed and marked
  `locked`. Prunable entries are listed and marked `prunable`; the
  tool reports them and never prunes them.
- A worktree whose path no longer exists is marked `missing`; its
  log and status are skipped and its date reads `unknown`.
- A per-tree log or status failure marks that row `error` and the
  census carries on. One bad tree never kills the report.
- The summary names the single oldest tree by HEAD age, with its
  branch and last commit date.

## Demo

`sample-report.txt` is a real run against
`~/workspace/darekanderson-site` with `--today 2026-12-12`. It took
about two and a half minutes, because the repo has 361 worktrees and
each one gets its own log and status call. Headline facts: 361
worktrees, 124 on a branch and 237 on a detached HEAD, 14 dirty,
0 stale at the 90 day threshold, and the oldest tree is
`darekanderson-site-v2` on branch `v2/hub-rooms`, last commit
2026-10-15, 58 days before the reference date. The size is the
story: nobody holds 361 checkouts in their head, which is exactly
what the census is for.

## Files

- `worktree_census.py`: the tool, single file, Python 3 standard
  library only.
- `smoke_test.py`: builds a fixture repo with scripted commit dates
  (a recent main tree, a stale linked worktree with one planted
  dirty file, and a detached worktree), asserts every row's branch,
  date, age, dirty count, and stale flag exactly, asserts the
  summary counts, and asserts the worktree list is unchanged after
  the run. 25 checks.
- `sample-report.txt`: the demo run described above.
