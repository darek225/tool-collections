# GitGhost

GitGhost finds stale local branches across your git repos so you can clean them up with confidence. For every local branch in every repo it finds, it reports the last commit date of the branch tip, the age of the branch, whether it is merged into the default branch, ahead and behind counts against the default branch, and whether its upstream is configured and still present locally. Branches older than the threshold (90 days by default) are flagged STALE.

Who it is for: any developer whose projects folder has accumulated months of forgotten feature branches and who wants one read-only scan that says which branches are old, which are already merged, and which still hold unmerged work. It is a single file Python 3 tool, standard library only, and it shells out to git for reading only: no fetch, no checkout, no deletes.

## Worked example

The sample folder `sample-repos/` in this directory holds one git repo with three branches: `main`, a `fresh-fix` branch from 2026-12-01, and an `old-feature` branch whose tip is dated 2026-06-01. Run, with the reference date pinned so the ages are reproducible:

```bash
python3 git_ghost.py sample-repos --today 2026-12-12
```

Output:

```text
GitGhost 0.1.0
Scan path: /home/hatch/workspace/overnight-tools/batch17/git-ghost/sample-repos
Today: 2026-12-12
Stale threshold: 90 days
Read-only: no fetch was done. Remote state is whatever the local refs say.
Sort: grouped by repo, branches oldest first within each repo.

Repo: /home/hatch/workspace/overnight-tools/batch17/git-ghost/sample-repos/repo-a
Default branch: main
  old-feature | date=2026-06-01 | age=194d | merged=no | ahead=1 behind=1 | upstream=- | has_upstream=no | gone=n/a | STALE
  main | date=2026-11-01 | age=41d | merged=yes | ahead=0 behind=0 | upstream=- | has_upstream=no | gone=n/a
  fresh-fix | date=2026-12-01 | age=11d | merged=no | ahead=1 behind=0 | upstream=- | has_upstream=no | gone=n/a

Summary:
Repos scanned: 1
Branches total: 3
Stale branches: 1
```

The `old-feature` branch is flagged STALE at 194 days old, and its merged=no with ahead=1 says it still holds one commit that `main` does not.

## Usage

```
python3 git_ghost.py <path> [--days N] [--today YYYY-MM-DD]
```

- `<path>` is a single repo or a root containing repos.
- `--days N` sets the stale threshold in days. Default is 90. A branch is flagged STALE when its age is greater than the threshold.
- `--today YYYY-MM-DD` sets the date ages are measured against. Default is the actual current date. It exists mainly so tests and reports are reproducible.

Scan rule: the path itself is scanned if it is a repo, and every immediate child directory of the path that is a repo is also scanned. Child directories that are not repos are skipped, and the scan does not recurse deeper than those immediate child directories.

Sort rule: output is grouped by repo, and branches are sorted oldest first within each repo.

## What each branch line reports

- Branch name.
- Last commit date: the committer date of the branch tip commit.
- Age in days, measured against `--today`.
- Merged status against the default branch.
- Ahead and behind counts against the default branch, from `git rev-list --left-right --count`, where computable. Ahead is commits the branch has that the default branch does not, and behind is commits the default branch has that the branch does not.
- Upstream: the configured upstream short name, or `-` when none is configured, plus `has_upstream` and a `gone` flag. `gone=yes` means an upstream is configured but that upstream ref does not exist locally.

## Default branch and merged rules

Default branch rule: the default branch is the branch that `refs/remotes/origin/HEAD` points at, if that ref is present. Otherwise it is `main` if a local `main` branch exists, otherwise `master` if a local `master` branch exists, otherwise unknown.

Merged rule: a branch counts as merged when `git merge-base --is-ancestor <branch> <default>` succeeds, meaning the branch tip is an ancestor of the default branch. The default branch itself reports merged as yes, with ahead 0 and behind 0.

## Read-only guarantee

GitGhost is read-only. It only runs read-only git commands: `for-each-ref`, `log -1`, `rev-list`, `merge-base --is-ancestor`, `symbolic-ref`, `rev-parse`, `show-ref`, and `config` style reads through `for-each-ref` upstream fields. It never deletes, checks out, fetches, or modifies anything, and it makes no network calls.

No fetch is done. Remote state in the report is whatever the local refs say, which may be out of date relative to the actual remote.

## Exit codes

- 0: the scan completed, even if stale branches were found.
- 2: a usage error, such as a missing path, a path that does not exist, an invalid flag value, or a path that is not a repo and has no repos under it.

Errors print one plain line to stderr, with no traceback.

## Smoke test

```
python3 smoke_test.py
```

The smoke test builds fixture repos in a temporary directory, using `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE` to place branch tips at known dates relative to a fixed `--today` of 2025-06-01. It covers a merged stale branch, an unmerged fresh branch, an unmerged stale branch, exact ahead and behind counts, root scan mode across both fixture repos, single repo mode, a custom threshold, and usage error exit codes.

Current result: 40 of 40 assertions passed.

## Real run

Date of run: 2026-12-12.

A full root scan of `~/workspace` was attempted first. It ran for over three minutes without finishing, because the workspace holds many large repo worktrees, so the run was stopped and the real run was scoped to a named subset instead: `~/workspace/repos`, scanned with the default 90 day threshold and `--today 2026-12-12`.

Scoped real run results:

- Repos scanned: 73
- Branches total: 73
- Stale branches: 14
- Stalest branch: repo `carbonyl` at `~/workspace/repos/carbonyl`, branch `main`, last commit date 2023-02-26, age 1385 days

Spot check: running `git log -1 --format=%ci main` by hand in `~/workspace/repos/carbonyl` returned `2023-02-26 22:31:10 +0100`, which matches the 2023-02-26 date the tool reported for that branch.

## Known limits

- The scan only looks at the given path and its immediate child directories. Repos nested deeper are not found.
- Ages use the committer date of the tip commit only. A branch with recent activity that is not at the tip is measured by its tip, not by its newest commit anywhere in its history.
- Ahead and behind counts, and merged status, are reported as unknown or blank when there is no default branch to compare against, or when git cannot compute them.
- Upstream and gone status reflect local refs only. Because no fetch is done, a branch deleted on the remote will not show as gone until the local remote tracking refs are updated by some other tool.
- Bare repos and repos with no local branches report no branches.
- Large workspaces with many big repos can be slow to scan, since each branch costs several git calls. Scope the scan to a subset directory when a full root scan is too slow.
