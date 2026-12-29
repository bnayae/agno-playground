# shellcheck shell=bash
# Sourced by the test scripts: free ports, port-forwards, one new test database, the
# settings of the app in the cluster and the live lock.
# Run preflight.sh first and set KUBECTL (an array), as for auth.sh. Then:
#   trap cleanup_test_env EXIT
#   trap 'exit 130' INT TERM
# Call forward and create_test_db in the shell itself, not in $(...): they save what they made,
# and the cleanup only removes that.
# A script that uses the real model also calls take_live_lock first. It calls release_live_lock
# itself, as the last step of its cleanup: cleanup_test_env does not do it.

# The name of this run's database. A value from the environment is not ours.
TEST_DB=""
_made_db=""
# Set while nobody knows if Postgres finished the create.
_create_unsure=""
TEST_FORWARDS=()
_forward_log=""

# Prints a free local port. The system picks a high one, so never 5432, 7777 or 11434.
free_port() {
  python3 -c 'import socket
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    print(s.getsockname()[1])'
}

# forward <svc> <port> <remote>: port-forward on 127.0.0.1. Returns 1 when it does not start.
forward() {
  local svc="$1" port="$2" remote="$3" pid
  case "$port" in
    5432 | 7777 | 11434)
      echo "ERROR: port $port belongs to make ports" >&2
      return 1
      ;;
  esac
  # Not local: the cleanup removes it after Ctrl-C.
  _forward_log="$(mktemp)" || return 1
  "${KUBECTL[@]}" port-forward --address 127.0.0.1 "svc/$svc" "$port:$remote" >"$_forward_log" 2>&1 &
  pid=$!
  TEST_FORWARDS+=("$pid")
  # kubectl prints this line when it listens. An open port alone can belong to another program.
  for _ in $(seq 1 60); do
    if grep -q "^Forwarding from" "$_forward_log"; then
      rm -f "$_forward_log"
      return 0
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  echo "ERROR: no port-forward to svc/$svc: $(tail -1 "$_forward_log")" >&2
  rm -f "$_forward_log"
  return 1
}

# limited <seconds> <command>...: runs a program and kills it after the limit. Then it returns 124.
# The kill comes from outside: kubectl ignores the alarm signal. The program has its own session,
# so a second Ctrl-C does not reach kubectl during the cleanup. The first one stops it here.
# A signal during the start only leaves its number: the kill waits until the program is known.
limited() {
  python3 -c '
import os, signal, subprocess, sys

caught = 0
program = None

def kill():
    if program is not None and program.returncode is None:
        try:
            os.killpg(program.pid, signal.SIGKILL)
        except OSError:
            pass  # it ended by itself in this moment

def stop(number, frame):
    global caught
    caught = caught or number
    kill()

for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    if signal.getsignal(number) != signal.SIG_IGN:
        signal.signal(number, stop)
limit = int(sys.argv[1])
program = subprocess.Popen(sys.argv[2:], start_new_session=True)
if caught:
    kill()
try:
    code = program.wait(timeout=limit)
except subprocess.TimeoutExpired:
    print(f"no answer in {limit} s", file=sys.stderr)
    code = 124
    kill()
    program.wait()
if caught:
    sys.exit(128 + caught)
sys.exit(code if code >= 0 else 128 - code)' "$@"
}

# The limits for one SQL call, in seconds. The cleanup has a short one of its own. Variables with
# these names change them.
SQL_LIMIT_S="${SQL_LIMIT_S:-30}"
CLEANUP_LIMIT_S="${CLEANUP_LIMIT_S:-15}"

# _psql <database> <sql> [<seconds>]
_psql() {
  limited "${3:-$SQL_LIMIT_S}" "${KUBECTL[@]}" exec deploy/postgres -- psql -q -tA -v ON_ERROR_STOP=1 -U agno -d "$1" -c "$2"
}

# Makes a database test_<8 letters> with the vector extension and sets TEST_DB.
create_test_db() {
  local name out
  if [[ -n "$_made_db" ]]; then
    echo "ERROR: this run already has the test database $_made_db" >&2
    return 1
  fi
  name="test_$(head -c 1000 /dev/urandom | LC_ALL=C tr -dc '[:lower:]' | cut -c 1-8)"
  # Saved before the create: Ctrl-C or a lost connection must not leave a database behind.
  TEST_DB="$name"
  _made_db="$name"
  _create_unsure=1
  if ! out="$(_psql postgres "create database $name" 2>&1)"; then
    echo "ERROR: no test database: $out" >&2
    if [[ "$out" == *"already exists"* ]]; then
      TEST_DB=""
      _made_db=""
      _create_unsure=""
    fi
    return 1
  fi
  _create_unsure=""
  if ! out="$(_psql "$name" "create extension vector" 2>&1)"; then
    echo "ERROR: no vector extension in $name: $out" >&2
    return 1
  fi
}

