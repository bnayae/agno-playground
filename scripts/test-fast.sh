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
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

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
# also after kill -9. Its time counts the wait.
docs_job() {
  python3 -c '
import fcntl, os, sys
lock = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)
os.set_inheritable(lock, True)
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    os.write(3, b"docs: waiting for another run in this folder\n")
    fcntl.flock(lock, fcntl.LOCK_EX)
os.close(3)
os.execvp(sys.argv[2], sys.argv[2:])' \
    "${TMPDIR:-/tmp}/agno-demo-docs-$(cksum <<<"$ROOT" | cut -d ' ' -f 1).lock" \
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
set -m
timed check make check </dev/null >"$OUT/check" 2>&1 &
JOB_PIDS+=("$!")
timed docs docs_job </dev/null 3>&2 >"$OUT/docs" 2>&1 &
JOB_PIDS+=("$!")
timed wiring wiring_job </dev/null >"$OUT/wiring" 2>&1 &
JOB_PIDS+=("$!")
set +m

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
