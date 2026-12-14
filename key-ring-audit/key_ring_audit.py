#!/usr/bin/env python3
"""KeyRingAudit: inventory PUBLIC SSH keys only. Never opens private key files.

Scan rule: non-recursive scan of the target folder (default ~/.ssh).
Only these files are opened: *.pub files, and files named exactly
authorized_keys or known_hosts. Every other regular file is listed
by name only as SKIPPED-private and is never opened.
Weak rule: a key is WEAK when its type is ssh-rsa or ssh-dss. The rule
is type-based only; no key-size claim is made.
"""
import argparse
import base64
import hashlib
import os
import sys

PUBLIC_NAMES = {"authorized_keys", "known_hosts"}
WEAK_TYPES = {"ssh-rsa", "ssh-dss"}
KEY_TYPE_PREFIXES = ("ssh-", "ecdsa-", "sk-ssh-", "sk-ecdsa-")


def fingerprint(blob):
    digest = hashlib.sha256(blob).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


def is_key_type(token):
    return token.startswith(KEY_TYPE_PREFIXES)


def parse_public_line(line):
    """Return (key_type, blob_bytes, comment) or None if unparseable."""
    tokens = line.split()
    if not tokens:
        return None
    idx = None
    for i, tok in enumerate(tokens):
        if is_key_type(tok):
            idx = i
            break
    if idx is None or idx + 1 >= len(tokens):
        return None
    key_type = tokens[idx]
    try:
        blob = base64.b64decode(tokens[idx + 1], validate=True)
    except Exception:
        return None
    if len(blob) < 4:
        return None
    # The blob starts with a 4-byte length + the type string; verify it.
    inner_len = int.from_bytes(blob[0:4], "big")
    if inner_len <= 0 or 4 + inner_len > len(blob):
        return None
    try:
        inner_type = blob[4:4 + inner_len].decode("ascii")
    except Exception:
        return None
    if inner_type != key_type:
        return None
    comment = " ".join(tokens[idx + 2:])
    return key_type, blob, comment


def parse_known_hosts_line(line):
    """Return ('hashed', None) or (key_type, blob, comment) or None."""
    tokens = line.split()
    if not tokens:
        return None
    # Optional markers like @cert-authority / @revoked come first.
    if tokens[0].startswith("@"):
        tokens = tokens[1:]
    if not tokens:
        return None
    if tokens[0].startswith("|1|"):
        return ("hashed", None)
    # tokens[0] is the hostname list, then key type, blob, optional comment.
    rest = " ".join(tokens[1:])
    parsed = parse_public_line(rest)
    if parsed is None:
        return None
    return parsed


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="KeyRingAudit inventories the public SSH keys in one folder and "
                    "flags duplicates, weak key types (ssh-rsa, ssh-dss), and "
                    "authorized_keys entries with no comment. It only opens public "
                    "key material: files ending in .pub, plus files named exactly "
                    "authorized_keys or known_hosts. Every other file is listed by "
                    "name only as SKIPPED-private and is never opened, so private "
                    "keys are never read.",
        epilog="Input: a folder holding public key files, one key per line in "
               "OpenSSH format (key type, base64 key blob, optional comment). "
               "The scan is non-recursive. Example: python3 key_ring_audit.py "
               "sample-keys audits the sample-keys folder shipped with this tool. "
               "With no argument it audits ~/.ssh.")
    parser.add_argument("target", nargs="?", default=os.path.expanduser("~/.ssh"),
                        help="folder to scan for public keys, non-recursively "
                             "(default: ~/.ssh)")
    args = parser.parse_args(argv)
    target = os.path.expanduser(args.target)

    if not os.path.isdir(target):
        print(f"error: folder not found: {target}", file=sys.stderr)
        return 2

    try:
        names = sorted(os.listdir(target))
    except OSError as exc:
        print(f"error: cannot list folder {target}: {exc.strerror or exc}", file=sys.stderr)
        return 2

    keys = []          # dicts: file, line, type, fingerprint, blob, comment, flags
    unparsed = []      # (file, line, note)
    skipped = []       # file names only, never opened
    hashed_count = 0

    for name in names:
        path = os.path.join(target, name)
        if not os.path.isfile(path):
            continue
        is_public = name.endswith(".pub") or name in PUBLIC_NAMES
        if not is_public:
            skipped.append(name)
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except OSError as exc:
            print(f"error: cannot read public file {path}: {exc.strerror or exc}",
                  file=sys.stderr)
            return 2
        for lineno, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if name == "known_hosts":
                parsed = parse_known_hosts_line(line)
                if parsed is not None and parsed[0] == "hashed":
                    hashed_count += 1
                    unparsed.append((name, lineno, "hashed hostname"))
                    continue
            else:
                parsed = parse_public_line(line)
            if parsed is None:
                unparsed.append((name, lineno, "malformed public line"))
                continue
            key_type, blob, comment = parsed
            flags = []
            if key_type in WEAK_TYPES:
                flags.append("WEAK")
            if name == "authorized_keys" and not comment:
                flags.append("NO-COMMENT")
            keys.append({
                "file": name, "line": lineno, "type": key_type,
                "fingerprint": fingerprint(blob), "blob": blob,
                "comment": comment, "flags": flags,
            })

    # Duplicates: same blob in more than one place.
    by_blob = {}
    for k in keys:
        by_blob.setdefault(k["blob"], []).append(k)
    dup_groups = [group for group in by_blob.values() if len(group) > 1]
    dup_blobs = {group[0]["blob"] for group in dup_groups}
    for k in keys:
        if k["blob"] in dup_blobs:
            k["flags"].append("DUPLICATE")

    weak_count = sum(1 for k in keys if "WEAK" in k["flags"])
    no_comment_count = sum(1 for k in keys if "NO-COMMENT" in k["flags"])

    out = []
    out.append(f"KeyRingAudit: {target}")
    out.append("Scan: non-recursive. Opened only *.pub, authorized_keys, known_hosts.")
    out.append("Weak rule: type is ssh-rsa or ssh-dss.")
    out.append("")
    current = None
    for k in keys:
        if k["file"] != current:
            current = k["file"]
            out.append(f"== {current} ==")
        flags = ",".join(k["flags"]) if k["flags"] else "-"
        comment = k["comment"] if k["comment"] else "-"
        out.append(f"{current}:{k['line']}  {k['type']}  {k['fingerprint']}  "
                   f"flags={flags}  comment={comment}")
    if not keys:
        out.append("(no public keys found)")
    out.append("")
    out.append("== Duplicates ==")
    if dup_groups:
        for group in dup_groups:
            first = group[0]
            out.append(f"{first['fingerprint']}  {first['type']}  count={len(group)}")
            for k in group:
                out.append(f"  {k['file']}:{k['line']}")
    else:
        out.append("(none)")
    out.append("")
    out.append("== Skipped (private, name only, never opened) ==")
    if skipped:
        for name in skipped:
            out.append(f"SKIPPED-private  {name}")
    else:
        out.append("(none)")
    out.append("")
    out.append("== Unparsed ==")
    if unparsed:
        for fname, lineno, note in unparsed:
            out.append(f"{fname}:{lineno}  {note}")
    else:
        out.append("(none)")
    out.append("")
    out.append(f"Summary: keys={len(keys)} duplicates={len(dup_groups)} "
               f"weak={weak_count} no-comment={no_comment_count} "
               f"skipped-private={len(skipped)} unparsed={len(unparsed)} "
               f"hashed={hashed_count}")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
