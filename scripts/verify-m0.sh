#!/usr/bin/env bash
# M0 acceptance checks. Usage: verify-m0.sh [all|<check>...]
# Each check prints "PASS <name>" or "FAIL <name>: <reason>".
# With models on this machine (make model-server M=host), the checks about the pull job
# print "NOT RUN <name>: <reason>". That is not a pass, and not a failure.
# Exit code is 0 only when no requested check failed.
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# cluster or host: with host, the models run in Ollama on this machine (docs/adr/0008).
MODEL_SERVER="$("$ROOT/scripts/model-server.sh" show)" || exit 1
OLLAMA_LIST=("${KUBECTL[@]}" exec deploy/ollama -- ollama list)
[[ "$MODEL_SERVER" == host ]] && OLLAMA_LIST=("$ROOT/scripts/model-server.sh" list)

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }
# no_pull_job <check>: with host there is no pull job, so say that the check did not run.
no_pull_job() {
  [[ "$MODEL_SERVER" == host ]] && echo "NOT RUN $1: models run on this machine"
}

check_preflight() {
  if ! out="$("$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" 2>&1)"; then
    fail preflight "preflight rejected '$KUBE_CONTEXT': $out"
    return
  fi
  # The guard must refuse any other context, even one that exists in kubeconfig.
  local other
  other="$(kubectl config get-contexts -o name | grep -vx docker-desktop | head -1)"
  other="${other:-some-eks-context}"
  if "$ROOT/scripts/preflight.sh" "$other" >/dev/null 2>&1; then
    fail preflight "preflight accepted context '$other'"
    return
  fi
  if "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" kube-system >/dev/null 2>&1; then
    fail preflight "preflight accepted namespace kube-system"
    return
  fi
  # Scripts run directly must refuse a wrong context before any kubectl call.
  local s
  for s in verify-m0.sh image-check.sh; do
    if ! grep -q "ERROR: context" <<<"$(KUBE_CONTEXT="$other" "$ROOT/scripts/$s" postgres 2>&1)"; then
      fail preflight "$s ran with context '$other'"
      return
    fi
  done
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
  if ! listed="$("${OLLAMA_LIST[@]}" 2>&1)"; then
    fail ollama "$listed"
    return
  fi
  # The right models on a server that the app does not use prove nothing.
  local mismatch
  if ! mismatch="$("$ROOT/scripts/model-server.sh" matches-app 2>&1)"; then
    fail ollama "$mismatch"
    return
  fi
  # Entries are "<alias>=<source>"; the alias is the name agents use.
  for entry in $MODELS; do
    model="${entry%%=*}"
    # An alias without a tag (nomic-embed-text) is listed as "<alias>:latest".
    grep -qE "^${model}(:latest)?[[:space:]]" <<<"$listed" || missing+=("$model")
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
  no_pull_job down_keeps_models && return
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

# Editing models.env must change the Job spec, or `make up` would skip the new models.
check_job_tracks_models() {
  no_pull_job job_tracks_models && return
  local tmp before after
  tmp="$(mktemp -d)"
  cp -R "$ROOT/deploy/base/." "$tmp/"
  before="$(kubectl kustomize "$tmp" | grep -A3 'configMapRef' | grep name)"
  echo "MODELS=extra:1b=hf.co/x/y:Q4" >"$tmp/models.env"
  after="$(kubectl kustomize "$tmp" | grep -A3 'configMapRef' | grep name)"
  rm -r "$tmp"
  if [[ -n "$before" && "$before" != "$after" ]]; then
    pass job_tracks_models
  else
    fail job_tracks_models "Job configMapRef unchanged after models.env edit ($before)"
  fi
}

# A failed Job must end the wait quickly with a hint, not hang until timeout.
check_wait_fails_fast() {
  no_pull_job wait_fails_fast && return
  local out start secs
  "${KUBECTL[@]}" delete job waitjob-test --ignore-not-found >/dev/null
  "${KUBECTL[@]}" create job waitjob-test --image=busybox:1.37 -- sh -c 'echo boom; exit 1' >/dev/null
  "${KUBECTL[@]}" patch job waitjob-test --type=merge -p '{"spec":{"backoffLimit":0}}' >/dev/null 2>&1
  start=$(date +%s)
  out="$("$ROOT/scripts/wait-job.sh" waitjob-test 5m 2>&1)"
  local rc=$?
  secs=$(($(date +%s) - start))
  "${KUBECTL[@]}" delete job waitjob-test --ignore-not-found >/dev/null
  if [[ $rc -ne 0 && $secs -lt 120 && "$out" == *"make pull-models"* ]]; then
    pass wait_fails_fast
  else
    fail wait_fails_fast "rc=$rc secs=$secs out=$(tail -2 <<<"$out")"
  fi
}

# The image registry must listen on loopback only (anyone on the LAN could push otherwise).
check_registry_loopback() {
  local ports
  ports="$(docker port agno-registry 2>/dev/null)"
  if [[ -z "$ports" ]]; then
    pass registry_loopback
  elif grep -qv '127.0.0.1' <<<"$ports"; then
    fail registry_loopback "published on: $(tr '\n' ' ' <<<"$ports")"
  else
    pass registry_loopback
  fi
}

ALL=(preflight postgres ollama aspire rerun job_tracks_models wait_fails_fast registry_loopback)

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
