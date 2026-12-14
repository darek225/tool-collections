#!/usr/bin/env python3
"""PortPeek: list listening TCP/UDP ports on this Linux machine.

Reads /proc/net/tcp, /proc/net/tcp6, /proc/net/udp and /proc/net/udp6
directly and maps socket inodes to owning processes by scanning
/proc/<pid>/fd symlinks. Standard library only. Read-only: it changes
nothing on the system. It never reads /proc/<pid>/cmdline; process
names come from /proc/<pid>/comm only (the binary name).

Usage:
    python3 port_peek.py [--all]

Without --all, only listeners are shown: TCP sockets in LISTEN state
(state 0A) and UDP sockets with remote port 0 (unconnected, i.e.
bound/listening-style). With --all, every TCP and UDP socket in the
/proc files is shown instead.
"""

import argparse
import ipaddress
import os
import re
import sys

PROC_FILES = [
    ("/proc/net/tcp", "TCP", False),
    ("/proc/net/tcp6", "TCP6", True),
    ("/proc/net/udp", "UDP", False),
    ("/proc/net/udp6", "UDP6", True),
]

TCP_LISTEN_STATE = "0A"
SOCKET_LINK_RE = re.compile(r"^socket:\[(\d+)\]$")


def parse_ipv4(hex_addr):
    raw = bytes.fromhex(hex_addr)
    return str(ipaddress.IPv4Address(raw[::-1]))


def parse_ipv6(hex_addr):
    # /proc stores IPv6 as four 32-bit words, each little-endian.
    raw = b""
    for i in range(0, 32, 8):
        raw += bytes.fromhex(hex_addr[i:i + 8])[::-1]
    return str(ipaddress.IPv6Address(raw))


def parse_address(field, is_v6):
    hex_addr, hex_port = field.rsplit(":", 1)
    port = int(hex_port, 16)
    address = parse_ipv6(hex_addr) if is_v6 else parse_ipv4(hex_addr)
    return address, port


def bind_scope(address):
    if address in ("0.0.0.0", "::"):
        return "all interfaces"
    if address in ("127.0.0.1", "::1"):
        return "localhost"
    return "specific address"


def read_sockets(show_all):
    """Return (rows, skipped_count). Each row is a dict without process."""
    rows = []
    skipped = 0
    for path, proto, is_v6 in PROC_FILES:
        try:
            with open(path, "r", encoding="ascii", errors="replace") as fh:
                lines = fh.read().splitlines()
        except OSError:
            skipped += 1
            continue
        is_tcp = proto.startswith("TCP")
        for line in lines[1:]:
            fields = line.split()
            if len(fields) < 10:
                if line.strip():
                    skipped += 1
                continue
            try:
                local_addr, local_port = parse_address(fields[1], is_v6)
                _rem_addr, rem_port = parse_address(fields[2], is_v6)
                state = fields[3].upper()
                inode = int(fields[9])
            except (ValueError, IndexError):
                skipped += 1
                continue
            if not show_all:
                if is_tcp and state != TCP_LISTEN_STATE:
                    continue
                if not is_tcp and rem_port != 0:
                    continue
            rows.append({
                "proto": proto,
                "port": local_port,
                "address": local_addr,
                "scope": bind_scope(local_addr),
                "inode": inode,
            })
    return rows, skipped


def build_inode_map():
    """Map socket inode -> process name (from /proc/<pid>/comm only)."""
    inode_map = {}
    try:
        entries = os.listdir("/proc")
    except OSError:
        return inode_map
    for entry in entries:
        if not entry.isdigit():
            continue
        fd_dir = os.path.join("/proc", entry, "fd")
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        inodes = []
        for fd in fds:
            try:
                target = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                continue
            match = SOCKET_LINK_RE.match(target)
            if match:
                inodes.append(int(match.group(1)))
        if not inodes:
            continue
        try:
            with open(os.path.join("/proc", entry, "comm"),
                      "r", encoding="utf-8", errors="replace") as fh:
                name = fh.read().strip()
        except OSError:
            continue
        if not name:
            continue
        for inode in inodes:
            inode_map.setdefault(inode, name)
    return inode_map


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="List listening TCP/UDP ports and their owning processes.")
    parser.add_argument("--all", action="store_true",
                        help="show all TCP/UDP sockets, not only listeners")
    args = parser.parse_args(argv)

    rows, skipped = read_sockets(args.all)
    inode_map = build_inode_map()

    seen = set()
    table = []
    owner_missing = False
    for row in rows:
        process = inode_map.get(row["inode"])
        if process is None:
            process = "-"
            owner_missing = True
        key = (row["proto"], row["port"], row["address"], row["scope"], process)
        if key in seen:
            continue
        seen.add(key)
        table.append(key)

    table.sort(key=lambda r: (r[1], r[0], r[2], r[4]))

    headers = ("PROTO", "PORT", "ADDRESS", "SCOPE", "PROCESS")
    widths = [len(h) for h in headers]
    str_rows = []
    for proto, port, address, scope, process in table:
        cells = (proto, str(port), address, scope, process)
        str_rows.append(cells)
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], len(cell))

    def fmt(cells):
        parts = []
        for i, cell in enumerate(cells):
            if i == 1:
                parts.append(cell.rjust(widths[i]))
            elif i == len(cells) - 1:
                parts.append(cell)
            else:
                parts.append(cell.ljust(widths[i]))
        return "  ".join(parts)

    print(fmt(headers))
    for cells in str_rows:
        print(fmt(cells))

    all_interfaces = sum(1 for r in table if r[3] == "all interfaces")
    print()
    print(f"Summary: {len(table)} listeners, "
          f"{all_interfaces} bound to all interfaces.")

    if skipped:
        print(f"Note: {skipped} file(s) or entries could not be read "
              f"and were skipped.")
    if owner_missing:
        print("Note: some socket owners were not visible; owners of "
              "other users' processes may not be visible without root.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
