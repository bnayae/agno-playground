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
check_ollama() {
  local env_file="$ROOT/deploy/base/models.env" listed missing=() model entry
  if [[ ! -f "$env_file" ]]; then
    fail ollama "$env_file not found"
    return
  fi
  # models.env is the single source of the model list.
  local MODELS
  MODELS="$(sed -n 's/^MODELS=//p' "$env_file")"
  if ! listed="$("${KUBECTL[@]}" exec deploy/ollama -- ollama list 2>&1)"; then
    fail ollama "$listed"
    return
  fi
  # Entries are "<alias>=<source>"; the alias is the name agents use.
  for entry in $MODELS; do
    model="${entry%%=*}"
    grep -q "^${model}[[:space:]]" <<<"$listed" || missing+=("$model")
  done
  if [[ ${#missing[@]} -eq 0 ]]; then
    pass ollama
  else
    fail ollama "missing models: ${missing[*]}"
  fi
}

# A second `make up` must be a clean no-op (the pull Job is immutable).
check_rerun() {
  local out
  if out="$(make -C "$ROOT" up 2>&1)"; then
    pass rerun
  else
    fail rerun "$(tail -3 <<<"$out")"
  fi
}
check_aspire() {
  local pf_pid ui otlp
  "${KUBECTL[@]}" port-forward svc/aspire-dashboard 28888:18888 28890:18890 >/dev/null 2>&1 &
  pf_pid=$!
  # Local ports 2888x avoid clashing with a running `make ports`.
  trap 'kill $pf_pid 2>/dev/null' RETURN
  for _ in $(seq 1 20); do
    curl -s -o /dev/null http://localhost:28888/ && break
    sleep 0.5
  done
  # "/" redirects to a UI page; landing on /login would mean auth is still on.
  ui="$(curl -sL -o /dev/null -w '%{http_code} %{url_effective}' http://localhost:28888/)"
  [[ "$ui" == *login* ]] && ui="auth-on:$ui"
  ui="${ui%% *}"
  otlp="$(curl -s -o /dev/null -w '%{http_code}' -X POST http://localhost:28890/v1/traces \
    -H 'Content-Type: application/json' -d '{"resourceSpans":[]}')"
  if [[ "$ui" == "200" && "$otlp" == 2* ]]; then
    pass aspire
  else
    fail aspire "ui=$ui otlp_http=$otlp"
  fi
}

# Slow (full down + up); run by name, not part of `all`.
check_down_keeps_models() {
  local out start secs
  if ! out="$(make -C "$ROOT" down 2>&1)"; then
    fail down_keeps_models "make down failed: $(tail -2 <<<"$out")"
    return
  fi
  if ! "${KUBECTL[@]}" get pvc ollama-data >/dev/null 2>&1; then
    fail down_keeps_models "pvc/ollama-data deleted by make down"
    return
  fi
  start=$(date +%s)
  if ! out="$(make -C "$ROOT" up 2>&1)"; then
    fail down_keeps_models "make up failed: $(tail -2 <<<"$out")"
    return
  fi
  secs=$(($(date +%s) - start))
  # Models already on disk: re-pull is only a manifest check.
  if ((secs < 120)); then
    pass down_keeps_models
  else
    fail down_keeps_models "up after down took ${secs}s (models re-downloaded?)"
  fi
}

ALL=(preflight postgres ollama aspire rerun)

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
