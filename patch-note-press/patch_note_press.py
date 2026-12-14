#!/usr/bin/env python3
"""PatchNotePress: user-facing patch notes from a messy git commit history.

Reads `git log` between two refs, drops merge commits, noise commits and
exact duplicates, groups the rest into New / Improved / Fixed / Other by
documented keyword lists, and prints Markdown. Standard library only.
The git CLI is driven via subprocess with list-form arguments only.
"""

import argparse
import re
import subprocess
import sys

# ---------------------------------------------------------------------------
# Noise-drop rules. These are the exact rules stated in README.md.
# Applied to the raw commit subject, case-insensitively, in this order.
# ---------------------------------------------------------------------------
NOISE_PATTERNS = [
    # 1. Work in progress: subject starts with WIP.
    re.compile(r"^wip([:\s]|$)", re.IGNORECASE),
    # 2a. Version bump: "bump version ..." or "version bump ..." naming a
    #     version number, or "release v1.2.3" / "release 1.2".
    re.compile(
        r"^(chore:\s*)?(bump\s+version|version\s+bump)\b.*\d+\.\d+(\.\d+)?",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(chore:\s*)?release\s+v?\d+\.\d+(\.\d+)?\b", re.IGNORECASE
    ),
    # 2b. Bare version subject: "1.2.3" or "v1.2.3" and nothing else.
    re.compile(r"^v?\d+\.\d+\.\d+$", re.IGNORECASE),
    # 3. Typo-only fixes: "fix typo", "fixed typos", "typo fix", or a
    #    subject that is just "typo" / "typos".
    re.compile(r"^(fix(ed)?\s+typos?|typo\s+fix|typos?)([:\s.]|$)", re.IGNORECASE),
]

# ---------------------------------------------------------------------------
# Section keyword lists. These are the exact lists stated in README.md.
# Matching is whole-word, case-insensitive, on the cleaned subject.
# Sections are checked in the order Fixed, New, Improved; the first
# section with a matching keyword wins. No match means Other.
# ---------------------------------------------------------------------------
SECTION_KEYWORDS = [
    ("Fixed", ["fix", "fixes", "fixed", "bug", "crash", "broken",
               "repair", "resolve", "resolves", "resolved", "patch",
               "correct", "corrects", "prevents"]),
    ("New", ["add", "adds", "added", "new", "introduce", "introduces",
             "introduced", "create", "creates", "created", "launch",
             "launches", "implement", "implements", "implemented"]),
    ("Improved", ["improve", "improves", "improved", "update", "updates",
                  "updated", "upgrade", "upgrades", "enhance", "enhances",
                  "enhanced", "faster", "optimize", "optimizes",
                  "optimise", "refactor", "refactors", "polish",
                  "polishes", "speed"]),
]
SECTION_ORDER = ["New", "Improved", "Fixed", "Other"]

CONVENTIONAL_PREFIX = re.compile(r"^[a-zA-Z]+(\([^)]*\))?!?:\s+")
TICKET_REF = re.compile(r"(\b[A-Z]{2,}-\d+\b|#\d+\b)")


def clean_subject(subject):
    """Light cleaning only: strip a conventional prefix, strip ticket
    refs, capitalise the first letter, remove one trailing period."""
    text = subject.strip()
    text = CONVENTIONAL_PREFIX.sub("", text, count=1)
    text = TICKET_REF.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.strip(" ,;:")
    if text.endswith("."):
        text = text[:-1].rstrip()
    if text:
        text = text[0].upper() + text[1:]
    return text


def is_noise(subject):
    return any(p.search(subject.strip()) for p in NOISE_PATTERNS)


def classify(cleaned):
    lowered = cleaned.lower()
    for section, keywords in SECTION_KEYWORDS:
        for keyword in keywords:
            if re.search(r"\b" + re.escape(keyword) + r"\b", lowered):
                return section
    return "Other"


def run_git(repo, args):
    return subprocess.run(
        ["git", "-C", repo] + args,
        capture_output=True, text=True,
    )


def fail(message):
    print("error: " + message, file=sys.stderr)
    return 2


def collect(repo, from_ref, to_ref):
    """Return a list of (section, cleaned subject) in git log order,
    or raise ValueError with a clean message."""
    check = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if check.returncode != 0 or check.stdout.strip() != "true":
        raise ValueError("not a git repository: " + repo)
    for ref in (from_ref, to_ref):
        verify = run_git(repo, ["rev-parse", "--verify", "--quiet",
                                ref + "^{commit}"])
        if verify.returncode != 0:
            raise ValueError("bad ref: " + ref)
    result = run_git(repo, [
        "log", "--format=%P%x00%s%x1e", from_ref + ".." + to_ref,
    ])
    if result.returncode != 0:
        raise ValueError(
            "git log failed for range " + from_ref + ".." + to_ref)
    entries = []
    seen_subjects = set()
    for record in result.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record.strip():
            continue
        parents, _, subject = record.partition("\x00")
        subject = subject.strip()
        # Drop merge commits: more than one parent.
        if len(parents.split()) > 1:
            continue
        # Drop noise commits by the stated rules.
        if is_noise(subject):
            continue
        # Drop exact-duplicate subjects, keeping the first in log order.
        if subject in seen_subjects:
            continue
        seen_subjects.add(subject)
        cleaned = clean_subject(subject)
        if not cleaned:
            continue
        entries.append((classify(cleaned), cleaned))
    return entries


def render(entries):
    lines = ["# Patch Notes", ""]
    grouped = {name: [] for name in SECTION_ORDER}
    for section, cleaned in entries:
        grouped[section].append(cleaned)
    first = True
    for section in SECTION_ORDER:
        if not grouped[section]:
            continue
        if not first:
            lines.append("")
        first = False
        lines.append("## " + section)
        for cleaned in grouped[section]:
            lines.append("- " + cleaned)
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="patch_note_press.py",
        description="Generate patch notes from a messy git history.")
    parser.add_argument("repo", help="path to the git repository")
    parser.add_argument("from_ref", help="start ref (excluded)")
    parser.add_argument("to_ref", nargs="?", default="HEAD",
                        help="end ref (included, default HEAD)")
    parser.add_argument("-o", "--output", default=None,
                        help="write Markdown to this file instead of stdout")
    args = parser.parse_args(argv)
    try:
        entries = collect(args.repo, args.from_ref, args.to_ref)
    except ValueError as exc:
        return fail(str(exc))
    except OSError as exc:
        return fail("could not run git: " + str(exc))
    text = render(entries)
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(text)
        except OSError as exc:
            return fail("could not write output file: " + str(exc))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
