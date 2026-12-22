#!/usr/bin/env bash
# M7 acceptance check. Usage: verify-m7.sh [all|evals]
# Prints "PASS evals" or "FAIL evals: <reason>". Exit code 0 only on PASS.
# evals: `python -m agno_demo.evals` in the app pod prints a report with all four sections
# (Done when: `make evals` prints a report). Scores do not decide PASS: the evals measure.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")

HEADINGS=(
  "== Classifier accuracy (sector, exact match) =="
  "== Confidence vs correctness =="
  "== Team reliability (coordinate) =="
  "== Performance =="
)

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

OUT="$(mktemp)"
cleanup() {
  rm -f "$OUT"
}
trap cleanup EXIT

# The whole run takes ~10-15 min on CPU (one team run is 2-8 min of it).
check_evals() {
  local rc heading missing=""
  "${KUBECTL[@]}" exec deploy/app -- python -m agno_demo.evals >"$OUT" 2>&1
  rc=$?
  for heading in "${HEADINGS[@]}"; do
    grep -qF -- "$heading" "$OUT" || missing="$missing [$heading]"
  done
  if [ "$rc" -eq 0 ] && [ -z "$missing" ]; then
    pass evals
  else
    fail evals "exit $rc; missing:${missing:- none}"
    tail -20 "$OUT"
  fi
}

checks=("$@")
if [ "${#checks[@]}" -eq 0 ] || [ "${checks[0]}" = all ]; then
  checks=(evals)
fi
for c in "${checks[@]}"; do
  case "$c" in
    evals) check_evals ;;
    *) fail "$c" "unknown check" ;;
  esac
done
exit $((failures > 0))
