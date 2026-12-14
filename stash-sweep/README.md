# StashSweep

StashSweep scans a directory tree for git repositories and reports every stash it finds, grouped by repo, with age and a flagged list of old stashes.

Forgotten stashes are easy to lose track of across many repos. StashSweep gives one table for the whole tree so you can see what is stashed, where, and how old it is.

## Read-only guarantee

StashSweep is read-only. It only runs `git stash list` and `git stash show --name-only`. It never runs pop, apply, drop, push, or any mutating git command, and it never edits files in the repos it scans.

## Usage

```
python3 stash_sweep.py ROOT [--older-than DAYS] [--today YYYY-MM-DD]
```

- `ROOT` - directory to walk recursively. A repo is a directory containing `.git` (a directory or a file). Non-repo folders are skipped silently. The tool does not descend into a found repo's internals beyond running git in it, and it skips `.git` directories themselves as roots.
- `--older-than DAYS` - flag stashes older than this many days. Default: 90.
- `--today YYYY-MM-DD` - override today's date for age calculation. Useful for tests and reproducible runs. Default: the current date.

Output is a plain table grouped by repo (repo path relative to ROOT where possible). Each stash shows index, date, age in days, files touched, and message. Then a summary shows total repos scanned, repos with stashes, total stashes, and the oldest stash overall, followed by a FLAGGED section listing every stash older than the threshold.

A repo where git errors (for example corrupt or locked) is listed in a short "could not read" section with the reason, not a traceback.

Exit code is 0 on success, even when stashes are flagged. It is nonzero only for bad arguments, such as a missing ROOT.

## Example

Real run against `~/workspace` on 2026-12-12, verified by hand (see below):

```
$ python3 stash_sweep.py ~/workspace --today 2026-12-12

StashSweep
Root: /home/hatch/workspace
Today: 2026-12-12
Flag threshold: older than 90 days

Stashes by repo
---------------

animal-versus-shorts
  Index  Date         Age (days)  Files   Message
  0      2026-10-20   53          11      WIP on main: 43e6a24 Fix sperm_whale attack_move: drop bare 'fifty tons' number that fails the script state-table gate

animal-versus-shorts-wc200
  Index  Date         Age (days)  Files   Message
  0      2026-10-20   53          11      WIP on main: 43e6a24 Fix sperm_whale attack_move: drop bare 'fifty tons' number that fails the script state-table gate

Summary
-------
Total repos scanned: 597
Repos with stashes: 2
Total stashes: 2
Oldest stash: animal-versus-shorts | 2026-10-20 | age 53 days | WIP on main: 43e6a24 Fix sperm_whale attack_move: drop bare 'fifty tons' number that fails the script state-table gate

FLAGGED (older than 90 days)
-----------------------------------
  (none)

Read-only: this tool only runs git stash list and git stash show. It never runs pop, apply, drop, push, or any mutating git command.
```

Verification for this example: `git -C ~/workspace/animal-versus-shorts stash list` and `git -C ~/workspace/animal-versus-shorts-wc200 stash list` each showed 1 stash with the same message, `git stash show --name-only` showed 11 files in each, and `git log -g` on the stash ref in animal-versus-shorts confirmed the 2026-10-20 date.

## Requirements

- Python 3
- git on PATH

No third-party packages. The tool is a single file using only the Python standard library and drives the git CLI with list-form subprocess arguments.

## Limitations

- Stash contents are not inspected, only metadata from `git stash list`.
- Files touched comes from `git stash show --name-only` per stash. If that fails for a stash, the count is reported as unknown rather than crashing.
- Age is calculated in whole days from the stash date to `--today` (or the current date).
- Nested repos inside a found repo are not scanned separately, by design.

## Smoke test

```
python3 smoke_test.py
```

The test builds a fixture tree in a temp directory: repo A with 2 stashes at controlled dates, repo B with 0 stashes, repo C with 1 recent stash, and a plain non-repo folder. It checks scan counts, the oldest stash and its age, the flagged list, and that repo B and the non-repo folder do not appear in the stash output.
