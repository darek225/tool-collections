#!/usr/bin/env python3
"""ChangelogChamp: generate a grouped release-notes draft from a git repo.

Single file, Python 3 standard library only. Drives the git CLI via
subprocess (list form, no shell).

Usage:
    python3 changelog_champ.py [repo_path] [--from TAG] [--to TAG] [--out FILE]

Defaults:
    repo_path  current working directory
    --to       HEAD
    --from     the most recent tag reachable from --to (see README for the
               deterministic rule used)

Grouping (by conventional-commit prefix on the commit subject):
    feat  -> Features
    fix   -> Fixes
    docs  -> Documentation
    chore -> Chores
    anything else -> Other

Merge commits are excluded (--no-merges). The prefix and any (scope) are
stripped from the displayed line and the remainder is capitalized.

Refusals (clean message on stderr, nonzero exit, no file written):
    not a git repo; repo has no tags at all; --from or --to tag does not
    exist; the range contains no commits.
"""

import argparse
import re
import subprocess
import sys

GROUPS = [
    ("feat", "Features"),
    ("fix", "Fixes"),
    ("docs", "Documentation"),
    ("chore", "Chores"),
]
OTHER_GROUP = "Other"

# Matches a conventional prefix at the start of a subject:
#   feat: text | feat(scope): text | fix!: text | chore text | docs: text
PREFIX_RE = re.compile(
    r"^(feat|fix|docs|chore)(?:\([^)]*\))?!?\s*:\s*(.*)$"
)
# Fallback: bare word prefix with no colon, e.g. "feat add thing".
BARE_PREFIX_RE = re.compile(r"^(feat|fix|docs|chore)\s+(.*)$")


def fail(message):
    """Print a clean refusal message and exit nonzero. Never a traceback."""
    print(f"changelog_champ: error: {message}", file=sys.stderr)
    sys.exit(1)


def run_git(repo, args):
    """Run git in repo, return (returncode, stdout, stderr) as text."""
    try:
        proc = subprocess.run(
            ["git", "-C", repo] + args,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        fail("git executable not found on PATH.")
    return proc.returncode, proc.stdout, proc.stderr


def is_git_repo(repo):
    code, out, _ = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    return code == 0 and out.strip() == "true"


def all_tags(repo):
    code, out, _ = run_git(repo, ["tag", "--list"])
    if code != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def tag_exists(repo, tag):
    code, _, _ = run_git(
        repo, ["rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"]
    )
    return code == 0


def ref_exists(repo, ref):
    code, _, _ = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
    return code == 0


def most_recent_tag(repo, to_ref):
    """Most recent tag reachable from to_ref.

    Deterministic rule: `git describe --tags --abbrev=0 <to_ref>` returns
    the closest tag reachable from that ref, walking ancestors and picking
    the tag with the fewest commits between it and the ref (ties broken by
    git itself, most recent tag first). Returns None when no tag is
    reachable.
    """
    code, out, _ = run_git(
        repo, ["describe", "--tags", "--abbrev=0", to_ref]
    )
    if code != 0:
        return None
    tag = out.strip()
    return tag or None


def classify(subject):
    """Return (group_name, display_text) for a commit subject."""
    match = PREFIX_RE.match(subject)
    if match:
        prefix, rest = match.group(1), match.group(2)
    else:
        bare = BARE_PREFIX_RE.match(subject)
        if bare:
            prefix, rest = bare.group(1), bare.group(2)
        else:
            prefix, rest = None, subject
    if prefix is None:
        group = OTHER_GROUP
    else:
        group = dict(GROUPS)[prefix]
    rest = rest.strip()
    if rest:
        rest = rest[0].upper() + rest[1:]
    return group, rest


def build_notes(repo, from_tag, to_ref, to_label):
    code, out, err = run_git(
        repo,
        ["log", f"{from_tag}..{to_ref}", "--no-merges", "--format=%s"],
    )
    if code != 0:
        fail(f"git log failed for range {from_tag}..{to_ref}: {err.strip()}")
    subjects = [line for line in out.splitlines() if line.strip()]
    if not subjects:
        fail(f"no commits in range {from_tag}..{to_ref}.")

    grouped = {}
    order = [name for _, name in GROUPS] + [OTHER_GROUP]
    for subject in subjects:
        group, text = classify(subject.strip())
        grouped.setdefault(group, []).append(text)

    if to_ref == "HEAD" and from_tag:
        range_line = f"Changes since {from_tag}."
        title = "# Release notes: HEAD"
    else:
        range_line = f"Changes from {from_tag} to {to_label}."
        title = f"# Release notes: {to_label}"

    lines = [title, "", range_line, ""]
    for group in order:
        items = grouped.get(group)
        if not items:
            continue
        lines.append(f"## {group}")
        lines.append("")
        for item in items:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="changelog_champ.py",
        description="Generate a grouped release-notes draft from a git repo.",
    )
    parser.add_argument(
        "repo_path", nargs="?", default=".",
        help="path to the git repo (default: current directory)",
    )
    parser.add_argument("--from", dest="from_tag", default=None,
                        help="starting tag (default: most recent tag "
                             "reachable from --to)")
    parser.add_argument("--to", dest="to_ref", default="HEAD",
                        help="ending tag or ref (default: HEAD)")
    parser.add_argument("--out", dest="out", default=None,
                        help="write output to this file instead of stdout")
    args = parser.parse_args(argv)

    repo = args.repo_path

    if not is_git_repo(repo):
        fail(f"{repo} is not a git repository.")

    tags = all_tags(repo)
    if not tags:
        fail("this repository has no tags; nothing to build a range from.")

    # Resolve --to: a tag name must exist as a tag; HEAD (or another ref)
    # must resolve. A non-HEAD value is treated as a tag per the spec.
    to_ref = args.to_ref
    if to_ref == "HEAD":
        if not ref_exists(repo, "HEAD"):
            fail("HEAD does not resolve in this repository.")
        to_label = "HEAD"
    else:
        if not tag_exists(repo, to_ref):
            fail(f"tag '{to_ref}' does not exist.")
        to_label = to_ref

    # Resolve --from.
    if args.from_tag is not None:
        if not tag_exists(repo, args.from_tag):
            fail(f"tag '{args.from_tag}' does not exist.")
        from_tag = args.from_tag
    else:
        from_tag = most_recent_tag(repo, to_ref)
        if from_tag is None:
            fail(f"no tag is reachable from {to_label}; "
                 "pass --from explicitly.")

    notes = build_notes(repo, from_tag, to_ref, to_label)

    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as fh:
                fh.write(notes)
        except OSError as exc:
            fail(f"could not write output file: {exc}")
        print(f"Wrote release notes to {args.out}")
    else:
        sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
