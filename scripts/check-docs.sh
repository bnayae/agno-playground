#!/usr/bin/env bash
# Learning site checks. Usage: check-docs.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>". After FAIL comes the whole output of
# its npm script, because the cause can be in any line.
# Exit code is 0 only when every requested check passed.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SITE="$ROOT/site"

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

# run_npm <check> <script> [<args>...]: run one npm script in site/ and report the check.
# Script flags go after "--": without it npm takes them and the script never sees them.
run_npm() {
  local name=$1 out rc
  shift
  out="$(cd "$SITE" && npm run "$@" 2>&1)"
  rc=$?
  if [[ $rc -eq 0 ]]; then
    pass "$name"
    return
  fi
  fail "$name" "npm run $* exited $rc"
  printf '%s\n' "$out"
}

check_types() { run_npm types typecheck; }
check_tests() { run_npm tests test; }
check_samples() { run_npm samples check:samples; }
check_map() { run_npm map check:map; }
check_pages() { run_npm pages check:pages; }
check_videos() { run_npm videos check:videos; }
check_build() { run_npm build build; }
# By name only: these fail until every page is written.
check_map_complete() { run_npm map_complete check:map -- --complete; }
check_pages_strict() { run_npm pages_strict check:pages -- --strict; }

ALL=(types tests samples map pages videos build)

[[ $# -eq 0 ]] && set -- all
requested=()
for arg in "$@"; do
  if [[ "$arg" == "all" ]]; then requested+=("${ALL[@]}"); else requested+=("$arg"); fi
done

if [[ ! -d "$SITE/node_modules" ]]; then
  (cd "$SITE" && npm ci) || { echo "FAIL install: npm ci failed in site/"; exit 1; }
fi

seen=$'\n'
for t in "${requested[@]}"; do
  [[ "$seen" == *$'\n'"$t"$'\n'* ]] && continue
  seen+="$t"$'\n'
  if declare -F "check_$t" >/dev/null; then
    "check_$t"
  else
    fail "$t" "unknown check"
  fi
done

[[ $failures -eq 0 ]]