# After an interrupted create, psql in the pod can still go on. Waits up to 5 s for the database.
_wait_for_late_create() {
  local found
  for _ in $(seq 1 10); do
    found="$(_psql postgres "select 1 from pg_database where datname = '$TEST_DB'" "$CLEANUP_LIMIT_S" 2>/dev/null)"
    # 124: Postgres does not answer at all. drop_test_db then says that the database can be there.
    [[ $? -ne 124 ]] || return 0
    [[ "$found" == 1 ]] && return 0
    sleep 0.5
  done
  echo "WARN: the create of $TEST_DB was interrupted. It is not there now. If it shows up later, drop it." >&2
}

# Drops the database in TEST_DB, only when create_test_db made it in this run.
drop_test_db() {
  local LC_ALL=C out
  if [[ ! "$TEST_DB" =~ ^test_[a-z]{8}$ || "$TEST_DB" != "$_made_db" ]]; then
    echo "ERROR: '$TEST_DB' is not a test database of this run" >&2
    return 1
  fi
  if [[ -n "$_create_unsure" ]]; then
    _wait_for_late_create
  fi
  # force: a killed test process can still have an open connection.
  if ! out="$(_psql postgres "drop database if exists $TEST_DB with (force)" "$CLEANUP_LIMIT_S" 2>&1)"; then
    echo "ERROR: the test database $TEST_DB is still there: $out" >&2
    return 1
  fi
  TEST_DB=""
  _made_db=""
  _create_unsure=""
}

# Stops the port-forwards of this run.
stop_forwards() {
  local pid
  for pid in ${TEST_FORWARDS[@]+"${TEST_FORWARDS[@]}"}; do
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
  TEST_FORWARDS=()
}

# stop_forwards for a process that did not start them: when their script died, another program can
# have one of the process ids.
stop_forwards_by_name() {
  local pid
  for pid in ${TEST_FORWARDS[@]+"${TEST_FORWARDS[@]}"}; do
    if [[ "$(ps -ww -o command= -p "$pid" 2>/dev/null)" == *kubectl*" port-forward --address 127.0.0.1 "* ]]; then
      kill "$pid" 2>/dev/null
    fi
  done
}

# Stops the port-forwards of this run and drops its database. Safe to call twice.
# Returns 1 when the database is still there.
cleanup_test_env() {
  # A second Ctrl-C must not stop the cleanup halfway.
  trap '' INT TERM
  stop_forwards
  if [[ -n "$_forward_log" ]]; then
    rm -f "$_forward_log"
  fi
  if [[ -n "$_made_db" ]]; then
    TEST_DB="$_made_db"
    drop_test_db
  fi
}

# _kubectl_until <SECONDS value> <arguments>...: kubectl, stopped at that moment of the clock SECONDS.
_kubectl_until() {
  local left=$(($1 - SECONDS))
  shift
  if ((left <= 0)); then
    echo "no time left" >&2
    return 124
  fi
  limited "$left" "${KUBECTL[@]}" "$@"
}

# set_app_config <seconds> <KEY=VALUE>...: changes ConfigMap app-config, restarts the app, and waits
# until the old pod is gone: before that, exec and port-forward can still reach it.
# Prints only errors. Returns 124 when the time is over.
set_app_config() {
  local end=$((SECONDS + $1)) data old
  shift
  data="$(python3 -c 'import json, sys
print(json.dumps({"data": dict(pair.split("=", 1) for pair in sys.argv[1:])}))' "$@")" || return 1
  old="$(_kubectl_until "$end" get pods -l app=app --field-selector=status.phase=Running -o name)" || return
  _kubectl_until "$end" patch configmap app-config --type merge -p "$data" >/dev/null || return
  _kubectl_until "$end" rollout restart deploy/app >/dev/null || return
  _kubectl_until "$end" rollout status deploy/app >/dev/null || return
  # An app with a running evaluation needs more than 30 s to stop, the default limit of kubectl wait.
  # shellcheck disable=SC2086 # a list of pod names, split on purpose
  [[ -z "$old" ]] || _kubectl_until "$end" wait --for=delete $old --timeout=1h >/dev/null
}

