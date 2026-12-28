#!/usr/bin/env bash
# Wait for a Job to complete. Fails fast when the Job fails, and prints progress.
# Usage: wait-job.sh <job> <timeout, e.g. 15m>
set -uo pipefail

job="${1:?usage: wait-job.sh <job> <timeout>}"
timeout="${2:-15m}"
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
"$(dirname "$0")/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")

# newest_pod: each retry of a Job can be a new pod, and `kubectl logs job/<job>` can pick an old one.
newest_pod() {
  local pod
  pod="$("${KUBECTL[@]}" get pods -l "job-name=$job" --sort-by=.metadata.creationTimestamp -o name 2>/dev/null | tail -1)"
  echo "${pod:-job/$job}"
}

deadline=$(($(date +%s) + ${timeout%m} * 60))
while (($(date +%s) < deadline)); do
  conds="$("${KUBECTL[@]}" get job "$job" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type} {end}' 2>&1)"
  case "$conds" in
    *Complete*) echo "job/$job complete"; exit 0 ;;
    *Failed*)
      echo "job/$job FAILED. Last log lines:"
      pod="$(newest_pod)"
      small="$("${KUBECTL[@]}" logs "$pod" -c small-files --tail=20 2>/dev/null)"
      [[ -n "$small" ]] && printf 'first step, small-files:\n%s\nmain step:\n' "$small"
      "${KUBECTL[@]}" logs "$pod" --tail=5 2>/dev/null | tr '\r' '\n' | grep -v '^[[:space:]]*$' | tail -5
      echo "Fix the cause (network? models.env source?), then run: make pull-models"
      exit 1 ;;
  esac
  last="$("${KUBECTL[@]}" logs "$(newest_pod)" --tail=1 2>/dev/null | tr '\r' '\n' | grep -v '^[[:space:]]*$' | tail -1)"
  echo "waiting for job/$job... ${last:0:100}"
  sleep 10
done
echo "job/$job did not finish within $timeout. Check: make logs C=$job. Retry with: make pull-models"
exit 1
