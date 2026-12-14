# ChangelogChamp

Single file Python 3 tool, standard library only. It reads the commit history of a git repo between two tags and writes a grouped release-notes draft in Markdown, grouped by conventional-commit prefix. It drives the `git` CLI via subprocess.

## How to run

```
python3 changelog_champ.py [repo_path] [--from TAG] [--to TAG] [--out FILE]
```

- `repo_path`: path to the git repo. Default: the current working directory.
- `--to TAG`: ending tag. Default: `HEAD`, meaning the notes cover everything since the last tag.
- `--from TAG`: starting tag. Default: the most recent tag reachable from `--to`.
- `--out FILE`: write the notes to this file instead of stdout. On success with `--out`, the tool prints a one-line confirmation to stdout: `Wrote release notes to <file>`.

Default `--from` rule, deterministic: the tool runs `git describe --tags --abbrev=0 <to>`, which returns the closest tag reachable from that ref, walking ancestors and picking the tag with the fewest commits between it and the ref. That tag becomes the start of the range.

## Grouping rules

Commits come from `git log <from>..<to> --no-merges --format=%s`, so merge commits never appear. Each commit subject is grouped by its prefix:

- `feat`, `feat:`, or `feat(scope):` goes to Features
- `fix` goes to Fixes
- `docs` goes to Documentation
- `chore` goes to Chores
- anything else goes to Other

The prefix and the `(scope)` are stripped from the displayed line, and the first letter of the remainder is capitalized. Within a group, commits keep git log order (newest first). Empty groups are omitted from the output.

## Refusal behavior

These cases print a short message on stderr, exit nonzero, and write no file, even when `--out` is given. None of them print a traceback.

- The path is not a git repository.
- The repository has no tags at all.
- The `--from` or `--to` tag does not exist.
- The range contains no commits. The message says there are no commits in the range.

## Example

Real output, generated 2026-12-12 by running the tool against a fixture git repo built for this README (tags v0.1.0 and v0.2.0, six non-merge commits with known subjects, the same fixture shape as `smoke_test.py`). Command:

```
python3 changelog_champ.py /tmp/cc-example --from v0.1.0 --to v0.2.0
```

Actual output:

```markdown
# Release notes: v0.2.0

Changes from v0.1.0 to v0.2.0.

## Features

- Add --json flag
- Add export button

## Fixes

- Crash on empty input

## Documentation

- Document config file

## Chores

- Bump dependencies

## Other

- Tweak wording in banner
```

## Real repo run

Also verified against a real project repo (the Backseat bridge repo, 28 tags) on 2026-12-12. Command:

```
python3 changelog_champ.py <backseat-repo> --from v0.9.9 --to v0.9.10
```

Actual output:

```markdown
# Release notes: v0.9.10

Changes from v0.9.9 to v0.9.10.

## Documentation

- Visibility rule — read transcript_tail on failure/timeout; if the extension knows it, the bridge records it

## Other

- V0.9.10: SVG activity-bar icon (fixes solid-square rendering)
- Dist: refresh backseat-latest.vsix and add backseat-0.9.9.vsix
```

The range holds exactly 3 non-merge commits and all 3 appear, grouped as specced. The em dashes inside the Documentation line are the repo's own commit text carried through verbatim; the tool's own template prose contains none.

## Smoke test

```
python3 smoke_test.py
```

It builds a fixture git repo in a temp dir (with its own local git user config), tags v0.1.0, adds commits with known subjects (2 feat, one of them scoped, 1 fix, 1 docs, 1 chore, 1 unprefixed), adds a real two-parent merge commit, and tags v0.2.0. It then asserts the group counts exactly (Features 2, Fixes 1, Documentation 1, Chores 1, Other 1), that the merge commit subject does not appear, that a repo with no tags exits nonzero and creates no output file, and that no em dash character appears in the output. It prints PASS or FAIL per check and exits nonzero on any failure.

Note on the merge commit: a normal branch merge would also bring the branch's own commits into the range and change the exact counts, so the fixture builds the merge with `git commit-tree` using two parents, the second parent being v0.1.0 itself, which brings no new commits. `git log --merges` sees it as a merge commit, and the test asserts that.

## Packaging note

Dist zips for this tool ship the script and this README only.
