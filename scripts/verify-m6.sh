#!/usr/bin/env bash
# M6 acceptance checks. Usage: verify-m6.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
# review: an evaluation pauses before saving and is saved after approval (Done when).
# confirm: the Guarded Analyst's tool call waits for confirmation, then the run finishes.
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
APP=http://localhost:27780
TICKER="${TICKER:-NVDA}"
# One evaluation takes 2-8 min on CPU.
EVAL_TIMEOUT_S=600

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

sql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc "$1" 2>/dev/null
}

EVAL="$(mktemp)"
"${KUBECTL[@]}" port-forward svc/app 27780:7777 >/dev/null 2>&1 &
PF_APP=$!
cleanup() {
  kill "$PF_APP" 2>/dev/null
  rm -f "$EVAL"
}
trap cleanup EXIT
for _ in $(seq 1 30); do
  app_curl -s -o /dev/null "$APP/health" && break
  sleep 0.5
done

json_field() {
  python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2" 2>/dev/null
}

# POST /review/$1 with decision $2. Prints the HTTP code.
review() {
  app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/review/$1" \
    --data-urlencode "decision=$2" 2>&1
}

rows_for() {
  sql "select count(*) from public.evaluations where run_id = '$1'"
}

# A run pauses before the store step, shows on the review page, and is saved after approval.
check_review() {
  local start code run_id status page before approved after again
  start=$(date +%s)
  code="$(app_curl -sS -m "$EVAL_TIMEOUT_S" -X POST -o "$EVAL" -w '%{http_code}' "$APP/evaluate/$TICKER" 2>&1)"
  echo "  evaluate $TICKER: HTTP $code in $(($(date +%s) - start)) s"
  if [[ "$code" != "200" ]]; then
    fail review "evaluation: $(head -c 200 "$EVAL")"
    return
  fi
  run_id="$(json_field "$EVAL" run_id)"
  status="$(json_field "$EVAL" status)"
  page="$(app_curl -sS -m 30 -o /dev/null -w '%{http_code}' "$APP/review/$run_id" 2>&1)"
  before="$(rows_for "$run_id")"
  approved="$(review "$run_id" approve)"
  after="$(rows_for "$run_id")"
  again="$(review "$run_id" approve)"
  if [[ "$status" == "paused" && "$page" == "200" && "$before" == "0" && "$approved" == "200" \
    && "$after" == "1" && "$again" == "409" ]]; then
    echo "  run $run_id: paused, then saved after approval"
    pass review
  else
    fail review "run $run_id: status '$status', page $page, rows before '$before', approve $approved, rows after '$after', second approve $again"
  fi
}

# Tool confirmation: the Guarded Analyst pauses before get_current_stock_price and finishes
# after the call is confirmed through the AgentOS continue route.
check_confirm() {
  local out run_id session_id tools done_out
  echo "confirm: two CPU model calls, 1-3 min..." >&2
  out="$(app_curl -sS -m 300 -F "message=What is the current stock price of NVDA? Use the tool." \
    -F stream=false "$APP/agents/guarded-analyst/runs" 2>&1)"
  # The paused tool calls, each marked confirmed: the body the continue route expects.
  if ! tools="$(python3 -c '
import json, sys
d = json.load(sys.stdin)
calls = [t for t in d.get("tools") or [] if t.get("requires_confirmation")]
ok = d.get("status") == "PAUSED" and [t["tool_name"] for t in calls] == ["get_current_stock_price"]
if not ok:
    sys.exit(1)
for t in calls:
    t["confirmed"] = True
print(json.dumps(calls))' <<<"$out" 2>/dev/null)"; then
    fail confirm "run did not pause on get_current_stock_price: $(head -c 300 <<<"$out")"
    return
  fi
  run_id="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])' <<<"$out")"
  session_id="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])' <<<"$out")"
  done_out="$(app_curl -sS -m 300 -F "tools=$tools" -F "session_id=$session_id" -F stream=false \
    "$APP/agents/guarded-analyst/runs/$run_id/continue" 2>&1)"
  if python3 -c '
import json, sys
d = json.load(sys.stdin)
ran = [t for t in d.get("tools") or [] if t.get("tool_name") == "get_current_stock_price"]
sys.exit(0 if d.get("status") == "COMPLETED" and ran and ran[0].get("result") else 1)' \
    <<<"$done_out" 2>/dev/null; then
    echo "  run $run_id: paused on get_current_stock_price, completed after confirmation"
    pass confirm
  else
    fail confirm "run $run_id after confirm: $(head -c 300 <<<"$done_out")"
  fi
}

ALL=(review confirm)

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
