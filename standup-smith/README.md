# StandupSmith

StandupSmith reads a git repo's commits from yesterday and today and prints a standup skeleton: yesterday's work grouped by commit type, today's commits so far, and a blockers section left blank on purpose. It is a formatter, not a ghostwriter. Every line it prints under Yesterday and Today is a real commit subject from your repo. What you plan to do and what is blocking you are yours to write, so those slots come out empty.

Single Python 3 file, standard library only, shells out to the `git` CLI. Local repos only, nothing is fetched and nothing leaves your machine.

## Run it

```bash
python3 standup_smith.py [repo] [--author TEXT] [--notes FILE]
```

- `repo` defaults to the current folder.
- `--author TEXT` filters commits by author name or email, the way `git log --author` does.
- `--notes FILE` copies a notes file's lines into a Notes section, word for word. The tool never rewrites them.

Commits with conventional prefixes (`feat:`, `fix:`, `docs:`, and friends) are grouped under that type with the prefix stripped. Anything else lands under Other, word for word. Merge commits are skipped. Windows are local time: yesterday is yesterday 00:00 to today 00:00, today is today 00:00 to now.

## Example

Real run on this machine against a video-scripts repo:

```text
$ git log --since="2026-12-11" --format='%ad %s' --date=short
2026-12-12 Muse-written scripts: 100 mantis shrimp vs 1 rat, ...
2026-12-11 Muse-written scripts: 100 jaguars vs 1 white rhino, ...

$ python3 standup_smith.py ~/workspace/animal-versus-shorts
Standup: Sunday, December 13, 2026

Yesterday (Saturday, December 12):
  Other:
  - Muse-written scripts: 100 mantis shrimp vs 1 rat, 100 mantis shrimp
    vs 1 spotted hyena, 100 plains zebras vs 1 puma

Today:
  -

Blockers:
  -
```

The December 11 commit is outside the window and stays out. The subject has no conventional prefix, so it lands under Other with its text untouched. Today has no commits yet, so Today is just the empty slot, and Blockers is blank because the tool has no way to know them.

## Smoke test

```bash
python3 smoke_test.py
```

Builds a fixture repo with timestamped commits: a feat, a fix, an unprefixed subject, a second author's commit yesterday, and one commit today. Checks the type grouping, the date split, the author filter, the blank blockers slot, that no extra content appears, and that a non-repo folder exits 1 with a clean error. Prints PASS when all of it holds.