# "<pod> <restarts>" of Ollama in the cluster: a new pod counts too. Empty when nobody knows.
ollama_restarts() {
  limited "$CLEANUP_LIMIT_S" "${KUBECTL[@]}" get pods -l app=ollama --no-headers 2>/dev/null \
    -o custom-columns='N:.metadata.name,R:.status.containerStatuses[0].restartCount'
}

# report_ollama_restart <earlier output of ollama_restarts> <when>
report_ollama_restart() {
  local now
  [[ -n "$1" ]] || return 0
  if ! now="$(ollama_restarts)" || [[ -z "$now" ]]; then
    echo "WARN: cannot see if the Ollama pod restarted $2" >&2
  elif [[ "$now" != "$1" ]]; then
    echo "WARN: the Ollama pod restarted $2" >&2
  fi
}

# One live run at a time for this user, in all folders: Ollama answers one request at a time.
_live_lock="${TMPDIR:-/tmp}"
_live_lock="${_live_lock%/}/agno-demo-live.lock"

# _change_live_lock take: tries once. Prints "taken", or the process id of the run that has the lock.
# _change_live_lock release: removes the lock when it belongs to this run.
# The folder holds the id and the start time of its process: after a restart of the machine,
# another program can have the same id. The system lock on the parent folder lets only one run
# at a time look at the folder and change it. It ends with this python, also after kill -9.
_change_live_lock() {
  python3 -c '
import calendar, fcntl, os, shutil, signal, subprocess, sys, time
from pathlib import Path

signal.signal(signal.SIGINT, signal.SIG_IGN)  # never stop halfway
action, lock, me = sys.argv[1], Path(sys.argv[2]), sys.argv[3]

def started(pid):
    """The start time of a process. Empty when it is gone."""
    env = {**os.environ, "LC_ALL": "C", "TZ": "UTC"}
    ps = ["ps", "-o", "stat=,lstart=", "-p", pid]
    state, _, start = subprocess.run(ps, env=env, capture_output=True, text=True).stdout.strip().partition(" ")
    return "" if state.startswith("Z") else " ".join(start.split())

def same_time(one, other):
    """On Linux, ps can show another second for the same process at each call."""
    try:
        times = [calendar.timegm(time.strptime(text, "%a %b %d %H:%M:%S %Y")) for text in (one, other)]
    except ValueError:
        return one == other
    return abs(times[0] - times[1]) <= 2

def read(name):
    try:
        return (lock / name).read_text().strip()
    except FileNotFoundError:
        return ""

parent = os.open(lock.parent, os.O_RDONLY)
fcntl.flock(parent, fcntl.LOCK_EX)
if action == "release":
    if read("pid") == me:
        shutil.rmtree(lock)
    sys.exit()
if lock.exists():
    pid = read("pid")
    now = started(pid) if pid.isdigit() else ""
    saved = read("started")
    if now and (not saved or same_time(saved, now)):
        print(pid)
        sys.exit()
    print(f"removed the lock of a run that is gone (pid {pid or chr(63)})", file=sys.stderr)
    shutil.rmtree(lock)
lock.mkdir()
(lock / "started").write_text(started(me))
(lock / "pid").write_text(me)
print("taken")' "$1" "$_live_lock" "$$"
}

# Waits until this run has the lock. Returns 1 when the lock cannot be made.
# The full run (verify-all.sh) has the lock for all its parts and puts its process id into
# LIVE_LOCK_HOLDER, so its own parts do not wait for it. They do not release its lock.
take_live_lock() {
  local holder told=""
  while true; do
    holder="$(_change_live_lock take)" || {
      echo "ERROR: cannot make the lock $_live_lock" >&2
      return 1
    }
    [[ "$holder" != taken && "$holder" != "${LIVE_LOCK_HOLDER:-}" ]] || return 0
    if [[ "$holder" != "$told" ]]; then
      echo "waiting for another live run (pid $holder)"
      told="$holder"
    fi
    sleep 2
  done
}

# Removes the lock only when it belongs to this run. Safe to call twice.
release_live_lock() {
  if [[ "$(cat "$_live_lock/pid" 2>/dev/null)" == "$$" ]]; then
    _change_live_lock release
  fi
}
