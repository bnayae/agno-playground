#!/usr/bin/env bash
# M8 acceptance check. Usage: verify-m8.sh [all|learning_in_trace]
# Prints "PASS <name>" or "FAIL <name>: <reason>". Exit code 0 only when every check passed.
# learning_in_trace: in FEEDBACK_MODE=learning a market note reaches the next run's Market
# Analyst as a LearningMachine learning (<relevant_learnings>), not as a Feedback Digest.
# The script switches the app to learning mode and always switches it back to digest.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# M6: app_curl sends the OS_SECURITY_KEY bearer when `make auth-on` turned it on.
source "$ROOT/scripts/auth.sh"
# Local port 2xxxx avoids clashing with a running `make ports` and the other verify scripts.
APP=http://localhost:27781
TICKER="${TICKER:-NVDA}"
# One evaluation takes 2-8 min on CPU.
EVAL_TIMEOUT_S=600
# Only letters and digits: the token goes into SQL LIKE patterns.
TOKEN="verify-m8-$(LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 10)"

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

sql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc "$1" 2>/dev/null
}

PF=""
start_port_forward() {
  [[ -n "$PF" ]] && kill "$PF" 2>/dev/null
  "${KUBECTL[@]}" port-forward svc/app 27781:7777 >/dev/null 2>&1 &
  PF=$!
  for _ in $(seq 1 60); do
    app_curl -s -o /dev/null "$APP/health" && return 0
    sleep 0.5
  done
  return 1
}

# Set FEEDBACK_MODE in the app ConfigMap and restart the app on it.
set_mode() {
  "${KUBECTL[@]}" patch configmap app-config --type merge \
    -p "{\"data\":{\"FEEDBACK_MODE\":\"$1\"}}" >/dev/null &&
    "${KUBECTL[@]}" rollout restart deploy/app >/dev/null &&
    "${KUBECTL[@]}" rollout status deploy/app --timeout=3m >/dev/null
}

EVAL1="$(mktemp)"
EVAL2="$(mktemp)"
# The mode before this script ran; cleanup puts it back (digest if it cannot be read).
PRIOR_MODE="$("${KUBECTL[@]}" get configmap app-config -o jsonpath='{.data.FEEDBACK_MODE}' 2>/dev/null)"
[[ "$PRIOR_MODE" == "digest" || "$PRIOR_MODE" == "learning" ]] || PRIOR_MODE=digest
cleanup() {
  # A second Ctrl-C must not cut the restore short. Bash ignores it here, but it still
  # reaches kubectl (same process group, and kubectl handles SIGINT), so retry.
  trap '' INT TERM
  [[ -n "$PF" ]] && kill "$PF" 2>/dev/null
  rm -f "$EVAL1" "$EVAL2"
  echo "  restoring FEEDBACK_MODE=$PRIOR_MODE"
  local try
  for try in 1 2 3; do
    set_mode "$PRIOR_MODE" && break
    if [[ $try -eq 3 ]]; then
      echo "  WARNING: restore failed: run make feedback-mode M=$PRIOR_MODE"
    else
      echo "  restore attempt $try failed, retrying"
    fi
  done
  # Our notes would pull the market digest down and show up as learnings in later runs.
  sql "delete from public.feedback where note like 'verify-m8-%'" >/dev/null
  sql "delete from ai.feedback_notes where content like '%verify-m8-%'" >/dev/null
  sql "delete from ai.feedback_learnings where content like '%verify-m8-%'" >/dev/null
}
trap cleanup EXIT
trap 'exit 130' INT TERM

run_id_of() {
  python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$1" 2>/dev/null
}

# M6: every evaluation waits for review. Approve the run in JSON file $1. Returns 1 unless 200.
approve_run() {
  local run_id code
  run_id="$(run_id_of "$1")"
  code="$(app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/review/$run_id" \
    --data-urlencode "decision=approve" 2>&1)"
  echo "  approve $run_id: HTTP $code"
  [[ "$code" == "200" ]]
}

# POST /evaluate into file $1 and approve it. Returns 1 unless both give HTTP 200.
evaluate_into() {
  local start code
  start=$(date +%s)
  code="$(app_curl -sS -m "$EVAL_TIMEOUT_S" -X POST -o "$1" -w '%{http_code}' "$APP/evaluate/$TICKER" 2>&1)"
  echo "  evaluate $TICKER: HTTP $code in $(($(date +%s) - start)) s"
  [[ "$code" == "200" ]] && approve_run "$1"
}

check_learning_in_trace() {
  local run_id code learnings line digest
  echo "  switching to FEEDBACK_MODE=learning (restarts the app)"
  if ! set_mode learning || ! start_port_forward; then
    fail learning_in_trace "could not switch the app to learning mode"
    return
  fi
  # Warm-up: the first Classifier call after a restart often times out (models unloaded).
  app_curl -sS -m 180 -o /dev/null "$APP/profile/$TICKER" 2>/dev/null
  if ! evaluate_into "$EVAL1"; then
    fail learning_in_trace "first evaluation: $(head -c 200 "$EVAL1")"
    return
  fi
  run_id="$(run_id_of "$EVAL1")"
  code="$(app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/feedback/$run_id" \
    --data-urlencode "rating_market=2" --data-urlencode "note_market=$TOKEN" 2>&1)"
  learnings="$(sql "select count(*) from ai.feedback_learnings where content like '%$TOKEN%'")"
  if [[ "$code" != "200" || "$learnings" != "1" ]]; then
    fail learning_in_trace "feedback on $run_id: HTTP $code, learnings '$learnings'"
    return
  fi
  if ! evaluate_into "$EVAL2"; then
    fail learning_in_trace "second evaluation: $(head -c 200 "$EVAL2")"
    return
  fi
  run_id="$(run_id_of "$EVAL2")"
  sleep 1 # give the last span write a moment
  # The Market Analyst's own model call: <relevant_learnings> with our note, and no digest.
  # Not a regex: Postgres caps {m,n} at 255, and an invalid pattern returns nothing here.
  line="$(sql "select substring(m.attributes->>'input.value'
      from position('<relevant_learnings>' in m.attributes->>'input.value') for 300)
    from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run_id' and a.name = 'Market_Analyst.run' and m.name = 'Ollama.invoke'
      and m.attributes->>'input.value' like '%<relevant_learnings>%$TOKEN%'
    limit 1")"
  digest="$(sql "select count(*)
    from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run_id' and a.name = 'Market_Analyst.run' and m.name = 'Ollama.invoke'
      and m.attributes->>'input.value' like '%Feedback Digest (market)%'")"
  if [[ -n "$line" && "$digest" == "0" ]]; then
    echo "  learning: $(printf '%s' "$line" | tr '\n' ' ' | head -c 300)"
    pass learning_in_trace
  else
    fail learning_in_trace "run $run_id: learning span '${line:0:80}', digest spans '$digest' (did the Leader ask the Market Analyst?)"
  fi
}

checks=("$@")
if [[ "${#checks[@]}" -eq 0 || "${checks[0]}" == all ]]; then
  checks=(learning_in_trace)
fi
for c in "${checks[@]}"; do
  case "$c" in
    learning_in_trace) check_learning_in_trace ;;
    *) fail "$c" "unknown check" ;;
  esac
done
exit $((failures > 0))
