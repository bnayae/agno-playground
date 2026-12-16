#!/usr/bin/env bash
# M0 acceptance checks. Usage: verify-m0.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# Exit code is 0 only when every requested check passed.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

check_preflight() {
  if ! out="$("$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" 2>&1)"; then
    fail preflight "preflight rejected '$KUBE_CONTEXT': $out"
    return
  fi
  # The guard must refuse any other context, even one that exists.
  if "$ROOT/scripts/preflight.sh" some-eks-context >/dev/null 2>&1; then
    fail preflight "preflight accepted a non docker-desktop context"
    return
  fi
  [[ -n "$out" ]] && echo "$out"
  pass preflight
}

check_postgres() {
  local out
  if ! out="$("${KUBECTL[@]}" exec deploy/postgres -- \
    psql -U agno -d agno -tAc "select extname from pg_extension where extname='vector'" 2>&1)"; then
    fail postgres "$out"
    return
  fi
  if [[ "$out" == "vector" ]]; then
    pass postgres
  else
    fail postgres "vector extension missing (got '$out')"
  fi
}
check_ollama() { fail ollama "not implemented"; }
check_aspire() { fail aspire "not implemented"; }

ALL=(preflight postgres ollama aspire)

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
