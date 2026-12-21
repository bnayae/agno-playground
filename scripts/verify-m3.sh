#!/usr/bin/env bash
# M3 acceptance checks. Usage: verify-m3.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
# delegation and team_session read the evaluation that `evaluate` made (run it first if needed).
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# M6: app_curl sends the OS_SECURITY_KEY bearer when `make auth-on` turned it on.
source "$ROOT/scripts/auth.sh"
# Local port 2xxxx avoids clashing with a running `make ports`.
APP=http://localhost:27777
TICKER="${TICKER:-NVDA}"
# One evaluation takes 2-8 min on CPU.
EVAL_TIMEOUT_S=600

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

EVAL_JSON="$(mktemp)"
"${KUBECTL[@]}" port-forward svc/app 27777:7777 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null; rm -f "$EVAL_JSON"' EXIT
for _ in $(seq 1 30); do
  app_curl -s -o /dev/null "$APP/health" && break
  sleep 0.5
done

sql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc "$1" 2>/dev/null
}

field() {
  python3 -c 'import json, sys; v = json.load(open(sys.argv[1]))[sys.argv[2]]; print(v if isinstance(v, str) else json.dumps(v))' \
    "$EVAL_JSON" "$1"
}

# M6: every evaluation waits for review. Approve the run in JSON file $1. Returns 1 unless 200.
approve_run() {
  local run_id code
  run_id="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$1" 2>/dev/null)"
  code="$(app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/review/$run_id" \
    --data-urlencode "decision=approve" 2>&1)"
  echo "  approve $run_id: HTTP $code"
  [[ "$code" == "200" ]]
}

# Runs one evaluation, approves it, and keeps the reply for the later checks. Returns 1 on failure.
EVAL_DONE=""
run_evaluation() {
  [[ -n "$EVAL_DONE" ]] && return "$EVAL_DONE"
  local start code
  start=$(date +%s)
  code="$(app_curl -sS -m "$EVAL_TIMEOUT_S" -X POST -o "$EVAL_JSON" -w '%{http_code}' "$APP/evaluate/$TICKER" 2>&1)"
  echo "  evaluate $TICKER: HTTP $code in $(($(date +%s) - start)) s"
  if [[ "$code" == "200" ]] && approve_run "$EVAL_JSON"; then EVAL_DONE=0; else EVAL_DONE=1; fi
  return "$EVAL_DONE"
}

check_evaluate() {
  if ! run_evaluation; then
    fail evaluate "$(head -c 300 "$EVAL_JSON")"
    return
  fi
  if python3 - "$EVAL_JSON" <<'PY'; then
import json, sys
r = json.load(open(sys.argv[1]))
c = r["scorecard"]
dims = [d["dimension"] for d in c["dimensions"]]
ok = (
    1 <= len(dims) <= 6
    and set(dims) <= {"news", "market", "sentiment", "fundamentals", "risk", "peer"}
    and len(set(dims)) == len(dims)
    and all(1 <= d["score"] <= 5 for d in c["dimensions"])
    and c["verdict"] in {"Attractive", "Neutral", "Concerning"}
    and 0 <= c["confidence"] <= 1
)
print("  scorecard:", c["verdict"], {d["dimension"]: d["score"] for d in c["dimensions"]},
      "members:", r["members_called"])
sys.exit(0 if ok else 1)
PY
    pass evaluate
  else
    fail evaluate "invalid Scorecard: $(head -c 300 "$EVAL_JSON")"
  fi
}

# The Leader must delegate: the evaluation run's trace holds at least one "<Name>_Analyst.run" span.
check_delegation() {
  if ! run_evaluation; then
    fail delegation "no evaluation: $(head -c 200 "$EVAL_JSON")"
    return
  fi
  local run_id members spans
  run_id="$(field run_id)" # the workflow run id: its trace holds the team run
  members="$(field members_called)"
  if [[ "$members" == "[]" ]]; then
    fail delegation "Leader called no Analyst"
    return
  fi
  sleep 1 # give the last span write a moment
  spans="$(sql "select count(*) from ai.agno_spans s join ai.agno_traces t on s.trace_id = t.trace_id
    where t.run_id = '$run_id' and s.name like '%\_Analyst.run'")"
  if [[ "$spans" =~ ^[0-9]+$ ]] && ((spans >= 1)); then
    pass delegation
  else
    fail delegation "run $run_id: Analyst spans '$spans' (members_called $members)"
  fi
}

# The evaluation's own session is stored as a team session (old rows cannot pass this).
check_team_session() {
  if ! run_evaluation; then
    fail team_session "no evaluation: $(head -c 200 "$EVAL_JSON")"
    return
  fi
  local session_id n
  session_id="$(field team_session_id)"
  n="$(sql "select count(*) from ai.agno_sessions
    where session_id = '$session_id' and session_type = 'team' and team_id = 'evaluation-team'")"
  if [[ "$n" == "1" ]]; then
    pass team_session
  else
    fail team_session "session $session_id: $n team rows"
  fi
}

ALL=(evaluate delegation team_session)

targets=("$@")
[[ ${#targets[@]} -eq 0 || "${targets[0]}" == "all" ]] && targets=("${ALL[@]}")

for t in "${targets[@]}"; do
  if declare -F "check_$t" >/dev/null; then
    "check_$t"
  else
    fail "$t" "unknown check"
  fi
done

[[ $failures -eq 0 ]]
