#!/usr/bin/env bash
# M1 acceptance checks. Usage: verify-m1.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# M6: app_curl sends the OS_SECURITY_KEY bearer when `make auth-on` turned it on.
source "$ROOT/scripts/auth.sh"
# Local ports 2xxxx avoid clashing with a running `make ports`.
APP=http://localhost:27777
SMOKE_PROMPT='What is the NVDA price trend over the last 5 days?'

failures=0
# Set by check_smoke; check_traces looks for exactly this run, not older data on the PVC.
SMOKE_RUN_ID=""
SMOKE_START_NS=""
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

PF_PIDS=()
cleanup() { for p in "${PF_PIDS[@]}"; do kill "$p" 2>/dev/null; done; }
trap cleanup EXIT

# forward <svc> <local:remote>...: start one port-forward for the whole script run.
forward() {
  local svc=$1
  shift
  "${KUBECTL[@]}" port-forward "svc/$svc" "$@" >/dev/null 2>&1 &
  PF_PIDS+=($!)
  local first="${1%%:*}"
  for _ in $(seq 1 30); do
    curl -s -o /dev/null "http://localhost:$first/" && return 0
    sleep 0.5
  done
}

app_forwarded=""
app_up() {
  if [[ -z "$app_forwarded" ]]; then
    forward app 27777:7777
    app_forwarded=1
  fi
}

check_registry() {
  if curl -fsS -o /dev/null http://localhost:5001/v2/; then
    pass registry
  else
    fail registry "agno-registry not answering on localhost:5001 (run make app)"
  fi
}

check_app_health() {
  app_up
  local code
  code="$(app_curl -s -o /dev/null -w '%{http_code}' "$APP/health")"
  if [[ "$code" == "200" ]]; then pass app_health; else fail app_health "GET /health -> $code"; fi
}

check_app_agents() {
  app_up
  local body
  body="$(app_curl -fsS "$APP/agents" 2>&1)" || { fail app_agents "$body"; return; }
  if python3 -c 'import json,sys; sys.exit(0 if any(a.get("id")=="market-analyst" for a in json.load(sys.stdin)) else 1)' <<<"$body"; then
    pass app_agents
  else
    fail app_agents "market-analyst not in /agents"
  fi
}

# Agno telemetry goes to os-api.agno.com (outside the network); it must be off.
check_telemetry_off() {
  app_up
  local env_val enabled
  env_val="$("${KUBECTL[@]}" exec deploy/app -- printenv AGNO_TELEMETRY 2>/dev/null)"
  enabled="$(app_curl -fsS "$APP/config" | python3 -c 'import json,sys; print(json.load(sys.stdin)["telemetry"]["enabled"])')"
  if [[ "$env_val" == "false" && "$enabled" == "False" ]]; then
    pass telemetry_off
  else
    fail telemetry_off "AGNO_TELEMETRY='$env_val', /config telemetry.enabled=$enabled"
  fi
}

# The browser at os.agno.com calls the app directly; CORS must allow it.
check_app_cors() {
  app_up
  local hdr
  hdr="$(app_curl -s -o /dev/null -D - -X OPTIONS "$APP/agents" \
    -H 'Origin: https://os.agno.com' -H 'Access-Control-Request-Method: POST' |
    tr -d '\r' | grep -i '^access-control-allow-origin:')"
  if [[ "$hdr" == *"https://os.agno.com"* ]]; then
    pass app_cors
  else
    fail app_cors "no allow-origin for https://os.agno.com (got '$hdr')"
  fi
}

# The pod must run the current code. Compares file contents, not image digests: a cached
# rebuild gets a new index digest (provenance), while the node keeps reporting the old one.
SRC_HASH='import hashlib, pathlib, sys
h = hashlib.sha256()
for f in sorted(pathlib.Path(sys.argv[1]).rglob("*.py")):
    h.update(f.relative_to(sys.argv[1]).as_posix().encode() + b"\0" + f.read_bytes())
print(h.hexdigest())'
check_app_code() {
  local local_hash pod_hash
  local_hash="$(python3 -c "$SRC_HASH" "$ROOT/src/agno_demo")"
  pod_hash="$("${KUBECTL[@]}" exec deploy/app -- python -c "$SRC_HASH" /app/src/agno_demo 2>&1)"
  if [[ "$local_hash" == "$pod_hash" ]]; then
    pass app_code
  else
    fail app_code "pod code differs from src/ (run make app): pod=${pod_hash:0:12} local=${local_hash:0:12}"
  fi
}

