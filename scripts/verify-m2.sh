#!/usr/bin/env bash
# M2 acceptance checks. Usage: verify-m2.sh [all|<check>...]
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
# Local port 2xxxx avoids clashing with a running `make ports`.
APP=http://localhost:27777
TICKERS=(NVDA JPM SOUN)

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }

"${KUBECTL[@]}" port-forward svc/app 27777:7777 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null' EXIT
for _ in $(seq 1 30); do
  app_curl -s -o /dev/null "$APP/health" && break
  sleep 0.5
done

classifier_traces() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -U agno -d agno -tAc \
    "select count(*) from ai.agno_traces where name like 'Classifier%'" 2>/dev/null
}

# Valid profiles for three tickers, and 4 Classifier traces each (one per question).
check_profile() {
  local before after t out
  before="$(classifier_traces)"
  for t in "${TICKERS[@]}"; do
    out="$(app_curl -sS -m 180 -w '\n%{http_code}' "$APP/profile/$t" 2>&1)"
    if [[ "$(tail -1 <<<"$out")" != "200" ]]; then
      fail profile "$t: HTTP $(tail -1 <<<"$out"): $(head -c 200 <<<"$out")"
      return
    fi
    if ! sed '$d' <<<"$out" | python3 -c '
import json, sys
p = json.load(sys.stdin)
ok = (p["stage"] in {"early", "growth", "mature"} and p["trend_window"] in {"week", "quarter", "year"}
      and 1 <= p["risk_tier"] <= 5 and p["sector"] and len(p["decisions"]) == 4)
sys.exit(0 if ok else 1)'; then
      fail profile "$t: invalid profile: $(head -c 200 <<<"$out")"
      return
    fi
  done
  sleep 1 # the DB span exporter is synchronous, but give the last write a moment
  after="$(classifier_traces)"
  if [[ "$before" =~ ^[0-9]+$ && "$after" =~ ^[0-9]+$ ]] && ((after - before >= 4 * ${#TICKERS[@]})); then
    pass profile
  else
    fail profile "Classifier traces went from '$before' to '$after' (expected +$((4 * ${#TICKERS[@]})))"
  fi
}

check_profile_unknown() {
  local out
  # A missing route is also 404; require our own message.
  out="$(app_curl -s -m 60 -w ' %{http_code}' "$APP/profile/ZZZZQX")"
  if [[ "$out" == *"unknown ticker"*" 404" ]]; then
    pass profile_unknown
  else
    fail profile_unknown "ZZZZQX -> $out"
  fi
}

ALL=(profile profile_unknown)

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
