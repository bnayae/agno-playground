#!/usr/bin/env bash
# The fast tests: no model, only Postgres. Usage: test-fast.sh  (or make test-fast)
# Runs three jobs at the same time: make check, check-docs.sh all and the wiring tests.
# Prints one line for each job, and the whole output of a failed job.
# Exit code is 0 only when all three passed.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null; then
  echo "FAILED: the fast tests need the cluster of Docker Desktop, for Postgres only. No test ran." >&2
  exit 1
fi
# shellcheck disable=SC2034 # test-env.sh uses it
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# shellcheck source=scripts/test-env.sh
source "$ROOT/scripts/test-env.sh"

JOBS=(check docs wiring)
JOB_PIDS=()
# How long the site checks wait for another run in this folder.
DOCS_WAIT_S="${DOCS_WAIT_S:-300}"
OUT="$(mktemp -d)" || exit 1
load() { uptime | sed 's/.*averages*: *//'; }

# Each job is its own process group, so this also stops pytest, npm and node.
stop_jobs() {
  local pid
  for pid in ${JOB_PIDS[@]+"${JOB_PIDS[@]}"}; do
    kill -TERM -- "-$pid" 2>/dev/null
  done
  for _ in $(seq 1 20); do
    jobs_left || return 0
    sleep 0.25
  done
  for pid in "${JOB_PIDS[@]}"; do
    kill -KILL -- "-$pid" 2>/dev/null
  done
}
jobs_left() {
  local pid
  for pid in ${JOB_PIDS[@]+"${JOB_PIDS[@]}"}; do
    kill -0 -- "-$pid" 2>/dev/null && return 0
  done
  return 1
}
cleanup() {
  trap '' HUP INT TERM
  stop_jobs
  cleanup_test_env
  rm -rf "$OUT"
}
trap cleanup EXIT
exit_on_signals() {
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
}
exit_on_signals

# timed <job> <command>...: saves the seconds of a job.
timed() {
  local name="$1" start=$SECONDS rc
  shift
  "$@"
  rc=$?
  echo $((SECONDS - start)) >"$OUT/$name.seconds"
  return "$rc"
}

# The site checks write into site/ (npm ci, generated pages, dist), so two runs in one folder
# would disturb each other. The second one waits. The system frees the lock when the job ends,
# also after kill -9. Its time counts the wait. The lock file is in the folder itself: the path of
# the folder can be typed in two ways.
docs_job() {
  python3 -c '
import fcntl, os, sys, time
limit = int(sys.argv[2])
end = time.monotonic() + limit
lock = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)
os.set_inheritable(lock, True)
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    os.write(3, b"docs: waiting for another run in this folder\n")
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if time.monotonic() > end:
                sys.exit(f"No site check ran: another run in this folder still has {sys.argv[1]} after {limit} s.")
            time.sleep(0.5)
os.close(3)
os.execvp(sys.argv[3], sys.argv[3:])' \
    "$ROOT/site/.docs.lock" "$DOCS_WAIT_S" \
    "$ROOT/scripts/check-docs.sh" all
}

wiring_job() {
  WIRING_DB_HOST=127.0.0.1 WIRING_DB_PORT="$port" WIRING_DB_NAME="$TEST_DB" \
    uv run pytest -q -m wiring tests/wiring
}

cd "$ROOT" || exit 1
echo "Fast tests start. Load average: $(load)"
if ! { port="$(free_port)" && create_test_db && forward postgres "$port" 5432; }; then
  echo "FAILED: no test database. Is Postgres running (make status)? No test ran." >&2
  exit 1
fi

# With set -m, bash starts each job in its own process group.
# A signal in this part waits until all jobs are in JOB_PIDS, or the cleanup would miss one.
stopped=0
trap 'stopped=129' HUP
trap 'stopped=130' INT
trap 'stopped=143' TERM
set -m
# Without the flags of an outer make: `make -i` would hide a failed check.
timed check env -u MAKEFLAGS -u MFLAGS make check </dev/null >"$OUT/check" 2>&1 &
JOB_PIDS+=("$!")
timed docs docs_job </dev/null 3>&2 >"$OUT/docs" 2>&1 &
JOB_PIDS+=("$!")
timed wiring wiring_job </dev/null >"$OUT/wiring" 2>&1 &
JOB_PIDS+=("$!")
set +m
exit_on_signals
[[ "$stopped" -eq 0 ]] || exit "$stopped"

failed=()
for i in "${!JOBS[@]}"; do
  name="${JOBS[$i]}"
  if wait "${JOB_PIDS[$i]}"; then result=PASS; else
    result=FAIL
    failed+=("$name")
  fi
  echo "$result $name ($(cat "$OUT/$name.seconds" 2>/dev/null || echo "?") s)"
done

for name in ${failed[@]+"${failed[@]}"}; do
  echo
  echo "=== Output of $name ==="
  cat "$OUT/$name"
done
echo
if [[ ${#failed[@]} -gt 0 ]]; then
  echo "FAILED: ${failed[*]}, after $SECONDS s. Load average: $(load)"
  exit 1
fi
echo "PASSED in $SECONDS s. Load average: $(load)"
