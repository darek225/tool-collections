#!/usr/bin/env python3
"""AliasAudit: read shell startup files as text and report on alias definitions.

This tool parses text only. It never sources, executes, or shells out to
evaluate the files it reads. The only external lookup it performs is
shutil.which(), which checks whether a name exists as an executable on PATH.
"""

import os
import re
import shlex
import shutil
import sys
from collections import OrderedDict

# Shell builtins used for the DEAD TARGETS check. An alias whose first
# command token is in this list is not dead on builtin grounds.
BUILTINS = frozenset({
    ".", ":", "[", "alias", "bg", "bind", "break", "builtin", "caller",
    "cd", "command", "compgen", "complete", "compopt", "continue",
    "declare", "dirs", "disown", "echo", "enable", "eval", "exec",
    "exit", "export", "false", "fc", "fg", "getopts", "hash", "help",
    "history", "jobs", "kill", "let", "local", "logout", "mapfile",
    "popd", "printf", "pushd", "pwd", "read", "readarray", "readonly",
    "return", "set", "shift", "shopt", "source", "suspend", "test",
    "times", "trap", "true", "type", "typeset", "ulimit", "umask",
    "unalias", "unset", "wait",
})

DEFAULT_CANDIDATES = [
    "~/.bashrc",
    "~/.zshrc",
    "~/.bash_aliases",
    "~/.zsh_aliases",
    "~/.profile",
    "~/.bash_profile",
]

# alias name='body' | alias name="body" | alias name=body
# Optional leading whitespace. Name: letters, digits, underscore, dot, hyphen,
# not starting with a hyphen.
ALIAS_RE = re.compile(
    r"^\s*alias\s+"
    r"(?P<name>[A-Za-z0-9_][A-Za-z0-9_.\-]*)="
    r"(?:'(?P<sq>[^']*)'|\"(?P<dq>[^\"]*)\"|(?P<uq>\S+))"
    r"\s*(?:#.*)?$"
)

ALIAS_WORD_RE = re.compile(r"\balias\b")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


class AliasDef:
    def __init__(self, name, body, path, lineno):
        self.name = name
        self.body = body
        self.path = path
        self.lineno = lineno


def first_command_token(body):
    """Return the first command token of an alias body, or None.

    Rules: tokenize with shlex when possible (falling back to whitespace
    splitting), strip a leading backslash, then repeatedly drop leading
    env assignments (FOO=bar) and leading sudo tokens.
    """
    body = body.strip()
    if not body:
        return None
    try:
        tokens = shlex.split(body)
    except ValueError:
        tokens = body.split()
    if not tokens:
        return None
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok == "sudo":
            idx += 1
            continue
        if ENV_ASSIGN_RE.match(tok):
            idx += 1
            continue
        break
    if idx >= len(tokens):
        return None
    token = tokens[idx].lstrip("\\")
    # Cut trailing shell separators glued to the token, e.g. "ls;" or "ls|".
    token = token.rstrip(";|&")
    return token or None


def scan_file(path):
    """Return (list of AliasDef, unparsed_count) for one file."""
    defs = []
    unparsed = 0
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, start=1):
            raw = line.rstrip("\n")
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            m = ALIAS_RE.match(raw)
            if m:
                body = m.group("sq")
                if body is None:
                    body = m.group("dq")
                if body is None:
                    body = m.group("uq")
                defs.append(AliasDef(m.group("name"), body, path, lineno))
            elif ALIAS_WORD_RE.search(raw):
                unparsed += 1
    return defs, unparsed


def main(argv):
    args = argv[1:]
    if args and args[0] in ("-h", "--help"):
        print("Usage: python3 alias_audit.py [file ...]")
        print("With no file arguments, reads the default shell startup files that exist.")
        print("Parses text only; never sources or executes the files it reads.")
        return 0
    if any(a.startswith("-") for a in args):
        bad = next(a for a in args if a.startswith("-"))
        print(f"error: unknown option: {bad}", file=sys.stderr)
        return 2

    if args:
        files = args
        for path in files:
            if not os.path.isfile(path):
                print(f"error: file not found: {path}", file=sys.stderr)
                return 1
    else:
        files = []
        for cand in DEFAULT_CANDIDATES:
            expanded = os.path.expanduser(cand)
            if os.path.isfile(expanded):
                files.append(expanded)
        if not files:
            print(
                "error: no default shell startup files found "
                "(looked for: " + ", ".join(DEFAULT_CANDIDATES) + ")",
                file=sys.stderr,
            )
            return 1

    all_defs = []
    unparsed_total = 0
    for path in files:
        try:
            defs, unparsed = scan_file(path)
        except OSError as exc:
            print(f"error: could not read file: {path} ({exc.strerror or exc})",
                  file=sys.stderr)
            return 1
        all_defs.extend(defs)
        unparsed_total += unparsed

    alias_names = {d.name for d in all_defs}

    # Shadows: alias name matches a real executable on PATH.
    shadows = []
    for d in all_defs:
        hit = shutil.which(d.name)
        if hit is not None:
            shadows.append((d, hit))

    # Duplicates: names defined more than once, in first-seen order.
    by_name = OrderedDict()
    for d in all_defs:
        by_name.setdefault(d.name, []).append(d)
    duplicates = {n: ds for n, ds in by_name.items() if len(ds) > 1}

    # Dead targets: first command token resolves nowhere.
    dead = []
    for d in all_defs:
        token = first_command_token(d.body)
        if token is None:
            continue
        if token in BUILTINS:
            continue
        if token in alias_names:
            continue
        if shutil.which(token) is not None:
            continue
        dead.append((d, token))

    out = []
    out.append("AliasAudit")
    out.append("Text-only scan: this tool never sources, executes, or shells out "
               "to evaluate the files it reads.")
    out.append("Read order (files were read in this order; for duplicates, the "
               "last definition in this order wins):")
    for i, path in enumerate(files, start=1):
        out.append(f"  {i}. {path}")
    out.append("")

    out.append("ALIASES")
    if all_defs:
        for d in all_defs:
            out.append(f"  {d.name} = {d.body!r}  ({d.path}:{d.lineno})")
    else:
        out.append("  (none)")
    out.append("")

    out.append("SHADOWS")
    if shadows:
        for d, hit in shadows:
            out.append(f"  {d.name} shadows {hit}  ({d.path}:{d.lineno})")
    else:
        out.append("  (none)")
    out.append("")

    out.append("DUPLICATES")
    if duplicates:
        for name, ds in duplicates.items():
            out.append(f"  {name}: {len(ds)} definitions")
            for j, d in enumerate(ds):
                marker = "  <- WINNER (last in read order)" if j == len(ds) - 1 else ""
                out.append(f"    {d.path}:{d.lineno}: {d.body!r}{marker}")
    else:
        out.append("  (none)")
    out.append("")

    out.append("DEAD TARGETS")
    if dead:
        for d, token in dead:
            out.append(f"  {d.name}: target {token!r} not found on PATH, "
                       f"not a builtin, not an alias  ({d.path}:{d.lineno})")
    else:
        out.append("  (none)")
    out.append("")

    out.append("SUMMARY")
    out.append(f"  Files read: {len(files)}")
    out.append(f"  Aliases found: {len(all_defs)}")
    out.append(f"  Shadows: {len(shadows)}")
    out.append(f"  Duplicates: {len(duplicates)}")
    out.append(f"  Dead targets: {len(dead)}")
    out.append(f"  Unparsed alias lines: {unparsed_total}")

    print("\n".join(out))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except BrokenPipeError:
        sys.exit(0)
    except Exception as exc:  # last resort: clean error, no traceback
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
