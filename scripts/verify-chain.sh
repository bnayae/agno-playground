#!/usr/bin/env bash
# Shared evaluations on the real qwen3:1.7b, with the checks of M3 to M6 and M8.
# Usage: verify-chain.sh local|cluster
#   local    two evaluations. The app of this folder as a process on this machine, with a new
#            database (make test-branch)
#   cluster  three evaluations. The app that runs in the cluster, with the demo database. It must use
#            qwen3:1.7b and the feedback mode digest. The third one runs in the mode learning, and
#            then the script puts the mode back. The saved evaluations stay, the notes do not
# Prints "PASS <name>", "FAIL <name>: <reason>" or "NOT RUN <name>: <reason>" for each check.
# The last line and the exit code say the result: PASSED 0, FAILED 1, INCOMPLETE 3 (nothing
# failed, but at least one check did not run). After a signal: STOPPED, and 128 + the signal.
# When the cleanup leaves something behind, the result is FAILED cleanup, and it names what is left.
# CHAIN_LIMIT_S is the limit in seconds, default 900. The wait for another live run is not in it.
set -uo pipefail

MODE="${1:-}"
if [[ $# -ne 1 || ! "$MODE" =~ ^(local|cluster)$ ]]; then
  echo "usage: verify-chain.sh local|cluster" >&2
  exit 1
fi
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL=qwen3:1.7b
FIRST=NVDA
SECOND=AMD
LIMIT="${CHAIN_LIMIT_S:-900}"
# The first Classifier call after a start can take long.
WARM_UP_S=180
APP_START_S=180
# A change of the feedback mode restarts the app.
SWITCH_S=180
# After a cut-off call, the cleanup looks this long for a note that is still on its way.
LATE_NOTE_S="${LATE_NOTE_S:-20}"

if [[ ! "$LIMIT" =~ ^[1-9][0-9]{0,5}$ ]]; then
  echo "FAILED setup: CHAIN_LIMIT_S must be a number of seconds, not '$LIMIT'" >&2
  exit 1
fi
if ! "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS"; then
  echo "FAILED setup: this needs the cluster of Docker Desktop. No check ran." >&2
  exit 1
fi
if ! SERVER="$("$ROOT/scripts/model-server.sh" show)"; then
  echo "FAILED setup: no valid model server. No check ran." >&2
  exit 1
fi
# The sectors of the Classifier: their number, and the list as JSON. Not with an import: the full
# run does not need the packages of the app. The names go into SQL, so other letters are an error.
if ! sectors="$(python3 -c '
import ast, json, re, sys
[value] = [node.value for node in ast.parse(open(sys.argv[1]).read()).body
           if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "SECTORS"]
names = ast.literal_eval(value)
if not names or len(set(names)) != len(names) or not all(re.fullmatch("[a-z]+( [a-z]+)*", n) for n in names):
    sys.exit(f"unexpected names: {names}")
print(len(names))
print(json.dumps(names))' "$ROOT/src/agno_demo/profile.py")"; then
  echo "FAILED setup: cannot read SECTORS in src/agno_demo/profile.py. No check ran." >&2
  exit 1
fi
{ read -r SECTOR_COUNT && read -r SECTORS; } <<<"$sectors"
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# shellcheck source=scripts/test-env.sh
source "$ROOT/scripts/test-env.sh"

CHECKS=(evaluate review delegation team_session workflow feedback learning digest_in_trace recall)
[[ "$MODE" == local ]] || CHECKS+=(learning_in_trace)
REPORTED=" "
FAILED=()
NOT_RUN=()
# Why the checks that are not reported yet did not run.
STOP="the run ended early"

DB=""
APP=""
APP_PID=""
CURL_PID=""
APP_AUTH=()
# Set when a step was cut off because the time is over.
OVER=""
# Set while a note may still be on its way into the demo database.
NOTE_OPEN=""
# Set before the first note leaves. Without it, the cleanup has no notes to delete.
NOTE_SENT=""
# The feedback mode to put back. Set just before this run changes it.
MODE_BEFORE=""
# What the cleanup could not delete or put back.
LEFT=""
FINISHED=""
# The notes of this run. The words are letters, digits and dashes: they go into LIKE patterns.
WORD="verify-chain-$(head -c 1000 /dev/urandom | LC_ALL=C tr -dc 'a-z0-9' | cut -c 1-10)"
NOTE="$WORD-same"
OTHER="$WORD-other"
# The rest of both notes. It is close to the tasks of the Analysts, so recall finds our note also
# when a reader has notes of their own in the same sector. The dot ends the name of the note.
ABOUT=". Find recent news, the price trend and public opinion about Advanced Micro Devices, Inc."

load() { uptime | sed 's/.*averages*: *//'; }
# Nothing is left after a step was cut off, also when the clock shows a last second.
time_left() { if [[ -n "$OVER" ]]; then echo 0; else echo $((LIMIT - SECONDS)); fi; }

pass() {
  REPORTED+="$1 "
  echo "PASS $1"
}
fail() {
  REPORTED+="$1 "
  FAILED+=("$1")
  echo "FAIL $1: $2"
}
not_run() {
  REPORTED+="$1 "
  NOT_RUN+=("$1")
  echo "NOT RUN $1: $2"
}
reported() { [[ "$REPORTED" == *" $1 "* ]]; }
# failed <name> <reason>: the last step of a check gave no expected result. When the limit cut
# this step off, nobody knows its result.
failed() {
  if [[ -n "$OVER" ]]; then not_run "$1" "$STOP"; else fail "$1" "$2"; fi
}
# A check with several steps: WRONG="", then `expect` after each step, then `conclude`.
# A wrong value of a finished step is a fault, also when the limit cuts off a later step.
WRONG=""
# expect <what> <expected> <actual>
expect() {
  # This step was cut off, or did not start.
  [[ -z "$OVER" ]] || return 0
  [[ "$3" == "$2" ]] || WRONG+="${WRONG:+, }$1 '$3' (expected $2)"
}
# conclude <name> <subject>
conclude() {
  if [[ -n "$WRONG" ]]; then
    fail "$1" "$2: $WRONG"
    return 1
  elif [[ -n "$OVER" ]]; then
    not_run "$1" "$STOP"
    return 1
  fi
  pass "$1"
}
# The model decided otherwise. The wiring tests prove this logic, so a branch may go on.
# The full run needs the proof.
model_choice() {
  if [[ "$MODE" == local ]]; then not_run "$1" "$2"; else fail "$1" "$2"; fi
}
time_is_over() {
  OVER=1
  STOP="the time is over ($LIMIT s)"
}

# --- Cleanup ---

stop_app() {
  [[ -n "$APP_PID" ]] || return 0
  # Its own process group, so this also stops what uv started.
  kill -TERM -- "-$APP_PID" 2>/dev/null
  for _ in $(seq 1 20); do
    kill -0 -- "-$APP_PID" 2>/dev/null || break
    sleep 0.25
  done
  kill -KILL -- "-$APP_PID" 2>/dev/null
  wait "$APP_PID" 2>/dev/null
  APP_PID=""
}

left_behind() { LEFT+="${LEFT:+, }$1"; }

# Only for the demo database: a test database goes away with its notes.
# Returns 1 when notes can still be there.
delete_own_notes() {
  local end=$SECONDS rc
  [[ "$MODE" == cluster && "$DB" == agno && -n "$NOTE_SENT" ]] || return 0
  # After Ctrl-C the app can still be saving a note: look again for a while.
  [[ -z "$NOTE_OPEN" ]] || end=$((SECONDS + LATE_NOTE_S))
  while true; do
    _psql "$DB" "delete from public.feedback where note like '$WORD%';
      delete from ai.feedback_notes where content like '%$WORD%';
      delete from ai.feedback_learnings where content like '%$WORD%'" "$CLEANUP_LIMIT_S" >/dev/null
    rc=$?
    if [[ "$rc" -ne 0 ]]; then
      echo "WARN: notes with $WORD may still be in the demo database" >&2
    fi
    # 124: Postgres does not answer. More tries would keep the lock for nothing.
    if [[ "$rc" -eq 124 ]] || ((SECONDS >= end)); then break; fi
    sleep 2
  done
  # Only the last try counts: it also deletes what the tries before did not.
  [[ "$rc" -eq 0 ]]
}

# Only this run changed it, so only this run puts it back. Returns 1 when it is not back.
put_feedback_mode_back() {
  local mode="$MODE_BEFORE"
  [[ -n "$mode" ]] || return 0
  echo "  putting FEEDBACK_MODE=$mode back"
  for _ in 1 2; do
    if set_app_config "$SWITCH_S" "FEEDBACK_MODE=$mode"; then
      MODE_BEFORE=""
      return 0
    fi
  done
  echo "WARN: FEEDBACK_MODE is not back. Run make feedback-mode M=$mode" >&2
  return 1
}

cleanup() {
  # A second Ctrl-C, or a closed pipe, must not stop the cleanup halfway.
  trap '' HUP INT TERM PIPE
  if [[ -n "$CURL_PID" ]]; then
    kill "$CURL_PID" 2>/dev/null
    wait "$CURL_PID" 2>/dev/null
    CURL_PID=""
  fi
  stop_app
  delete_own_notes || left_behind "notes with $WORD in the demo database"
  # It fails only when the test database is still there. Then TEST_DB still has the name.
  cleanup_test_env || left_behind "test database $TEST_DB"
  put_feedback_mode_back || left_behind "FEEDBACK_MODE is not back to $MODE_BEFORE"
  rm -rf "$TMP"
  # Last: the next run may start only when this one is gone.
  release_live_lock
}
# shellcheck disable=SC2329 # the trap calls it
on_exit() {
  local rc=$?
  [[ -z "$FINISHED" ]] || return "$rc"
  cleanup
  echo "STOPPED before the end, after $SECONDS s. This is not a pass.${LEFT:+ Left behind: $LEFT.}"
}
exit_on_signals() {
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
}
TMP="$(mktemp -d)" || exit 1
trap on_exit EXIT
exit_on_signals

# --- The result ---

finish() {
  local name result rc end
  for name in "${CHECKS[@]}"; do
    reported "$name" || not_run "$name" "$STOP"
  done
  if [[ ${#FAILED[@]} -gt 0 ]]; then explain; fi
  # The restart that puts the feedback mode back also ends an evaluation.
  if [[ -n "$OVER" && "$MODE" == cluster && -z "$MODE_BEFORE" ]]; then
    echo "WARN: an evaluation can still be running in the pod. It slows down the next run." >&2
  fi
  end="$(load)"
  # Before the result: a run that leaves something behind is not a pass.
  cleanup
  [[ -z "$LEFT" ]] || fail cleanup "left behind: $LEFT"
  if [[ ${#FAILED[@]} -gt 0 ]]; then
    result="FAILED ${FAILED[*]}${LEFT:+ (left behind: $LEFT)}," rc=1
  elif [[ ${#NOT_RUN[@]} -gt 0 ]]; then
    result="INCOMPLETE, not run: ${NOT_RUN[*]}," rc=3
  else
    result="PASSED" rc=0
  fi
  FINISHED=1
  echo "$result after $SECONDS s. Load average: $LOAD_START at the start, $end at the end."
  exit "$rc"
}

# What a reader needs to tell a broken environment from broken code.
explain() {
  local pid
  for pid in ${TEST_FORWARDS[@]+"${TEST_FORWARDS[@]}"}; do
    kill -0 "$pid" 2>/dev/null || echo "WARN: a port-forward of this run stopped by itself" >&2
  done
  report_ollama_restart "$RESTARTS" "during this run"
  if [[ -s "$TMP/app.log" ]]; then
    echo "=== The last lines of the app ==="
    tail -20 "$TMP/app.log"
    echo "==="
  fi
}

# --- Calls with a limit ---

# http <seconds> <reply file> <curl arguments>...: sets CODE and HTTP_ERROR.
# Returns 1 when there is no HTTP answer. curl runs in the background, because bash handles a
# signal only after a command in the foreground ends.
http() {
  local limit="$1" file="$2" left cut="" rc
  shift 2
  CODE=000 HTTP_ERROR=""
  : >"$file"
  left="$(time_left)"
  if ((left <= 0)); then
    time_is_over
    return 1
  fi
  if ((limit >= left)); then limit="$left" cut=1; fi
  curl ${APP_AUTH[@]+"${APP_AUTH[@]}"} --noproxy '*' -sS -m "$limit" -o "$file" \
    -w '%{http_code}' "$@" >"$TMP/code" 2>"$TMP/curl.err" </dev/null &
  CURL_PID=$!
  wait "$CURL_PID"
  rc=$?
  CURL_PID=""
  if [[ "$rc" -eq 0 ]]; then
    CODE="$(cat "$TMP/code")"
    return 0
  fi
  HTTP_ERROR="$(tail -1 "$TMP/curl.err")"
  if [[ "$rc" -eq 28 && -n "$cut" ]]; then time_is_over; fi
  return 1
}

# answer <reply file>: the last HTTP answer, for a FAIL line.
answer() { echo "HTTP $CODE ${HTTP_ERROR:-$(head -c 300 "$1")}"; }

# sql <query>: sets OUT, also to the error. Returns 1 on an error.
sql() {
  local limit="$SQL_LIMIT_S" left cut="" rc
  OUT=""
  left="$(time_left)"
  if ((left <= 0)); then
    time_is_over
    return 1
  fi
  if ((limit >= left)); then limit="$left" cut=1; fi
  OUT="$(_psql "$DB" "$1" "$limit" 2>"$TMP/sql.err" </dev/null)"
  rc=$?
  [[ "$rc" -ne 0 ]] || return 0
  OUT="SQL error: $(head -c 200 "$TMP/sql.err")"
  if [[ "$rc" -eq 124 && -n "$cut" ]]; then time_is_over; fi
  return 1
}

# json <file> <key>
json() {
  python3 -c '
import json, sys
value = json.load(open(sys.argv[1]))[sys.argv[2]]
print(value if isinstance(value, str) else json.dumps(value))' "$1" "$2" 2>/dev/null
}

# --- Setup ---

setup_failed() {
  fail setup "$1"
  STOP="the setup failed"
}

wait_for_app() {
  local end=$((SECONDS + APP_START_S))
  while ((SECONDS < end)); do
    if [[ -n "$APP_PID" ]] && ! kill -0 "$APP_PID" 2>/dev/null; then
      setup_failed "the app stopped at its start"
      return 1
    fi
    http 5 "$TMP/health" "$APP/health" && [[ "$CODE" == 200 ]] && return 0
    [[ -z "$OVER" ]] || return 1
    sleep 0.5
  done
  setup_failed "the app does not answer on /health after $APP_START_S s"
  return 1
}

# When this script dies from kill -9, no cleanup runs. This stops the app within seconds, or its
# evaluation would go on and slow down the next run. The database stays.
watch_parent() {
  while kill -0 "$$" 2>/dev/null; do sleep 2; done
  stop_forwards_by_name
  kill -KILL 0
}

start_app() {
  local ollama="$1" app_port="$2" db_port="$3" otlp_port="$4" variable stopped=0 clean=()
  # Settings of the shell that would change the app, or send it to another server.
  for variable in $(compgen -e); do
    case "$variable" in
      PG* | OS_SECURITY_KEY | JWT_* | AUTHORIZATION_ENABLED | OLLAMA_API_KEY | OTEL_*) clean+=(-u "$variable") ;;
    esac
  done
  # A signal in this part waits until APP_PID is known, or the cleanup would miss the app.
  trap 'stopped=129' HUP
  trap 'stopped=130' INT
  trap 'stopped=143' TERM
  # With set -m, bash starts the app in its own process group.
  set -m
  (
    set +m
    cd "$ROOT" || exit 1
    watch_parent &
    exec env ${clean[@]+"${clean[@]}"} \
      OLLAMA_HOST="$ollama" SYSTEM1_MODEL=gemma3:270m SYSTEM2_MODEL="$MODEL" \
      EMBED_MODEL=nomic-embed-text TEAM_MODE=coordinate FEEDBACK_MODE=digest \
      DB_HOST=127.0.0.1 DB_PORT="$db_port" POSTGRES_DB="$TEST_DB" \
      POSTGRES_USER=agno POSTGRES_PASSWORD=agno \
      OTEL_EXPORTER_OTLP_ENDPOINT="http://127.0.0.1:$otlp_port" \
      OTEL_SERVICE_NAME=agno-demo-app AGNO_TELEMETRY=false \
      NO_PROXY="127.0.0.1,localhost${NO_PROXY:+,$NO_PROXY}" \
      no_proxy="127.0.0.1,localhost${no_proxy:+,$no_proxy}" \
      uv run uvicorn agno_demo.main:app --host 127.0.0.1 --port "$app_port"
  ) </dev/null >"$TMP/app.log" 2>&1 &
  APP_PID=$!
  set +m
  exit_on_signals
  [[ "$stopped" -eq 0 ]] || exit "$stopped"
}

setup_local() {
  local app_port db_port otlp_port ollama_port ollama=http://127.0.0.1:11434
  if ! create_test_db; then
    setup_failed "no test database. Is Postgres running (make status)?"
    return 1
  fi
  DB="$TEST_DB"
  if ! { db_port="$(free_port)" && forward postgres "$db_port" 5432 &&
    otlp_port="$(free_port)" && forward aspire-dashboard "$otlp_port" 18889; }; then
    setup_failed "Postgres or Aspire cannot be reached (make status)"
    return 1
  fi
  if [[ "$SERVER" == cluster ]]; then
    if ! { ollama_port="$(free_port)" && forward ollama "$ollama_port" 11434; }; then
      setup_failed "Ollama in the cluster cannot be reached (make status)"
      return 1
    fi
    ollama="http://127.0.0.1:$ollama_port"
  elif ! "$ROOT/scripts/model-server.sh" check; then
    # Also when `make ports` puts the Ollama of the cluster on this address: the wrong server.
    setup_failed "the Ollama of this machine is not ready"
    return 1
  fi
  if ! app_port="$(free_port)"; then
    setup_failed "no free port"
    return 1
  fi
  APP="http://127.0.0.1:$app_port"
  start_app "$ollama" "$app_port" "$db_port" "$otlp_port"
  echo "  database $TEST_DB, app on port $app_port (pid $APP_PID), Ollama: $SERVER"
  wait_for_app
}

# Sets APP to a new port-forward to the app in the cluster.
open_app() {
  local app_port
  if ! { app_port="$(free_port)" && forward app "$app_port" 7777; }; then
    setup_failed "the app in the cluster cannot be reached (make status)"
    return 1
  fi
  APP="http://127.0.0.1:$app_port"
  wait_for_app
}

setup_cluster() {
  local plain=("${KUBECTL[@]}")
  DB=agno
  # Its key, when `make auth-on` is active. In local mode the app has no key.
  KUBECTL=(limited "$SQL_LIMIT_S" "${plain[@]}")
  # shellcheck source=scripts/auth.sh
  source "$ROOT/scripts/auth.sh"
  KUBECTL=("${plain[@]}")
  open_app
}

# right_settings <feedback mode>: a pass with another model would prove nothing. The pod is asked,
# not the ConfigMap: a change there works only after a restart. In local mode this script itself
# sets both values.
right_settings() {
  local wanted="$1" settings model feedback
  [[ "$MODE" == cluster ]] || return 0
  if ! settings="$(limited "$SQL_LIMIT_S" "${KUBECTL[@]}" exec deploy/app -- printenv SYSTEM2_MODEL FEEDBACK_MODE 2>&1)"; then
    setup_failed "cannot read the settings of the app: $settings"
    return 1
  fi
  { read -r model && read -r feedback; } <<<"$settings"
  if [[ "$model" != "$MODEL" ]]; then
    STOP="the app in the cluster uses the model $model, not $MODEL"
    cat >&2 <<EOF
ERROR: $STOP. Set it, and run this again:
  ${KUBECTL[*]} patch configmap app-config --type merge -p '{"data":{"SYSTEM2_MODEL":"$MODEL"}}'
  ${KUBECTL[*]} rollout restart deploy/app
  ${KUBECTL[*]} rollout status deploy/app --timeout=3m
EOF
    return 1
  fi
  if [[ "$feedback" != "$wanted" ]]; then
    STOP="the app in the cluster uses the feedback mode $feedback, not $wanted"
    # A new run starts in digest, also when this one stopped at evaluation 3.
    [[ "$wanted" == digest ]] || echo "This script itself switches the app to $wanted for evaluation 3, but the app does not use it." >&2
    echo "ERROR: $STOP. Run make feedback-mode M=digest, and run this again." >&2
    return 1
  fi
}

# --- The evaluations ---

# evaluate <ticker> <reply file>. Returns 1 unless HTTP 200.
evaluate() {
  local start=$SECONDS
  http "$LIMIT" "$2" -X POST "$APP/evaluate/$1"
  echo "  evaluate $1: HTTP $CODE in $((SECONDS - start)) s"
  [[ "$CODE" == 200 ]]
}

# approve <run id>: sets CODE.
approve() { http 60 "$TMP/approve" -X POST "$APP/review/$1" --data-urlencode "decision=approve"; }

# From m3: a valid Scorecard.
check_evaluate() {
  if python3 - "$1" <<'PY'; then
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
    fail evaluate "invalid Scorecard: $(head -c 300 "$1")"
  fi
}

# From m6: the run waits, shows on the review page, and is saved once, after approval.
# Sets SAVED when the approval worked.
SAVED=""
check_review() {
  local run_id="$1" rows
  rows="select count(*) from public.evaluations where run_id = '$run_id'"
  WRONG=""
  expect status paused "$2"
  http 30 "$TMP/page" "$APP/review/$run_id"
  expect "review page" 200 "$CODE"
  sql "$rows"
  expect "rows before approval" 0 "$OUT"
  approve "$run_id"
  expect approval 200 "$CODE"
  [[ "$CODE" != 200 ]] || SAVED=1
  sql "$rows"
  expect "rows after approval" 1 "$OUT"
  approve "$run_id"
  expect "second approval" 409 "$CODE"
  conclude review "run $run_id"
}

# From m3: the trace of the run holds at least one "<Name>_Analyst.run" span.
check_delegation() {
  local run_id="$1" members="$2"
  if [[ "$members" == "[]" ]]; then
    fail delegation "Leader called no Analyst"
    return
  fi
  sql "select count(*) from ai.agno_spans s join ai.agno_traces t on s.trace_id = t.trace_id
    where t.run_id = '$run_id' and s.name like '%\_Analyst.run'"
  if [[ "$OUT" =~ ^[0-9]+$ ]] && ((OUT >= 1)); then
    pass delegation
  else
    failed delegation "run $run_id: Analyst spans '$OUT' (members_called $members)"
  fi
}

# From m3: the session of the evaluation is stored as a team session.
check_team_session() {
  sql "select count(*) from ai.agno_sessions
    where session_id = '$1' and session_type = 'team' and team_id = 'evaluation-team'"
  if [[ "$OUT" == 1 ]]; then pass team_session; else failed team_session "session $1: '$OUT' team rows"; fi
}

# From m4: the trace has the workflow and its two steps, and the row is saved. The resumed store
# step is a trace of its own without a run id (agno 3.3.4), so it is not checked here.
check_workflow() {
  local run_id="$1"
  WRONG=""
  sql "select count(distinct s.name) from ai.agno_spans s
    join ai.agno_traces t on s.trace_id = t.trace_id
    where t.run_id = '$run_id'
      and s.name in ('Evaluation_Workflow.run', 'classify.execute', 'evaluate.execute')"
  expect "spans of the workflow and its steps" 3 "$OUT"
  sql "select count(*) from public.evaluations where run_id = '$run_id'"
  expect "evaluations rows" 1 "$OUT"
  conclude workflow "run $run_id"
}

# rate_market <run id> <note>: sets CODE.
rate_market() {
  NOTE_OPEN=1 NOTE_SENT=1
  if http 60 "$TMP/feedback" -X POST "$APP/feedback/$1" \
    --data-urlencode "rating_market=2" --data-urlencode "note_market=$2"; then
    NOTE_OPEN=""
  fi
}

# From m4: each note is one row with its run, dimension and rating.
check_feedback() {
  local run_id="$1"
  WRONG=""
  rate_market "$run_id" "$NOTE$ABOUT"
  expect "first note" 200 "$CODE"
  rate_market "$run_id" "$OTHER$ABOUT"
  expect "second note" 200 "$CODE"
  sql "select count(distinct note) || ' notes in ' || count(*) || ' rows' from public.feedback
    where run_id = '$run_id' and dimension = 'market' and rating = 2 and note in ('$NOTE$ABOUT', '$OTHER$ABOUT')"
  expect "feedback table" "2 notes in 2 rows" "$OUT"
  conclude feedback "run $run_id"
}

# From m8: exactly one learning for each note.
check_learning() {
  sql "select count(*) filter (where content like '%$NOTE%') || ' and ' ||
    count(*) filter (where content like '%$OTHER%') from ai.feedback_learnings"
  if [[ "$OUT" == "1 and 1" ]]; then pass learning; else failed learning "learnings for the two notes: '$OUT'"; fi
}

# From m4: the note is in the prompt of the Market Analyst's own model call. The Leader carries
# every digest too, so only a model span under Market_Analyst.run counts. The dot after the name
# leaves out the copies for recall: they are in the same prompt.
check_digest_in_trace() {
  local run_id="$1" members="$2" asked
  sql "select count(*) from ai.agno_spans s join ai.agno_traces t on s.trace_id = t.trace_id
    where t.run_id = '$run_id' and s.name = 'Market_Analyst.run'"
  asked="$OUT"
  # Both must say so: a lost trace is a failure, not a choice of the model.
  if [[ "$asked" == 0 && "$members" != *'"Market Analyst"'* ]]; then
    model_choice digest_in_trace "the Leader did not ask the Market Analyst for $SECOND (it asked $members)"
    return
  fi
  if [[ ! "$asked" =~ ^[1-9][0-9]*$ ]]; then
    failed digest_in_trace "run $run_id: Market Analyst runs in the trace '$asked', but the app says it asked $members"
    return
  fi
  sql "select substring(m.attributes->>'input.value' from 'Feedback Digest \(market\)[^\"\\\\]*')
    from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run_id' and a.name = 'Market_Analyst.run' and m.name = 'Ollama.invoke'
      and m.attributes->>'input.value' like '%$NOTE.%'
    limit 1"
  if [[ "$OUT" == "Feedback Digest (market)"* ]]; then
    echo "  digest: $OUT"
    pass digest_in_trace
  else
    failed digest_in_trace "run $run_id: no Market Analyst model span with $NOTE in $asked runs of it $OUT"
  fi
}

# store_copies <run id>: puts the first note under every sector, so recall can be checked for each
# choice of the Classifier. Each copy names its sector: recall returns only three notes, and equal
# copies would hide a filter that does not work. The row of the app becomes the copy for the sector
# of evaluation 1, but only when the app gave it this sector. Fails recall when a copy is not right.
store_copies() {
  local expected="$SECTOR_COUNT right copies in $SECTOR_COUNT rows" copies
  # Postgres can still store the copies when the call was cut off.
  NOTE_OPEN=1
  # One call is one transaction.
  if sql "update ai.feedback_notes n
      set content = replace(n.content, '$NOTE.', '$NOTE-' || replace(e.sector, ' ', '-') || '.')
      from public.evaluations e
      where e.run_id = '$1' and n.content like '%$NOTE.%' and n.meta_data->>'sector' = e.sector;
    insert into ai.feedback_notes
      (id, name, content_hash, meta_data, content, embedding, filters, usage, content_id, user_id)
      select md5(c.note_id), c.note_id, c.note_id,
        n.meta_data || jsonb_build_object('sector', c.sector, 'note_id', c.note_id),
        regexp_replace(n.content, '$NOTE-[a-z-]*', '$NOTE-' || replace(c.sector, ' ', '-')),
        n.embedding, n.filters, n.usage, n.content_id, n.user_id
      from ai.feedback_notes n
      cross join (select sector, md5('$NOTE' || sector) as note_id
        from jsonb_array_elements_text('$SECTORS') sector) c
      where n.content like '%$NOTE-%' and c.sector <> n.meta_data->>'sector';
    select count(*) filter (where copies = 1) || ' right copies in ' ||
      (select count(*) from ai.feedback_notes where content like '%$NOTE%') || ' rows'
      from (select count(n.id) as copies from jsonb_array_elements_text('$SECTORS') sector
        left join ai.feedback_notes n on n.meta_data->>'sector' = sector
          and n.content like '%$NOTE-' || replace(sector, ' ', '-') || '.%'
        group by sector) s"; then
    NOTE_OPEN=""
  fi
  [[ "$OUT" != "$expected" ]] || return 0
  if [[ -n "$OVER" ]]; then
    not_run recall "$STOP"
    return
  fi
  # `fail`, not `failed`: the fault is known, also when the limit cuts off this last question.
  copies="$OUT"
  sql "select sector from public.evaluations where run_id = '$1'"
  fail recall "copies of the first note '$copies' (expected $expected). Evaluation 1 has the sector '$OUT'"
}

# From m5: the note reaches an Analyst for another company, as the copy for the sector of that run.
# The copies for other sectors and the moved note reach nobody. Only the <references> block counts.
check_recall() {
  local run1="$1" run2="$2" sector1 sector2 copy
  local refs="substring(m.attributes->>'input.value' from '<references>.*</references>')"
  if ! sql "select sector from public.evaluations where run_id = '$run1'" || [[ -z "$OUT" ]]; then
    failed recall "no sector for run $run1: '$OUT'"
    return
  fi
  sector1="$OUT"
  if ! sql "select sector from public.evaluations where run_id = '$run2'" || [[ -z "$OUT" ]]; then
    failed recall "no sector for run $run2: '$OUT'"
    return
  fi
  sector2="$OUT"
  if [[ "$SECTORS" != *"\"$sector2\""* ]]; then
    fail recall "run $run2: the Classifier gave $SECOND '$sector2', which is not in SECTORS (src/agno_demo/profile.py)"
    return
  fi
  copy="$NOTE-${sector2// /-}."
  sql "select count(*) from ai.agno_spans m join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run2'
      and (replace($refs, '$copy', '') like '%$NOTE%' or $refs like '%$OTHER%')"
  if [[ "$OUT" != 0 ]]; then
    failed recall "run $run2 ($sector2): spans with a note that is not for this sector: '$OUT'"
    return
  fi
  sql "select count(*) from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run2' and a.name like '%\_Analyst.run' and m.name = 'Ollama.invoke'
      and $refs like '%$copy%'"
  if [[ "$OUT" =~ ^[1-9][0-9]*$ ]]; then
    echo "  sectors: $FIRST '$sector1', $SECOND '$sector2'. The note reached $OUT Analyst model call(s)"
    pass recall
  else
    failed recall "run $run2 ($sector2): Analyst model calls with the copy for this sector: '$OUT'"
  fi
}

# From m8: in the mode learning, a note of evaluation 1 is in the learnings of the Market Analyst, and
# there is no digest. Both notes count: learnings do not use the sector. Only the block of the
# learnings counts, because the same prompt can hold the note in <references> too.
check_learning_in_trace() {
  local run_id="$1" members="$2" asked block calls reason
  block="substring(m.attributes->>'input.value' from '<relevant_learnings>.*</relevant_learnings>')"
  calls="from ai.agno_spans m
    join ai.agno_spans a on m.parent_span_id = a.span_id
    join ai.agno_traces t on m.trace_id = t.trace_id
    where t.run_id = '$run_id' and a.name = 'Market_Analyst.run' and m.name = 'Ollama.invoke'"
  sql "select count(*) $calls"
  asked="$OUT"
  if [[ "$asked" == 0 && "$members" != *'"Market Analyst"'* ]]; then
    model_choice learning_in_trace "the Leader did not ask the Market Analyst (it asked $members)"
    return
  fi
  if [[ ! "$asked" =~ ^[1-9][0-9]*$ ]]; then
    failed learning_in_trace "run $run_id: Market Analyst model calls in the trace '$asked', but the app says it asked $members"
    return
  fi
  sql "select count(*) $calls and m.attributes->>'input.value' like '%Feedback Digest (market)%'"
  if [[ "$OUT" != 0 ]]; then
    failed learning_in_trace "run $run_id: Market Analyst model calls with a digest '$OUT' (expected 0)"
    return
  fi
  sql "select 'found: ' || substring($block from '.{0,60}$WORD-[a-z]*') $calls and $block like '%$WORD%' limit 1"
  if [[ "$OUT" == "found: "* ]]; then
    echo "  learning: ${OUT#found: }"
    pass learning_in_trace
    return
  fi
  reason="run $run_id: no learning with $WORD in $asked Market Analyst model calls $OUT"
  if [[ -n "$OVER" ]]; then
    not_run learning_in_trace "$STOP"
    return
  fi
  # agno gives the 5 nearest learnings, so many other notes can push ours out.
  sql "select count(*) from ai.feedback_learnings where meta_data->>'namespace' = 'market'"
  fail learning_in_trace "$reason (market learnings in the database: $OUT)"
}

# The first Classifier call after a start often times out.
warm_up() {
  http "$WARM_UP_S" "$TMP/profile" "$APP/profile/$FIRST"
  echo "  profile $FIRST (warm-up, not a check): HTTP $CODE"
}

run_chain() {
  first_evaluation || return
  second_evaluation || return
  [[ "$MODE" == local ]] || third_evaluation
}

# The run id of evaluation 1.
RUN1=""
# Returns 1 when the other evaluations have nothing to check.
first_evaluation() {
  local eval1="$TMP/eval1" run1 name
  right_settings digest || return 1
  warm_up

  if ! evaluate "$FIRST" "$eval1"; then
    [[ -z "$OVER" ]] || return 1
    fail evaluate "$(answer "$eval1")"
    STOP="evaluation 1 failed"
    return 1
  fi
  check_evaluate "$eval1"
  run1="$(json "$eval1" run_id)"
  RUN1="$run1"
  check_review "$run1" "$(json "$eval1" status)"
  sleep 1 # give the last span write a moment
  check_delegation "$run1" "$(json "$eval1" members_called)"
  check_team_session "$(json "$eval1" team_session_id)"
  check_workflow "$run1"
  [[ -z "$OVER" ]] || return 1
  if [[ -z "$SAVED" ]]; then
    STOP="evaluation 1 is not saved, so it takes no feedback"
    return 1
  fi

  # The app takes a rating only for a dimension of the Scorecard.
  if ! python3 -c '
import json, sys
dimensions = json.load(open(sys.argv[1]))["scorecard"]["dimensions"]
sys.exit(0 if any(d["dimension"] == "market" for d in dimensions) else 1)' "$eval1"; then
    for name in "${CHECKS[@]}"; do
      reported "$name" || model_choice "$name" "evaluation 1 has no market score, so there is no market note"
    done
    return 1
  fi
  if ! check_feedback "$run1"; then
    [[ -n "$OVER" ]] || STOP="the notes are not saved"
    return 1
  fi
  check_learning
  # The second note becomes a note of another sector: only its vector row changes.
  sql "with moved as (update ai.feedback_notes
    set meta_data = jsonb_set(meta_data, '{sector}', '\"verify-other\"')
    where content like '%$OTHER%' returning id) select count(*) from moved"
  # Judged now: a note that recall did not index is a fault, whatever evaluation 2 does.
  if [[ "$OUT" != 1 ]]; then
    failed recall "vector rows of the second note '$OUT' (expected 1) $(grep -o 'Saved, but[^<]*' "$TMP/feedback")"
  fi
  reported recall || store_copies "$run1"
  [[ -z "$OVER" ]]
}

# Returns 1 when evaluation 3 cannot run.
second_evaluation() {
  local eval2="$TMP/eval2" run2 members reason=""
  right_settings digest || return 1
  if ! evaluate "$SECOND" "$eval2"; then
    reason="evaluation 2: $(answer "$eval2")"
  else
    run2="$(json "$eval2" run_id)"
    approve "$run2"
    [[ "$CODE" == 200 ]] || reason="approval of evaluation 2: $(answer "$TMP/approve")"
  fi
  if [[ -n "$reason" ]]; then
    failed digest_in_trace "$reason"
    reported recall || failed recall "$reason"
    # Evaluation 3 needs only the notes of evaluation 1.
    [[ -z "$OVER" ]]
    return
  fi
  sleep 1
  members="$(json "$eval2" members_called)"
  echo "  members: $members"
  check_digest_in_trace "$run2" "$members"
  reported recall || check_recall "$RUN1" "$run2"
  [[ -z "$OVER" ]]
}

# Restarts the app in the mode learning and opens it again. Returns 1 when that did not work.
switch_to_learning() {
  local mode limit="$SWITCH_S" left cut="" rc
  if ! mode="$(limited "$SQL_LIMIT_S" "${KUBECTL[@]}" get configmap app-config -o jsonpath='{.data.FEEDBACK_MODE}' 2>&1)" ||
    [[ ! "$mode" =~ ^(digest|learning)$ ]]; then
    fail learning_in_trace "cannot read the feedback mode, so nothing was changed: $mode"
    return 1
  fi
  left="$(time_left)"
  if ((left <= 0)); then
    time_is_over
    return 1
  fi
  if ((limit >= left)); then limit="$left" cut=1; fi
  echo "  switching to FEEDBACK_MODE=learning (restarts the app)"
  MODE_BEFORE="$mode"
  set_app_config "$limit" FEEDBACK_MODE=learning 2>"$TMP/switch.err"
  rc=$?
  if [[ "$rc" -ne 0 ]]; then
    if [[ "$rc" -eq 124 && -n "$cut" ]]; then time_is_over; fi
    failed learning_in_trace "cannot switch the app to the mode learning: $(tail -1 "$TMP/switch.err")"
    return 1
  fi
  # The old port-forward ended with the old pod.
  stop_forwards
  open_app
}

third_evaluation() {
  local eval3="$TMP/eval3" run3 reason=""
  switch_to_learning || return
  right_settings learning || return
  warm_up
  if ! evaluate "$FIRST" "$eval3"; then
    reason="evaluation 3: $(answer "$eval3")"
  else
    run3="$(json "$eval3" run_id)"
    approve "$run3"
    [[ "$CODE" == 200 ]] || reason="approval of evaluation 3: $(answer "$TMP/approve")"
  fi
  if [[ -n "$reason" ]]; then
    failed learning_in_trace "$reason"
    return
  fi
  sleep 1
  check_learning_in_trace "$run3" "$(json "$eval3" members_called)"
}

echo "Live run ($MODE), pid $$"
RESTARTS="" LOAD_START="$(load)"
if ! take_live_lock; then
  setup_failed "no lock"
  finish
fi
SECONDS=0
LOAD_START="$(load)"
[[ "$SERVER" != cluster ]] || RESTARTS="$(ollama_restarts)"
echo "Start. Limit: $LIMIT s. Load average: $LOAD_START"
case "$MODE" in
  local) setup_local && run_chain ;;
  cluster) setup_cluster && run_chain ;;
esac
finish
