#!/usr/bin/env bash
# Checks of the option `host` (docs/adr/0008). Usage: verify-model-server.sh [all|<check>...]
# Run `make model-server M=host` first. The app's pod must use Ollama on this machine.
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed. The limit is 15 minutes.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# shellcheck source=scripts/auth.sh
source "$ROOT/scripts/auth.sh"
# Local ports 2xxxx avoid clashing with a running `make ports` and the other verify scripts.
APP=http://localhost:27786
TICKER="${TICKER:-NVDA}"
DEADLINE=$(($(date +%s) + 15 * 60))

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }
# Seconds until the limit, at least 1: curl reads 0 as "no limit".
remaining() {
  local left=$((DEADLINE - $(date +%s)))
  echo $((left > 0 ? left : 1))
}

REPLY_FILE="$(mktemp)"
PF_APP=""
cleanup() {
  [[ -n "$PF_APP" ]] && kill "$PF_APP" 2>/dev/null
  rm -f "$REPLY_FILE"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# from_pod <path>: GET a path of the app's OLLAMA_HOST from inside the pod.
# Prints the status and the body. Fails when the app does not use this machine.
from_pod() {
  "${KUBECTL[@]}" exec deploy/app -- python -c '
import os, sys, urllib.request
host = os.environ["OLLAMA_HOST"]
if host != "http://host.docker.internal:11434":
    sys.exit(f"the app uses {host}. Run make model-server M=host first")
with urllib.request.urlopen(host + sys.argv[1], timeout=20) as reply:
    print(reply.status, reply.read().decode())' "$1" 2>&1
}

# reason <output>: its last line, without the line that kubectl exec adds.
reason() { grep -v '^command terminated' <<<"$1" | tail -1; }

check_reach() {
  local out
  if out="$(from_pod /api/version)" && [[ "$out" == 200\ * ]]; then
    echo "  the pod got HTTP $out"
    pass reach
  else
    fail reach "$(reason "$out")"
  fi
}

check_models() {
  local out models entry name missing=()
  if ! out="$(from_pod /api/tags)"; then
    fail models "$(reason "$out")"
    return
  fi
  models="$(sed -n 's/^MODELS=//p' "$ROOT/deploy/base/models.env")"
  if [[ -z "$models" ]]; then
    fail models "no models in deploy/base/models.env"
    return
  fi
  for entry in $models; do
    name="${entry%%=*}"
    # A name without a tag (nomic-embed-text) is listed as "<name>:latest".
    [[ "$out" == *"\"name\":\"$name\""* || "$out" == *"\"name\":\"$name:latest\""* ]] || missing+=("$name")
  done
  if [[ ${#missing[@]} -eq 0 ]]; then
    pass models
  else
    fail models "missing models: ${missing[*]}. Run make pull-models"
  fi
}

check_evaluate() {
  local out start code summary run_id
  # An evaluation on the Ollama of the cluster would prove nothing here.
  if ! out="$(from_pod /api/version)"; then
    fail evaluate "$(reason "$out")"
    return
  fi
  "${KUBECTL[@]}" port-forward svc/app 27786:7777 >/dev/null 2>&1 &
  PF_APP=$!
  for _ in $(seq 1 30); do
    curl -s -m 5 -o /dev/null "$APP/health" && break
    sleep 0.5
  done
  # The first Classifier call after a start often times out, so its result does not count.
  code="$(app_curl -s -m 180 -o /dev/null -w '%{http_code}' "$APP/profile/$TICKER")"
  echo "  profile $TICKER (warm-up): HTTP $code"
  start=$(date +%s)
  code="$(app_curl -sS -m "$(remaining)" -X POST -o "$REPLY_FILE" -w '%{http_code}' "$APP/evaluate/$TICKER" 2>&1)"
  echo "  evaluate $TICKER: HTTP $code in $(($(date +%s) - start)) s"
  if [[ "$code" != "200" ]]; then
    fail evaluate "$(head -c 200 "$REPLY_FILE")"
    return
  fi
  if ! summary="$(python3 -c '
import json, sys
reply = json.load(open(sys.argv[1]))
card = reply["scorecard"]
if not card["dimensions"] or not card["verdict"]:
    sys.exit("empty Scorecard")
print("verdict", card["verdict"] + ", Analysts called:", ", ".join(reply["members_called"]) or "none")' "$REPLY_FILE" 2>&1)"; then
    fail evaluate "no Scorecard: $(tail -1 <<<"$summary")"
    return
  fi
  echo "  $summary"
  # The run waits for a review. Reject it, so this check leaves no saved evaluation.
  run_id="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["run_id"])' "$REPLY_FILE")"
  code="$(app_curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST "$APP/review/$run_id" \
    --data-urlencode "decision=reject" 2>&1)"
  if [[ "$code" == "200" ]]; then
    pass evaluate
  else
    fail evaluate "the Scorecard is there, but reject of run $run_id gave HTTP $code"
  fi
}

ALL=(reach models evaluate)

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
