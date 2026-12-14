#!/usr/bin/env python3
"""RenameRodeo: safety-first batch file renamer.

Operates on the top-level files of a target folder only (no recursion).
Directories are never renamed. Default mode is a dry-run that prints the
planned old -> new table and changes nothing on disk. --apply performs the
renames and writes an undo log (JSON) into the target folder. --undo reads
that log and reverses the last apply exactly.

Rules are applied to each file name in this fixed order:
  1. find/replace (--find / --replace): plain substring replacement,
     applied to the stem only; the extension is preserved.
  2. case change (--case lower|upper|title): applied to the stem only;
     the extension is kept unchanged.
  3. --prefix TEXT and --suffix TEXT: prefix goes at the front of the stem,
     suffix goes at the end of the stem (before the extension).
  4. sequence numbering (--number): a zero-padded counter is added at the
     very front of the name, ordered by sorted original filename.
     --start N (default 1), --digits D (default 3).

Collision detection runs before any rename: if two files map to the same
new name, or a new name already exists in the folder as a different file,
the whole apply aborts with zero renames and a nonzero exit. Nothing is
ever overwritten.

Files whose computed new name equals the old name are skipped and listed
as unchanged.
"""

import argparse
import json
import os
import sys

UNDO_LOG_NAME = "rename_rodeo_undo.json"
TOOL_VERSION = "0.1.0"


def split_name(filename):
    """Split a filename into (stem, extension-with-dot)."""
    stem, ext = os.path.splitext(filename)
    return stem, ext


def apply_rules(stem, args):
    """Apply rules 1-3 to a stem. Rule 4 (numbering) is applied by the caller
    because it depends on the file's position in the sorted order."""
    new_stem = stem
    # Rule 1: find/replace on the stem.
    if args.find is not None:
        new_stem = new_stem.replace(args.find, args.replace if args.replace is not None else "")
    # Rule 2: case change on the stem.
    if args.case == "lower":
        new_stem = new_stem.lower()
    elif args.case == "upper":
        new_stem = new_stem.upper()
    elif args.case == "title":
        new_stem = new_stem.title()
    # Rule 3: prefix and suffix on the stem.
    if args.prefix:
        new_stem = args.prefix + new_stem
    if args.suffix:
        new_stem = new_stem + args.suffix
    return new_stem


def build_plan(folder, args):
    """Return (plan, unchanged) where plan is a list of (old, new) pairs for
    files that change, and unchanged is a list of names that do not change."""
    entries = sorted(os.listdir(folder))
    files = [
        name for name in entries
        if os.path.isfile(os.path.join(folder, name)) and name != UNDO_LOG_NAME
    ]
    plan = []
    unchanged = []
    counter = args.start
    for name in files:
        stem, ext = split_name(name)
        new_stem = apply_rules(stem, args)
        new_name = new_stem + ext
        # Rule 4: sequence numbering at the very front of the name.
        if args.number:
            new_name = f"{counter:0{args.digits}d}_{new_name}"
            counter += 1
        if new_name == name:
            unchanged.append(name)
        else:
            plan.append((name, new_name))
    return plan, unchanged


def find_conflicts(folder, plan):
    """Return a list of human-readable conflict descriptions."""
    conflicts = []
    # Two files mapping to the same new name.
    seen = {}
    for old, new in plan:
        if new in seen:
            conflicts.append(
                f"duplicate target: '{seen[new]}' and '{old}' both map to '{new}'"
            )
        else:
            seen[new] = old
    # A new name that already exists in the folder as a different file.
    # This also covers chain cases (a -> b while b -> c): renaming in any
    # order could overwrite, so the safe answer is to abort.
    for old, new in plan:
        if new != old and os.path.exists(os.path.join(folder, new)):
            conflicts.append(
                f"target exists: '{old}' -> '{new}' but '{new}' already exists in the folder"
            )
    return conflicts


def print_plan(plan, unchanged):
    if plan:
        width = max(len(old) for old, _ in plan)
        for old, new in plan:
            print(f"{old:<{width}}  ->  {new}")
    else:
        print("(no files would be renamed)")
    for name in unchanged:
        print(f"{name}  (unchanged)")


