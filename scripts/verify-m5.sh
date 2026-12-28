#!/usr/bin/env bash
# M5 acceptance checks. Usage: verify-m5.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
# recall: a note on one company reaches another company of the same sector, and a note
# from another sector does not.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# M6: app_curl sends the OS_SECURITY_KEY bearer when `make auth-on` turned it on.
source "$ROOT/scripts/auth.sh"
# Local ports 2xxxx avoid clashing with a running `make ports` and the other verify scripts.
APP=http://localhost:27779
OLLAMA=http://localhost:21435
OLLAMA_LIST=("${KUBECTL[@]}" exec deploy/ollama -- ollama list)
# cluster or host: with host, the models run in Ollama on this machine (docs/adr/0008).
MODEL_SERVER="$("$ROOT/scripts/model-server.sh" show)" || exit 1
if [[ "$MODEL_SERVER" == host ]]; then
  OLLAMA=http://127.0.0.1:11434
  OLLAMA_LIST=("$ROOT/scripts/model-server.sh" list)
fi
FIRST="${FIRST:-NVDA}"
SECOND="${SECOND:-AMD}"
# One evaluation takes 2-8 min on CPU.
EVAL_TIMEOUT_S=600
# Only letters and digits: the tokens go into SQL LIKE patterns.
rand() { LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 10; }
TOKEN="verify-m5-$(rand)"
OTHER="verify-m5-$(rand)"

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

sql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc "$1" 2>/dev/null
}

EVAL1="$(mktemp)"
EVAL2="$(mktemp)"
"${KUBECTL[@]}" port-forward svc/app 27779:7777 >/dev/null 2>&1 &
PF_PIDS=($!)
if [[ "$MODEL_SERVER" == cluster ]]; then
  "${KUBECTL[@]}" port-forward svc/ollama 21435:11434 >/dev/null 2>&1 &
  PF_PIDS+=($!)
fi
cleanup() {
  kill "${PF_PIDS[@]}" 2>/dev/null
  rm -f "$EVAL1" "$EVAL2"
  # Our notes would show up in later runs of this sector, and pull its digests down.
  sql "delete from public.feedback where note like 'verify-m5-%'" >/dev/null
  sql "delete from ai.feedback_notes where content like '%verify-m5-%'" >/dev/null
  # M8: every note is also saved as a learning.
  sql "delete from ai.feedback_learnings where content like '%verify-m5-%'" >/dev/null
}
trap cleanup EXIT
for _ in $(seq 1 30); do
  app_curl -s -o /dev/null "$APP/health" && curl -s -o /dev/null "$OLLAMA/api/version" && break
  sleep 0.5
done

json_field() {
  python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2" 2>/dev/null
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

# POST /evaluate/$1 into file $2 and approve it. Returns 1 unless both give HTTP 200.
evaluate_into() {
  local start code
  start=$(date +%s)
  code="$(app_curl -sS -m "$EVAL_TIMEOUT_S" -X POST -o "$2" -w '%{http_code}' "$APP/evaluate/$1" 2>&1)"
  echo "  evaluate $1: HTTP $code in $(($(date +%s) - start)) s"
  [[ "$code" == "200" ]] && approve_run "$2"
}

# POST one market rating with note $2 for run $1. Prints the HTTP code.
rate_market() {
  app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/feedback/$1" \
    --data-urlencode "rating_market=2" --data-urlencode "note_market=$2" 2>&1
}

# The embedding model is pulled, aliased and serves 768-number vectors.
check_models() {
  local listed dims mismatch
  # The right model on a server that the app does not use proves nothing.
  if ! mismatch="$("$ROOT/scripts/model-server.sh" matches-app 2>&1)"; then
    fail models "$mismatch"
    return
  fi
  listed="$("${OLLAMA_LIST[@]}" 2>/dev/null | grep -c '^nomic-embed-text')"
  dims="$(curl -sS -m 60 "$OLLAMA/api/embed" \
    -d '{"model":"nomic-embed-text","input":"search_query: margins"}' 2>/dev/null |
    python3 -c 'import json, sys; print(len(json.load(sys.stdin)["embeddings"][0]))' 2>/dev/null)"
  if [[ "$listed" == "1" && "$dims" == "768" ]]; then
    pass models
  else
    fail models "nomic-embed-text listed '$listed', embedding size '$dims'"
  fi
}

check_recall() {
  if ! evaluate_into "$FIRST" "$EVAL1"; then
    fail recall "first evaluation: $(head -c 200 "$EVAL1")"
    return
  fi
  local run1 run2 c1 c2 moved sector1 sector2 seen leaked
  run1="$(json_field "$EVAL1" run_id)"
  c1="$(rate_market "$run1" "$TOKEN")"
  c2="$(rate_market "$run1" "$OTHER")"
  # The second note becomes a note from another sector: only its vector row changes.
  moved="$(sql "with moved as (update ai.feedback_notes
    set meta_data = jsonb_set(meta_data, '{sector}', '\"verify-other\"')
    where content like '%$OTHER%' returning id) select count(*) from moved")"
  if [[ "$c1" != "200" || "$c2" != "200" || "$moved" != "1" ]]; then
    fail recall "feedback HTTP $c1/$c2, other-sector rows moved '$moved'"
    return
  fi
  if ! evaluate_into "$SECOND" "$EVAL2"; then
    fail recall "second evaluation: $(head -c 200 "$EVAL2")"
    return
  fi
  run2="$(json_field "$EVAL2" run_id)"
  sector1="$(sql "select sector from public.evaluations where run_id = '$run1'")"
  sector2="$(sql "select sector from public.evaluations where run_id = '$run2'")"
  if [[ -z "$sector1" || "$sector1" != "$sector2" ]]; then
    fail recall "classifier gave $FIRST '$sector1' vs $SECOND '$sector2'; recall needs one sector"
    return
  fi
  sleep 1 # give the last span write a moment
  # Only the <references> block is Recall: the Feedback Digest also lists the newest
  # notes of every sector. The note must reach an Analyst's own model call.
  local refs="substring(m.attributes->>'input.value' from '<references>.*</references>')"
  seen="$(sql "select count(*) from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run2' and a.name like '%\_Analyst.run' and m.name = 'Ollama.invoke'
      and $refs like '%$TOKEN%'")"
  leaked="$(sql "select count(*) from ai.agno_spans m join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run2' and $refs like '%$OTHER%'")"
  if [[ "$seen" =~ ^[0-9]+$ ]] && ((seen >= 1)) && [[ "$leaked" == "0" ]]; then
    echo "  sector $sector1: note from $FIRST reached $seen Analyst model call(s) for $SECOND"
    pass recall
  else
    fail recall "run $run2 ($sector2): Analyst spans with note '$seen', spans with other-sector note '$leaked'"
  fi
}

ALL=(models recall)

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
