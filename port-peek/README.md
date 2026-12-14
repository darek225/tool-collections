# PortPeek

PortPeek lists the listening TCP and UDP ports on a Linux machine, with the process that owns each socket where that is visible. It is a single Python 3 file, `port_peek.py`, and uses only the standard library. It is read-only: it changes nothing on the system, installs nothing, and sends nothing anywhere.

## How to run

```
python3 port_peek.py [--all]
```

With no flags it shows listeners only. With `--all` it shows every TCP and UDP socket found in `/proc`, including established and other non-listening sockets.

PortPeek does not shell out to `ss` or `netstat`. It parses `/proc/net/tcp`, `/proc/net/tcp6`, `/proc/net/udp`, and `/proc/net/udp6` directly. A TCP socket counts as a listener when it is in LISTEN state (state 0A). A UDP socket counts as a listener when its remote port is 0, meaning it is bound but not connected to a peer. Owning processes are found by scanning `/proc/<pid>/fd` symlinks for `socket:[inode]` targets and matching them against the socket inodes from the `/proc/net` files. Process names come from `/proc/<pid>/comm` only, which is the binary name. PortPeek never reads `/proc/<pid>/cmdline`, so no command lines or arguments ever appear in its output.

If a `/proc` file or entry cannot be read, PortPeek skips it instead of crashing, and prints a note line at the end of the report saying how much was skipped.

## Columns

- `PROTO`: `TCP` or `UDP` for IPv4, `TCP6` or `UDP6` for IPv6.
- `PORT`: the local port number.
- `ADDRESS`: the local address the socket is bound to.
- `SCOPE`: what the bind address means. `all interfaces` for `0.0.0.0` or `::` (reachable on every network interface), `localhost` for `127.0.0.1` or `::1` (this machine only), and `specific address` for anything else (bound to one particular address).
- `PROCESS`: the binary name of the owning process, or `-` when the owner is not visible.

Rows are deduplicated and sorted by port, then protocol. The report ends with a one-line summary: how many listeners were found and how many of them are bound to all interfaces.

## Visibility caveat

A socket's owner is only visible when the process belongs to the same user (or its `/proc/<pid>/fd` entries are readable). Sockets owned by other users' processes show `-` in the PROCESS column, and when that happens PortPeek prints a note at the end of the report. Run it as root to see every owner.

## Real example

Run on this VM with nothing extra started, PortPeek found no listeners at all, which is the real state of this machine's network namespace:

```
PROTO  PORT  ADDRESS  SCOPE  PROCESS

Summary: 0 listeners, 0 bound to all interfaces.
```

To show a populated table, a temporary Python web server was started on port 8765 (`python3 -m http.server 8765 --bind 127.0.0.1`) and PortPeek was run again while it was up. Actual output:

```
PROTO  PORT  ADDRESS    SCOPE      PROCESS
TCP    8765  127.0.0.1  localhost  python3

Summary: 1 listeners, 0 bound to all interfaces.
```

The server was stopped right after the run. Note the PROCESS column shows `python3`, the binary name only, with no arguments.

## Tests

```
python3 smoke_test.py
```

The smoke test runs three cases against the real tool: (a) it opens a real listening TCP socket on 127.0.0.1 with an ephemeral port in the test process, runs `port_peek.py` as a subprocess, and asserts the port appears with scope `localhost` and the process column showing the test process's binary name (read from `/proc/self/comm`, normally `python3`); (b) it opens a listening TCP socket bound to 0.0.0.0 and asserts it appears with scope `all interfaces`; (c) it picks a port, verifies nothing is bound to it by binding it successfully, and asserts the port does not appear in the output. It prints PASS or FAIL per assertion and exits nonzero on any failure. Current result: 6 of 6 assertions pass.
