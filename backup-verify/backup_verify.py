#!/usr/bin/env python3
"""BackupVerify: verify backup archives open and match their checksums.

Read-only. Extracts nothing to disk and modifies nothing.
Standard library only.
"""

import argparse
import hashlib
import os
import re
import sys
import tarfile
import zipfile
from datetime import date, datetime

ARCHIVE_SUFFIXES = (".tar.gz", ".tgz", ".zip", ".tar")
CHECKSUM_FILENAMES = ("checksums.sha256", "SHA256SUMS")
HEX64_RE = re.compile(r"\b([0-9a-fA-F]{64})\b")
CHUNK = 1024 * 1024


def is_archive(name):
    lower = name.lower()
    return lower.endswith(ARCHIVE_SUFFIXES)


def is_checksum_file(name):
    return name in CHECKSUM_FILENAMES or name.lower().endswith(".sha256")


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def parse_sidecar(path):
    """Return (state, hash_or_none). State is 'match-pending' hash or 'malformed'."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            content = handle.read()
    except OSError:
        return ("malformed", None)
    match = HEX64_RE.search(content)
    if not match:
        return ("malformed", None)
    return ("hash", match.group(1).lower())


def parse_checksums_file(path):
    """Return dict basename -> hash, and list of basenames named."""
    entries = {}
    named = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return entries, named
    for line in lines:
        line = line.strip()
        if not line:
            continue
        match = HEX64_RE.match(line)
        if not match:
            continue
        rest = line[match.end():].strip()
        if rest.startswith("*"):
            rest = rest[1:].strip()
        if not rest:
            continue
        # sha256sum format may use two spaces; rest is the filename.
        filename = rest.strip()
        base = os.path.basename(filename)
        entries[base] = match.group(1).lower()
        named.append(base)
    return entries, named


def test_open_zip(path):
    """Return (ok, member_count_or_none, reason)."""
    count = 0
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if not info.is_dir():
                    count += 1
            bad = archive.testzip()
            if bad is not None:
                return (False, None, "CRC check failed for member '%s'" % bad)
    except Exception as exc:  # per-archive failure, never a crash
        return (False, None, "%s: %s" % (type(exc).__name__, exc))
    return (True, count, "")


def test_open_tar(path):
    """Return (ok, member_count_or_none, reason)."""
    count = 0
    try:
        with tarfile.open(path, "r:*") as archive:
            for member in archive:
                if member.isfile():
                    count += 1
                    extracted = archive.extractfile(member)
                    if extracted is None:
                        return (False, None, "could not read member '%s'" % member.name)
                    while True:
                        chunk = extracted.read(CHUNK)
                        if not chunk:
                            break
    except Exception as exc:  # per-archive failure, never a crash
        return (False, None, "%s: %s" % (type(exc).__name__, exc))
    return (True, count, "")


def test_open(path, name):
    if name.lower().endswith(".zip"):
        return test_open_zip(path)
    return test_open_tar(path)


def valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(
            "date must be YYYY-MM-DD, got '%s'" % value
        )
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="backup_verify.py",
        description="Verify backup archives open and match their checksums. Read-only.",
    )
    parser.add_argument("folder", help="folder containing backup archives")
    parser.add_argument(
        "--today",
        type=valid_date,
        default=None,
        help="override the run date printed in the header (YYYY-MM-DD)",
    )
    args = parser.parse_args(argv)

    folder = args.folder
    if not os.path.isdir(folder):
        print("error: folder not found or not a directory: %s" % folder, file=sys.stderr)
        return 2

    run_date = args.today if args.today else date.today().isoformat()

    try:
        names = sorted(os.listdir(folder))
    except OSError as exc:
        print("error: could not list folder %s: %s" % (folder, exc), file=sys.stderr)
        return 2

    files = [n for n in names if os.path.isfile(os.path.join(folder, n))]
    archives = [n for n in files if is_archive(n)]
    archive_set = set(archives)

    # Checksums file entries (basename -> hash).
    checksums_entries = {}
    checksums_named = []
    for checksum_name in CHECKSUM_FILENAMES:
        if checksum_name in files:
            entries, named = parse_checksums_file(os.path.join(folder, checksum_name))
            for key, value in entries.items():
                checksums_entries.setdefault(key, value)
            checksums_named.extend(named)

    # Orphan detection.
    orphans = []
    for base in checksums_named:
        if base not in archive_set and base not in orphans:
            orphans.append(base)
    for name in files:
        if name.lower().endswith(".sha256") and name not in CHECKSUM_FILENAMES:
            target = name[: -len(".sha256")]
            if target not in archive_set and target not in orphans:
                orphans.append(target)

    skipped = 0
    for name in files:
        if is_archive(name):
            continue
        if is_checksum_file(name):
            continue
        skipped += 1

    print("BackupVerify")
    print("Date: %s" % run_date)
    print("Folder: %s" % folder)
    print("")

    if not archives:
        print("No archives found.")
    counts = {"OK": 0, "CORRUPT": 0, "UNVERIFIABLE": 0}

    for name in archives:
        path = os.path.join(folder, name)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0

        # Checksum discovery: sidecar takes precedence over checksums file.
        checksum_state = "none"
        expected_hash = None
        sidecar_name = name + ".sha256"
        if sidecar_name in files:
            state, value = parse_sidecar(os.path.join(folder, sidecar_name))
            if state == "malformed":
                checksum_state = "malformed"
            else:
                expected_hash = value
        elif name in checksums_entries:
            expected_hash = checksums_entries[name]

        if expected_hash is not None:
            try:
                actual_hash = sha256_of(path)
            except OSError as exc:
                opens, members, open_reason = (False, None, "could not read file: %s" % exc)
                checksum_state = "none"
                verdict = "CORRUPT"
                reason = open_reason
                counts[verdict] += 1
                print(
                    "%s | size=%d | members=- | checksum=%s | verdict=%s | reason=%s"
                    % (name, size, checksum_state, verdict, reason)
                )
                continue
            checksum_state = "match" if actual_hash == expected_hash else "mismatch"

        opens, members, open_reason = test_open(path, name)

        if checksum_state == "mismatch":
            verdict = "CORRUPT"
            reason = "checksum mismatch"
            if not opens:
                reason = "checksum mismatch; test-open failed: %s" % open_reason
        elif not opens:
            verdict = "CORRUPT"
            reason = "test-open failed: %s" % open_reason
        elif checksum_state == "match":
            verdict = "OK"
            reason = "checksum matches and archive opens"
        elif checksum_state == "malformed":
            verdict = "UNVERIFIABLE"
            reason = "checksum present but unreadable"
        else:  # none
            verdict = "UNVERIFIABLE"
            reason = "no checksum to check against"

        counts[verdict] += 1
        members_text = str(members) if members is not None else "-"
        print(
            "%s | size=%d | members=%s | checksum=%s | verdict=%s | reason=%s"
            % (name, size, members_text, checksum_state, verdict, reason)
        )

    if orphans:
        print("")
        print("Notes:")
        for orphan in sorted(orphans):
            print("- orphan checksum entry: %s" % orphan)

    print("")
    print(
        "Summary: OK=%d CORRUPT=%d UNVERIFIABLE=%d skipped=%d"
        % (counts["OK"], counts["CORRUPT"], counts["UNVERIFIABLE"], skipped)
    )

    if counts["CORRUPT"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
