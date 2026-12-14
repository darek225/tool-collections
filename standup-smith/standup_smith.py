#!/usr/bin/env python3
"""StandupSmith: turn a git repo's recent commits into a standup skeleton.

Reads commits from yesterday and today (local time) through the git CLI
and prints a skeleton: yesterday's commit subjects grouped by their
type prefix when they have one (feat, fix, docs, and friends), today's
commits so far, and a blockers section that is deliberately left blank.

The tool invents nothing. Every line under Yesterday and Today comes from
a real commit subject. Plans and blockers are yours to write, so those
slots are printed empty.

Usage:
    python3 standup_smith.py [repo] [--author TEXT] [--notes FILE]

Exit code 0 on success, 1 on a usage error (not a git repo, no git,
unreadable notes file).
"""

import re
import subprocess
import sys
from datetime import datetime, time as dtime, timedelta

PREFIX_RE = re.compile(r"^([A-Za-z]+)(\([^)]*\))?\s*:\s*(.+)$")

GROUP_LABELS = {
    "feat": "Features",
    "fix": "Fixes",
    "docs": "Docs",
    "doc": "Docs",
    "refactor": "Refactors",
    "test": "Tests",
    "tests": "Tests",
    "chore": "Chores",
    "style": "Styling",
    "perf": "Performance",
    "build": "Build",
    "ci": "CI",
    "revert": "Reverts",
}
GROUP_ORDER = ["feat", "fix", "docs", "refactor", "test", "perf",
               "style", "build", "ci", "chore", "revert"]


def git_log(repo, since, until=None, author=None):
    """Commit subjects in the window, oldest first. Raises RuntimeError
    with a plain message on any git failure."""
    cmd = ["git", "-C", repo, "log", "--no-merges", "--reverse",
           "--format=%s", "--since=" + since]
    if until:
        cmd.append("--until=" + until)
    if author:
        cmd.append("--author=" + author)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("git is not installed or not on PATH")
    if proc.returncode != 0:
        raise RuntimeError("git log failed: %s"
                           % proc.stderr.strip().splitlines()[-1]
                           if proc.stderr.strip() else "unknown error")
    return [line for line in proc.stdout.splitlines() if line.strip()]


def check_repo(repo):
    try:
        proc = subprocess.run(
            ["git", "-C", repo, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("git is not installed or not on PATH")
    if proc.returncode != 0 or proc.stdout.strip() != "true":
        raise RuntimeError("%s is not a git repository" % repo)


def group_subjects(subjects):
    """Group commit subjects by type prefix. Returns a list of
    (label, [texts]) in a stable order, unprefixed subjects last
    under 'Other'."""
    groups = {}
    other = []
    for subject in subjects:
        m = PREFIX_RE.match(subject)
        if m:
            key = m.group(1).lower()
            groups.setdefault(key, []).append(m.group(3).strip())
        else:
            other.append(subject)
    ordered = []
    for key in GROUP_ORDER:
        if key in groups:
            ordered.append((GROUP_LABELS.get(key, key.capitalize()),
                            groups.pop(key)))
    for key in sorted(groups):
        ordered.append((GROUP_LABELS.get(key, key.capitalize()),
                        groups[key]))
    if other:
        ordered.append(("Other", other))
    return ordered


def build_standup(repo, author=None, notes_lines=None, now=None):
    now = now or datetime.now()
    today = now.date()
    yesterday = today - timedelta(days=1)
    fmt = "%Y-%m-%d %H:%M:%S"
    y_start = datetime.combine(yesterday, dtime.min).strftime(fmt)
    t_start = datetime.combine(today, dtime.min).strftime(fmt)

    y_subjects = git_log(repo, y_start, until=t_start, author=author)
    t_subjects = git_log(repo, t_start, author=author)

    lines = []
    lines.append("Standup: %s" % today.strftime("%A, %B %d, %Y"))
    lines.append("")
    lines.append("Yesterday (%s):" % yesterday.strftime("%A, %B %d"))
    if y_subjects:
        for label, texts in group_subjects(y_subjects):
            lines.append("  %s:" % label)
            for text in texts:
                lines.append("  - %s" % text)
    else:
        lines.append("  (no commits in this window)")
    lines.append("")
    lines.append("Today:")
    for subject in t_subjects:
        lines.append("  - %s" % subject)
    lines.append("  - ")  # the fill-in slot for planned work
    if notes_lines is not None:
        lines.append("")
        lines.append("Notes:")
        for note in notes_lines:
            lines.append("  %s" % note)
    lines.append("")
    lines.append("Blockers:")
    lines.append("  - ")  # deliberately blank; the tool invents nothing
    return "\n".join(lines) + "\n"


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    author = None
    notes = None
    positional = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--author" and i + 1 < len(argv):
            author = argv[i + 1]
            i += 2
        elif arg == "--notes" and i + 1 < len(argv):
            notes = argv[i + 1]
            i += 2
        elif arg.startswith("--"):
            print("error: unknown flag %s" % arg, file=sys.stderr)
            return 1
        else:
            positional.append(arg)
            i += 1
    if len(positional) > 1:
        print("usage: standup_smith.py [repo] [--author TEXT] "
              "[--notes FILE]", file=sys.stderr)
        return 1
    repo = positional[0] if positional else "."

    notes_lines = None
    if notes is not None:
        try:
            with open(notes, "r", encoding="utf-8") as fh:
                notes_lines = [ln.rstrip("\n") for ln in fh
                               if ln.strip()]
        except OSError as exc:
            print("error: cannot read notes file %s: %s"
                  % (notes, exc.strerror or exc), file=sys.stderr)
            return 1
    try:
        check_repo(repo)
        sys.stdout.write(build_standup(repo, author=author,
                                       notes_lines=notes_lines))
    except RuntimeError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
