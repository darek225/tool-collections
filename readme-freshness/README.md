# ReadmeFreshness

ReadmeFreshness checks a project README for stale references. It is a single Python 3 file, `readme_freshness.py`, standard library only. It is read-only: it writes nothing, fetches nothing, and changes nothing in the project it checks.

## How to run

```
python3 readme_freshness.py <project-folder>
```

The project folder must contain a README. The tool looks for "README.md" first, then "README", "readme.md", "Readme.md", and "README.txt". If none exists, it exits 2 with a plain error message and no traceback. A bad or missing folder argument also exits 2.

## The two tiers

The report has two separate sections with two separate counts. The tiers are never added together anywhere in the output.

### EXACT tier (mechanical)

Two checks, both exact:

- Missing referenced paths. Backtick spans that are path-shaped and relative Markdown link targets are checked for existence on disk, relative to the project root. A backtick span counts as path-shaped when it has no spaces, is not a URL, is not a flag, is not an absolute or home path, contains no glob or ellipsis, and either contains a slash or ends in a known file extension. Bare extension fragments such as `.html` do not count. Link targets that are http, https, mailto, or in-page anchors do not count. Each missing path is reported with its README line number.
- Version mismatch. Version-looking strings (X.Y.Z, optionally with a leading v) are collected from the README plain text, skipping badge and shields lines and URLs. The project version source is read mechanically, in this priority order: a `VERSION` file, then the version field of "package.json", then the version line of "pyproject.toml", then the newest git tag when the folder is a git repo and git works. When a stated README version disagrees with the source version, that is one finding per distinct mismatched version. When the README states a version but no version source exists in the project, the report says "no version source found" and that is not a finding. When the README states no version, the version check is skipped and that is not a finding.

### BEST-EFFORT tier (heuristic)

This whole section is heuristic and is labeled BEST-EFFORT in the output.

For each fenced code block, the tool takes the first token of each non-empty, non-comment line, skipping lines that are continuations, flag continuations, or assignments, and skipping shell builtins and common non-shell starters. A command is reported when its binary is not found on PATH (via `shutil.which`) and it is not a file in the project. Each distinct command is reported once, with the line number of its first occurrence. This tier can be wrong in both directions: a code block that is not shell at all can produce noise, and a command that exists on this machine may still be missing on a reader's machine.

## Exit codes

- 0: the EXACT tier has no findings.
- 1: the EXACT tier has at least one finding.
- 2: missing README, bad folder, or bad arguments (clean error, no traceback).

Best-effort findings never change the exit code. Only the EXACT tier decides between exit 0 and exit 1.

## Smoke test

```
python3 smoke_test.py
```

The smoke test builds a fixture project in a temp folder with one planted dead path in backticks ("docs/missing-guide.md"), one planted dead relative link ("docs/no-such-page.md"), one live path that must not be flagged, a `VERSION` file whose version disagrees with the version stated in the fixture README, and a code block calling a definitely missing binary plus `python3`, which must not be flagged. It asserts the two tiers' counts separately and the exit code. It prints PASS with the assertion count and exits 0 on success.

## Real example

Run against the AltTextAudit tool folder in batch20 (`~/workspace/overnight-tools/batch20/alt-text-audit`) on 2026-12-12. Full output, shown indented rather than fenced so this README does not feed its own example output back into the code block check:

    ReadmeFreshness report for /home/hatch/workspace/overnight-tools/batch20/alt-text-audit
    README: README.md

    == EXACT TIER ==
    Missing referenced paths:
      none
    Version check: no version stated in README (version check skipped)
    Exact findings: 0 (missing paths: 0, version mismatches: 0)

    == BEST-EFFORT TIER ==
    Commands in fenced code blocks not found on PATH or in the project:
      none
    Best-effort findings: 0

    Exit code rule: exit 1 only when the EXACT tier has a finding; best-effort findings never change the exit code.

Exit code: 0.

Hand verification of the exact tier for that run, done by reading the AltTextAudit README line by line before quoting this result:

- The only backtick span that is a relative file path is "real-run-report.txt", and that file exists in the AltTextAudit folder, so it is correctly not flagged.
- Every other backtick span is correctly not treated as a path: the img tag sample contains angle brackets, the `.html` and `.htm` spans are bare extension fragments, the `html.parser` span has no slash and no known file extension, the role and aria attribute spans contain `=` and quotes, the site path span is a home path starting with `~` rather than a relative path, and the two asset spans contain an ellipsis.
- The AltTextAudit README contains no relative Markdown links at all (a search for link syntax in that file returns nothing), so there are no link targets to check.
- The AltTextAudit README contains no X.Y.Z version string (a search for that pattern returns nothing), so the version check is correctly skipped, and that folder has no version source in any case.

Hand verification of the best-effort tier for that run: the AltTextAudit README has two fenced code blocks, and each contains a single command line starting with `python3`. Python 3 is on PATH on this machine, so neither line is reported, which matches the best-effort count above.

## Limits

- Path checking is literal: a path that only exists after some setup step, or that a reader is expected to create, will be reported as missing.
- The version check compares strings exactly after stripping a leading v. It does not understand pre-release suffixes or ranges.
- The best-effort tier is a heuristic, as its label says. Treat it as a prompt to look, not as a verdict.
