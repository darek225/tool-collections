# Skill Doctor

Skill Doctor scans a directory of agent skills (folders that contain a SKILL.md file) and reports problems in them. It is a single Python file and uses only the standard library.

![Terminal run of Skill Doctor on a two skill fixture tree](assets/demo.png)

## Run it

No install step. Download `skill_doctor.py` and run it:

```text
python3 skill_doctor.py <path>
```

Requirements: Python 3. Nothing else. No packages to install, no network access needed.

The path argument is a folder of skills, or a single skill folder. With no argument it scans `~/workspace/custom-skills` when that folder exists, and the current directory otherwise.

Exit codes: 1 when any skill has issues, 0 when every skill passes, 2 for a usage error such as a path that does not exist or is not a directory. Usage errors print one line to stderr, never a traceback.

## Example

Real output, captured from a fixture tree with one good skill and one broken skill:

```text
$ python3 skill_doctor.py demo-skills
Skill Doctor: demo-skills
[FAIL] broken-skill
  - frontmatter name 'wrong-name' does not match folder name 'broken-skill'
  - broken relative link: no-such-file.md
  - empty section: ## Empty Part
[PASS] good-skill

Summary: 2 skills checked, 1 passed, 1 with issues, 3 total issues
```

The exit code for that run was 1.

For scale, a scan of 54 real skills in `~/workspace/custom-skills` on the machine this was built on reported: 54 skills checked, 3 passed, 51 with issues, 85 total issues. Most of those skills were written without frontmatter.

## What it checks

- Missing or invalid YAML frontmatter. The required keys are `name` and `description`. Frontmatter is read with a small built in parser for simple `key: value` lines, so no YAML package is needed.
- The frontmatter `name` not matching the folder name.
- Relative file links in SKILL.md that point at files that do not exist.
- Empty body sections: a heading followed by no content before the next heading or the end of the file.

Links and headings inside fenced code blocks are ignored, since those are examples rather than structure.

## Smoke test

```text
python3 smoke_test.py
```

It builds a fixture tree with one good skill and three planted defects (a name and folder mismatch, a missing `description`, and a broken relative link), checks that all three are caught and the good skill passes, and prints PASS or FAIL.

## License

MIT. See LICENSE.
