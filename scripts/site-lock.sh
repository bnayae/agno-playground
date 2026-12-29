#!/usr/bin/env bash
# Runs one command that writes into site/ (npm ci, generated pages, dist). A second one in the same
# folder waits: make docs, make docs-check and the site checks of make test-fast would disturb each
# other. Usage: site-lock.sh <command> [<argument>...] 3>&2
# The notice of a wait goes to file descriptor 3, because test-fast.sh keeps the output of its jobs.
# Without a descriptor 3 it goes to stderr.
# DOCS_WAIT_S is the limit of the wait in seconds. Then it ends with code 1 and runs nothing.
# The system frees the lock when the command ends, also after kill -9. A command that runs inside
# the lock and calls this script again does not wait: SITE_LOCK_HELD names the lock file. It is
# the file and not its path, because the path of a folder can be typed in two ways.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec python3 -c '
import fcntl, os, signal, sys, time

# As in a shell, also for the command: Ctrl-C and a closed pipe stop it without a traceback.
if signal.getsignal(signal.SIGINT) != signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
signal.signal(signal.SIGPIPE, signal.SIG_DFL)
try:
    os.fstat(3)
except OSError:
    os.dup2(2, 3)  # or the lock file would get this number, and close(3) below would free the lock
limit = int(sys.argv[2])
lock = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)
file = os.fstat(lock)
name = f"{file.st_dev}:{file.st_ino}"
if os.environ.get("SITE_LOCK_HELD") != name:
    os.environ["SITE_LOCK_HELD"] = name
    os.set_inheritable(lock, True)
    end = time.monotonic() + limit
    told = False
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() > end:
                sys.exit(f"Nothing ran in site/: another run in this folder still has {sys.argv[1]} after {limit} s.")
            if not told:
                os.write(3, b"docs: waiting for another run in this folder\n")
                told = True
            time.sleep(0.5)
os.close(3)
os.execvp(sys.argv[3], sys.argv[3:])' "$ROOT/site/.docs.lock" "${DOCS_WAIT_S:-300}" "$@"
