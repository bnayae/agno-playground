#!/usr/bin/env bash
# One evaluation through the app in the cluster. Usage: evaluate.sh <ticker>  (or make evaluate T=NVDA)
# Prints the reply and the command for the review. Exit code is 0 only when a run waits for review.
set -uo pipefail

TICKER="${1:?usage: evaluate.sh <ticker>}"
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
LIMIT_S=600

kubectl --context "$KUBE_CONTEXT" -n "$NS" port-forward svc/app 27777:7777 >/dev/null 2>&1 &
forward=$!
trap 'kill "$forward" 2>/dev/null' EXIT
for _ in $(seq 1 30); do
  curl -s -o /dev/null localhost:27777/health && break
  sleep 0.5
done

SECONDS=0
# The last line is the HTTP status.
answer="$("$ROOT/scripts/app-curl.sh" -sS -m "$LIMIT_S" -w '\n%{http_code}' -X POST "localhost:27777/evaluate/$TICKER")"
code=$?
status="${answer##*$'\n'}"
reply="${answer%$'\n'*}"
if [[ -n "$reply" ]]; then
  # A reply that is not JSON is the text of an error: shown as it is.
  python3 -m json.tool <<<"$reply" 2>/dev/null || printf '%s\n' "$reply"
fi
echo "took $SECONDS s"

if [[ "$code" -eq 0 ]] && python3 -c '
import json, sys
try:
    reply = json.load(sys.stdin)
except ValueError:
    sys.exit(1)
waits = isinstance(reply, dict) and reply.get("run_id") and reply.get("status") == "paused"
sys.exit(0 if waits else 1)' <<<"$reply"; then
  echo "Not saved yet: make review R=<run_id> D=approve (or D=reject)"
  exit 0
fi
if [[ "$code" -eq 28 ]]; then
  echo "No result to review: no answer in $LIMIT_S s. The evaluation can still be running in the pod."
elif [[ "$code" -ne 0 ]]; then
  echo "No result to review: no answer from the app, see the error above."
elif [[ -z "$reply" ]]; then
  echo "No result to review: the app sent an empty reply with HTTP status $status."
else
  echo "No result to review: HTTP status $status, see the reply above."
fi
exit 1
