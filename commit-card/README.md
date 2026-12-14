# CommitCard

CommitCard prints a weekly activity card for a local git repo. It is a
single Python file, uses only the standard library, drives the git CLI
with list-form subprocess arguments (never a shell), and is read-only:
it changes nothing in the repo.

## Usage

```
python3 commit_card.py [REPO] [--days 7|30] [--html out.html]
```

- `REPO` defaults to the current directory.
- `--days` selects the window, 7 or 30 (default 7).
- `--html PATH` also writes a one-page HTML version of the same card.

If the path is not a git repo, the tool prints a clean error and exits
non-zero, with no traceback.

## What the card shows

- Totals for the last 7 days and the last 30 days, plus the selected
  window total.
- Commits per day over the selected window.
- Commits by author.
- Commits by conventional type where prefixes exist: feat, fix, docs,
  chore, refactor, test, perf, build, ci, style. Commits with no
  recognised prefix count in a bucket labelled other/unprefixed.
- Most-changed files (top 10) over the window, counted by how many
  commits touched each file.
- A text bar chart of commits per day, one `#` per commit.

Output ordering is deterministic: authors and files sort by count
descending, then by name ascending. Types use the same sort.

## Window rule and timezone

The report states the timezone and the date range it read. Day
boundaries are local-time calendar dates, using the machine local
timezone. For a window of N days, a commit counts if its committer date
in local time falls on or after the calendar date N days before today
and on or before today. So a commit exactly 7 days ago counts in the
7-day window, a commit exactly 30 days ago counts in the 30-day window,
and a commit 31 days ago counts in neither window.

## Real example

Run on 2026-12-13 against `~/workspace/animal-versus-shorts` with
`--days 7` (full output in `real-run.txt`, machine local timezone UTC):

- Last 7 days: 14 commits.
- Last 30 days: 57 commits.

Hand check: these numbers were verified independently of the tool
before being quoted here. A manual count,
`git -C ~/workspace/animal-versus-shorts log --since="2026-12-06T00:00:00+00:00" --oneline | wc -l`,
returned 14 for the 7-day window, matching the tool. The same manual
method with `--since="2026-11-13T00:00:00+00:00"` returned 57 for the
30-day window, also matching the tool.

## Smoke test

```
python3 smoke_test.py
```

The test builds a fixture git repo in a temp dir with commits at known
dates and authors. It sets both author and committer dates with
GIT_AUTHOR_DATE and GIT_COMMITTER_DATE, and author names and emails via
the environment and `-c user.name` / `-c user.email`. The fixture
includes commits exactly 7 days ago, exactly 30 days ago, and one
31 days ago that must be excluded from the 30-day window, following the
window rule above. It then asserts every reported count exactly:
per-day counts for both windows, per-author counts, per-type counts,
the most-changed file ranking, the bar chart, and that the HTML file
exists and contains the totals. It also checks the clean error for a
path that is not a git repo.
