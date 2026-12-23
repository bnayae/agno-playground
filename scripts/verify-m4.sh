#!/usr/bin/env bash
# M4 acceptance checks. Usage: verify-m4.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
# feedback needs the evaluation from workflow; digest_in_trace needs the feedback row.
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
APP=http://localhost:27778
TICKER="${TICKER:-NVDA}"
# One evaluation takes 2-8 min on CPU.
EVAL_TIMEOUT_S=600
# Only letters and digits: the token goes into SQL LIKE patterns.
TOKEN="verify-m4-$(LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 10)"

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

sql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc "$1" 2>/dev/null
}

EVAL1="$(mktemp)"
EVAL2="$(mktemp)"
"${KUBECTL[@]}" port-forward svc/app 27778:7777 >/dev/null 2>&1 &
PF=$!
cleanup() {
  kill "$PF" 2>/dev/null
  rm -f "$EVAL1" "$EVAL2"
  # Our notes would pull the global market digest down on every run.
  sql "delete from public.feedback where note like 'verify-m4-%'" >/dev/null
  # M5: notes are also Recall vectors; the table may not exist before M5.
  sql "delete from ai.feedback_notes where content like '%verify-m4-%'" >/dev/null
  # M8: every note is also saved as a learning.
  sql "delete from ai.feedback_learnings where content like '%verify-m4-%'" >/dev/null
}
trap cleanup EXIT
for _ in $(seq 1 30); do
  app_curl -s -o /dev/null "$APP/health" && break
  sleep 0.5
done

run_id_of() {
  python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$1" 2>/dev/null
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

# POST /evaluate into file $1 and approve it. Returns 1 unless both give HTTP 200.
evaluate_into() {
  local start code
  start=$(date +%s)
  code="$(app_curl -sS -m "$EVAL_TIMEOUT_S" -X POST -o "$1" -w '%{http_code}' "$APP/evaluate/$TICKER" 2>&1)"
  echo "  evaluate $TICKER: HTTP $code in $(($(date +%s) - start)) s"
  [[ "$code" == "200" ]] && approve_run "$1"
}

FIRST_DONE=""
first_evaluation() {
  [[ -n "$FIRST_DONE" ]] && return "$FIRST_DONE"
  if evaluate_into "$EVAL1"; then FIRST_DONE=0; else FIRST_DONE=1; fi
  return "$FIRST_DONE"
}

# The evaluation ran as the Workflow: its trace has the classify and evaluate step spans, and
# the row is stored after approval. M6: agno 3.3.4 writes the resumed store step as its own
# root trace without a run_id, so store.execute is not in the run's trace.
check_workflow() {
  if ! first_evaluation; then
    fail workflow "$(head -c 300 "$EVAL1")"
    return
  fi
  local run_id steps rows
  run_id="$(run_id_of "$EVAL1")"
  sleep 1 # give the last span write a moment
  steps="$(sql "select string_agg(distinct s.name, ',' order by s.name)
    from ai.agno_spans s join ai.agno_traces t on s.trace_id = t.trace_id
    where t.run_id = '$run_id'
      and s.name in ('Evaluation_Workflow.run', 'classify.execute', 'evaluate.execute')")"
  rows="$(sql "select count(*) from public.evaluations where run_id = '$run_id'")"
  # Count, not compare: the database collation decides the string_agg order.
  if [[ "$(tr ',' '\n' <<<"$steps" | grep -c .)" == "3" && "$rows" == "1" ]]; then
    pass workflow
  else
    fail workflow "run $run_id: spans '$steps', evaluations rows '$rows'"
  fi
}

FEEDBACK_DONE=""
check_feedback() {
  if ! first_evaluation; then
    fail feedback "no evaluation: $(head -c 200 "$EVAL1")"
    return
  fi
  local run_id code rows
  run_id="$(run_id_of "$EVAL1")"
  code="$(app_curl -sS -m 30 -o /dev/null -w '%{http_code}' -X POST "$APP/feedback/$run_id" \
    --data-urlencode "rating_market=2" --data-urlencode "note_market=$TOKEN" 2>&1)"
  rows="$(sql "select count(*) from public.feedback
    where run_id = '$run_id' and dimension = 'market' and rating = 2 and note = '$TOKEN'")"
  if [[ "$code" == "200" && "$rows" == "1" ]]; then
    FEEDBACK_DONE=1
    pass feedback
  else
    fail feedback "run $run_id: HTTP $code, feedback rows '$rows'"
  fi
}

# The next run's Market Analyst sees the note: its own model call carries it.
# The Leader carries every digest too, so only a model span under Market_Analyst.run counts.
check_digest_in_trace() {
  [[ -n "$FEEDBACK_DONE" ]] || check_feedback >/dev/null
  if [[ -z "$FEEDBACK_DONE" ]]; then
    fail digest_in_trace "no feedback row to look for"
    return
  fi
  if ! evaluate_into "$EVAL2"; then
    fail digest_in_trace "second evaluation: $(head -c 200 "$EVAL2")"
    return
  fi
  local run_id line
  run_id="$(run_id_of "$EVAL2")"
  sleep 1
  line="$(sql "select substring(m.attributes->>'input.value' from 'Feedback Digest \(market\)[^\"\\\\]*')
    from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run_id' and a.name = 'Market_Analyst.run' and m.name = 'Ollama.invoke'
      and m.attributes->>'input.value' like '%$TOKEN%'
    limit 1")"
  if [[ -n "$line" ]]; then
    echo "  digest: $line"
    pass digest_in_trace
  else
    fail digest_in_trace "run $run_id: no Market Analyst model span with $TOKEN"
  fi
}

ALL=(workflow feedback digest_in_trace)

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