def do_rename(args):
    folder = args.folder
    if not os.path.isdir(folder):
        print(f"error: folder not found or not a directory: {folder}", file=sys.stderr)
        return 2
    has_rule = (
        args.find is not None
        or args.case is not None
        or args.prefix
        or args.suffix
        or args.number
    )
    if not has_rule:
        print(
            "error: no rename rules given. Use at least one of "
            "--find/--replace, --case, --prefix, --suffix, or --number.",
            file=sys.stderr,
        )
        return 2
    if args.find is not None and args.find == "":
        print("error: --find must not be empty.", file=sys.stderr)
        return 2
    if args.digits < 1:
        print("error: --digits must be at least 1.", file=sys.stderr)
        return 2

    plan, unchanged = build_plan(folder, args)

    conflicts = find_conflicts(folder, plan)
    if conflicts:
        print("CONFLICTS detected, no renames will be performed:")
        for conflict in conflicts:
            print(f"  - {conflict}")
        if not args.apply:
            print_plan(plan, unchanged)
        return 1

    if not args.apply:
        print("DRY RUN (no changes made). Plan:")
        print_plan(plan, unchanged)
        print(f"{len(plan)} file(s) would be renamed, {len(unchanged)} unchanged.")
        print("Re-run with --apply to perform these renames.")
        return 0

    # Apply: perform renames, then write the undo log.
    performed = []
    for old, new in plan:
        os.rename(os.path.join(folder, old), os.path.join(folder, new))
        performed.append({"old": old, "new": new})
    log_path = os.path.join(folder, UNDO_LOG_NAME)
    with open(log_path, "w", encoding="utf-8") as fh:
        json.dump({"tool": "rename-rodeo", "version": TOOL_VERSION, "renames": performed}, fh, indent=2)
        fh.write("\n")
    print(f"Renamed {len(performed)} file(s):")
    print_plan(plan, unchanged)
    print(f"Undo log written to {log_path}")
    return 0


def do_undo(args):
    folder = args.folder
    if not os.path.isdir(folder):
        print(f"error: folder not found or not a directory: {folder}", file=sys.stderr)
        return 2
    log_path = os.path.join(folder, UNDO_LOG_NAME)
    if not os.path.isfile(log_path):
        print(f"error: no undo log found at {log_path}", file=sys.stderr)
        return 2
    try:
        with open(log_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        renames = data["renames"]
    except (ValueError, KeyError, TypeError) as exc:
        print(f"error: undo log is not valid: {exc}", file=sys.stderr)
        return 2

    # Validate everything before touching anything: every new name must
    # exist and every original name must be free.
    problems = []
    for pair in renames:
        new_path = os.path.join(folder, pair["new"])
        old_path = os.path.join(folder, pair["old"])
        if not os.path.exists(new_path):
            problems.append(f"missing renamed file: '{pair['new']}'")
        if os.path.exists(old_path):
            problems.append(
                f"cannot restore '{pair['old']}': a file with that name already exists"
            )
    if problems:
        print("UNDO ABORTED, no files were changed:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    for pair in reversed(renames):
        os.rename(os.path.join(folder, pair["new"]), os.path.join(folder, pair["old"]))
        print(f"{pair['new']}  ->  {pair['old']}")
    os.remove(log_path)
    print(f"Undo complete: {len(renames)} file(s) restored. Undo log removed.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="rename_rodeo.py",
        description="Safety-first batch file renamer. Default is a dry-run; "
                    "--apply performs renames and writes an undo log.",
    )
    parser.add_argument("folder", help="Target folder (top-level files only, no recursion).")
    parser.add_argument("--find", default=None, help="Substring to find in the stem.")
    parser.add_argument("--replace", default=None, help="Replacement text for --find (default: empty).")
    parser.add_argument("--case", choices=["lower", "upper", "title"], default=None,
                        help="Case change applied to the stem; extension is unchanged.")
    parser.add_argument("--prefix", default="", help="Text added at the front of the stem.")
    parser.add_argument("--suffix", default="", help="Text added at the end of the stem, before the extension.")
    parser.add_argument("--number", action="store_true",
                        help="Add a zero-padded sequence number at the front of the name.")
    parser.add_argument("--start", type=int, default=1, help="First sequence number (default 1).")
    parser.add_argument("--digits", type=int, default=3, help="Zero-padding width (default 3).")
    parser.add_argument("--apply", action="store_true", help="Perform the renames (default is dry-run).")
    parser.add_argument("--undo", action="store_true", help="Reverse the last --apply using the undo log.")
    args = parser.parse_args(argv)

    if args.undo:
        return do_undo(args)
    return do_rename(args)


if __name__ == "__main__":
    sys.exit(main())