# A real run: the model must call a tool and return text (agno #12421 gives empty text).
check_smoke() {
  app_up
  local out
  echo "smoke: one CPU run takes 20 s to 3 min..." >&2
  SMOKE_START_NS="$(python3 -c 'import time; print(time.time_ns())')"
  out="$(app_curl -sS -m 600 -F "message=$SMOKE_PROMPT" -F stream=false \
    "$APP/agents/market-analyst/runs" 2>&1)"
  if python3 -c '
import json, sys
d = json.load(sys.stdin)
ok = d.get("status") != "ERROR" and bool((d.get("content") or "").strip()) and bool(d.get("tools"))
sys.exit(0 if ok else 1)' <<<"$out" 2>/dev/null; then
    SMOKE_RUN_ID="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["run_id"])' <<<"$out")"
    pass smoke
  else
    local hint="" error
    # A run that failed is not an empty answer. Ollama may have been stopped, and another model
    # does not help then.
    if error="$(python3 -c '
import json, sys
d = json.load(sys.stdin)
if d["status"] != "ERROR":
    sys.exit(1)
print(d.get("content") or "no text")' <<<"$out" 2>/dev/null)"; then
      fail smoke "the run failed: $(head -c 200 <<<"$error"). First look at the memory: did the Ollama pod restart (make status)? See OOMKilled on the page Troubleshooting."
      return
    fi
    # Model hint only when a run came back empty; an HTTP error is a different problem.
    [[ "$out" == *'"run_id"'* ]] && hint=" Possible agno #12421: see README 'Empty answers' to switch to qwen2.5:1.5b."
    fail smoke "empty answer or no tool call: $(head -c 200 <<<"$out").$hint"
  fi
}

# Both trace sinks hold the smoke run: Postgres (AgentOS Traces view) and Aspire.
# Old rows and old in-memory Aspire traces must not count, so this needs check_smoke first.
check_traces() {
  if [[ -z "$SMOKE_RUN_ID" ]]; then
    fail traces "no smoke run in this invocation (run: verify-m1.sh smoke traces)"
    return
  fi
  local n
  sleep 6 # BatchSpanProcessor (Aspire) exports every 5 s
  n="$("${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc \
    "select count(*) from ai.agno_traces where run_id = '$SMOKE_RUN_ID'" 2>&1)"
  if ! [[ "$n" =~ ^[0-9]+$ && "$n" -gt 0 ]]; then
    fail traces "run $SMOKE_RUN_ID not in ai.agno_traces ($n)"
    return
  fi
  forward aspire-dashboard 28888:18888
  if curl -fsS http://localhost:28888/api/telemetry/traces | python3 -c '
import json, sys
since = int(sys.argv[1])
d = json.load(sys.stdin)
for rs in d["data"]["resourceSpans"]:
    attrs = {a["key"]: a["value"].get("stringValue") for a in rs["resource"]["attributes"]}
    if attrs.get("service.name") != "agno-demo-app":
        continue
    for ss in rs.get("scopeSpans", []):
        if any(int(sp["startTimeUnixNano"]) >= since for sp in ss.get("spans", [])):
            sys.exit(0)
sys.exit(1)' "$SMOKE_START_NS"; then
    pass traces
  else
    fail traces "Aspire has no agno-demo-app span since the smoke run started"
  fi
}

# Slow; run by name. The app must keep working after Postgres restarts.
check_app_survives_pg_restart() {
  local old
  old="$("${KUBECTL[@]}" get pods -l app=postgres -o jsonpath='{.items[*].metadata.name}')"
  "${KUBECTL[@]}" rollout restart deploy/postgres >/dev/null
  # Recreate strategy: rollout status returns while the old pod still shuts down, and
  # `exec deploy/postgres` may land on it. Wait for the old pod to go, then the new one.
  # shellcheck disable=SC2046,SC2086 # $old is a list of pod names, split on purpose
  if ! "${KUBECTL[@]}" wait --for=delete $(printf 'pod/%s ' $old) --timeout=2m >/dev/null ||
    ! "${KUBECTL[@]}" wait --for=condition=ready pod -l app=postgres --timeout=2m >/dev/null; then
    fail app_survives_pg_restart "postgres did not come back"
    return
  fi
  local before=$failures
  check_smoke
  if [[ $failures -eq $before ]]; then
    pass app_survives_pg_restart
  else
    fail app_survives_pg_restart "smoke failed after postgres restart"
  fi
}

ALL=(registry app_health app_agents app_cors telemetry_off app_code smoke traces)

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
