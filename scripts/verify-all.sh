#!/usr/bin/env bash
# The full run: all checks of M0 to M8 in the cluster, on qwen3:1.7b (make verify).
# Usage: verify-all.sh
# M3 to M8 share one chain of three evaluations (verify-chain.sh cluster). The models always run in
# the cluster in this run, also after `make model-server M=host`.
# A failed part does not stop the others. The last line and the exit code say the result:
#   PASSED 0    every part passed
#   FAILED 1    at least one part failed or did not finish, or the settings are not back
#   FAILED 2    the app does not use qwen3:1.7b or the feedback mode digest. The run stopped, because
#               the rest would prove nothing
# After a signal: STOPPED, and 128 + the signal.
# At the end it puts back the settings that it found: the model, FEEDBACK_MODE, TEAM_MODE, and where
# the models run. CHAIN_LIMIT_S is the limit of the chain in seconds.
set -uo pipefail

if [[ $# -ne 0 ]]; then
  echo "usage: verify-all.sh" >&2
  exit 1
fi
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if ! "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS"; then
  echo "FAILED: this needs the cluster of Docker Desktop. No part ran." >&2
  exit 1
fi
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# shellcheck source=scripts/test-env.sh
source "$ROOT/scripts/test-env.sh"

MODEL=qwen3:1.7b
FEEDBACK=digest
# For all parts. The saved choice in deploy/.model-server does not change.
export MODEL_SERVER=cluster KUBE_CONTEXT NS
export CHAIN_LIMIT_S="${CHAIN_LIMIT_S:-1800}"
# Without the flags of an outer make: `make -i` would hide a failed step, and
# `make verify MODEL_SERVER=host` would win over the line above.
unset MAKEFLAGS MFLAGS MAKEOVERRIDES

CONFIG_LIMIT_S=240
# make up builds the image and can wait for the models.
UP_LIMIT_S=2400
# The chain deletes its notes and restarts the app when it stops.
STOP_LIMIT_S=480

PARTS=(m0 m1 m2 chain "m5 models" "m6 confirm" m7)
command_of() {
  case "$1" in
    chain) echo "verify-chain.sh cluster" ;;
    "m5 models") echo "verify-m5.sh models" ;;
    "m6 confirm") echo "verify-m6.sh confirm" ;;
    *) echo "verify-$1.sh all" ;;
  esac
}

LINES_DONE=()
TIMES=""
DONE=" "
FAILED=()
PART_PID=""
RESTARTS=""
# The settings that this run found: model, feedback mode, team mode, address of Ollama.
FOUND_MODEL="" FOUND_FEEDBACK="" FOUND_TEAM="" FOUND_OLLAMA=""
CHANGED=""
FINISHED=""

load() { uptime | sed 's/.*averages*: *//'; }

# --- The settings ---

# Prints four lines. Returns 1 when they cannot be read.
read_settings() {
  limited "$SQL_LIMIT_S" "${KUBECTL[@]}" get configmap app-config \
    -o jsonpath='{.data.SYSTEM2_MODEL}{"\n"}{.data.FEEDBACK_MODE}{"\n"}{.data.TEAM_MODE}{"\n"}{.data.OLLAMA_HOST}{"\n"}'
}
save_settings() {
  local settings
  settings="$(read_settings)" || return 1
  {
    read -r FOUND_MODEL
    read -r FOUND_FEEDBACK
    read -r FOUND_TEAM
    read -r FOUND_OLLAMA
  } <<<"$settings"
  [[ -n "$FOUND_MODEL" && -n "$FOUND_FEEDBACK" && -n "$FOUND_TEAM" && -n "$FOUND_OLLAMA" ]]
}
# The app used Ollama on this machine. The app is asked, not the saved choice: they can differ.
found_host() { [[ "$FOUND_OLLAMA" == http://host.docker.internal:11434 ]]; }
# make up knows only these two addresses, so it could not put another one back.
known_ollama() { found_host || [[ "$FOUND_OLLAMA" == http://ollama:11434 ]]; }

# up <cluster|host>: make up with this choice. Its own session: a second Ctrl-C does not reach it.
up() {
  limited "$UP_LIMIT_S" make --no-print-directory -C "$ROOT" up MODEL_SERVER="$1" </dev/null
}

# Returns 1 when a setting is not back. Then it prints what to do.
put_back() {
  local now up_failed=""
  [[ -n "$CHANGED" ]] || return 0
  echo
  echo "Putting the settings back: $FOUND_MODEL, FEEDBACK_MODE=$FOUND_FEEDBACK, TEAM_MODE=$FOUND_TEAM"
  if found_host; then
    echo "The models go back to Ollama on this machine (make up)"
    up host >"$TMP/up" 2>&1 || {
      up_failed=1
      tail -5 "$TMP/up"
    }
  fi
  for _ in 1 2; do
    # The restart also ends an evaluation that still runs.
    set_app_config "$CONFIG_LIMIT_S" "SYSTEM2_MODEL=$FOUND_MODEL" "FEEDBACK_MODE=$FOUND_FEEDBACK" \
      "TEAM_MODE=$FOUND_TEAM" || continue
    now="$(read_settings)" || continue
    if [[ "$now" == "$FOUND_MODEL"$'\n'"$FOUND_FEEDBACK"$'\n'"$FOUND_TEAM"$'\n'"$FOUND_OLLAMA" ]]; then
      # The settings can match while the Ollama pod is still there.
      [[ -z "$up_failed" ]] || break
      CHANGED=""
      return 0
    fi
  done
  cat >&2 <<EOF
WARN: the settings are not all back. Do it by hand:
EOF
  if found_host; then echo "  MODEL_SERVER=host make up" >&2; fi
  cat >&2 <<EOF
  ${KUBECTL[*]} patch configmap app-config --type merge -p '{"data":{"SYSTEM2_MODEL":"$FOUND_MODEL","FEEDBACK_MODE":"$FOUND_FEEDBACK","TEAM_MODE":"$FOUND_TEAM"}}'
  ${KUBECTL[*]} rollout restart deploy/app
EOF
  return 1
}

# --- Cleanup ---

# Each part is its own process group. It gets time for its own cleanup, then this run goes on.
# shellcheck disable=SC2329 # on_exit calls it
stop_part() {
  local end=$((SECONDS + STOP_LIMIT_S))
  [[ -n "$PART_PID" ]] || return 0
  kill -TERM -- "-$PART_PID" 2>/dev/null
  while kill -0 -- "-$PART_PID" 2>/dev/null && ((SECONDS < end)); do sleep 0.25; done
  kill -KILL -- "-$PART_PID" 2>/dev/null
  wait "$PART_PID" 2>/dev/null
  PART_PID=""
}
# shellcheck disable=SC2329 # the trap calls it
on_exit() {
  local rc=$? back=""
  [[ -z "$FINISHED" ]] || return "$rc"
  # A second Ctrl-C, or a closed pipe, must not stop the cleanup halfway.
  trap '' HUP INT TERM PIPE
  [[ -z "$PART_PID" ]] || echo "Stopping. The part that runs cleans up first, please wait."
  stop_part
  put_back || back=" Left behind: the settings are not all back, see the WARN above."
  rm -rf "$TMP"
  release_live_lock
  echo "STOPPED before the end, after $SECONDS s. This is not a pass.$back"
}
exit_on_signals() {
  trap 'exit 129' HUP
  trap 'exit 130' INT
  trap 'exit 143' TERM
}
TMP="$(mktemp -d)" || exit 1
trap on_exit EXIT
exit_on_signals

# finish [<exit code> <reason>]: the end of the run. The reason says why the other parts did not run.
finish() {
  local rc="${1:-0}" why="${2:-}" name line
  trap '' HUP INT TERM PIPE
  put_back || FAILED+=("put back")
  rm -rf "$TMP"
  release_live_lock
  FINISHED=1
  echo
  for line in ${LINES_DONE[@]+"${LINES_DONE[@]}"}; do echo "$line"; done
  for name in "${PARTS[@]}"; do
    # A part without a result is never a pass.
    if [[ "$DONE" != *" ${name// /_} "* ]]; then
      echo "NOT RUN $name: ${why:-the run ended early}"
      [[ "$rc" -ne 0 ]] || rc=1
    fi
  done
  [[ ${#FAILED[@]} -eq 0 || "$rc" -ne 0 ]] || rc=1
  echo "Load average: $LOAD_START at the start, $(load) at the end."
  if [[ "$rc" -eq 0 ]]; then
    echo "PASSED after $SECONDS s:$TIMES"
  else
    line=""
    for name in ${FAILED[@]+"${FAILED[@]}"}; do line+="${line:+, }$name"; done
    echo "FAILED${line:+ $line}${why:+ ($why)} after $SECONDS s:${TIMES:- no part ran}"
  fi
  exit "$rc"
}

# --- The parts ---

# set_test_settings <when>: a failure here does not stop the run. check_settings then does it.
set_test_settings() {
  echo "Setting $MODEL and FEEDBACK_MODE=$FEEDBACK $1 (restarts the app)"
  set_app_config "$CONFIG_LIMIT_S" "SYSTEM2_MODEL=$MODEL" "FEEDBACK_MODE=$FEEDBACK" ||
    echo "WARN: the change of the settings $1 did not work" >&2
}

# check_settings <part>: the pod is asked, not the ConfigMap: a change there works only after a
# restart. A run of 2026-12-24 was worth nothing, because its model was the small one.
check_settings() {
  local found="" model="" feedback="" wrong=""
  for _ in 1 2 3; do
    if found="$(limited "$SQL_LIMIT_S" "${KUBECTL[@]}" exec deploy/app -- printenv SYSTEM2_MODEL FEEDBACK_MODE 2>&1)"; then
      { read -r model && read -r feedback; } <<<"$found"
      [[ "$model" == "$MODEL" ]] || wrong="the model of the app is '$model', not $MODEL"
      [[ "$feedback" == "$FEEDBACK" ]] ||
        wrong+="${wrong:+, and }the feedback mode of the app is '$feedback', not $FEEDBACK"
      [[ -z "$wrong" ]] || finish 2 "stopped before $1: $wrong"
      return
    fi
    sleep 5
  done
  finish 2 "stopped before $1: cannot read the settings of the app: $(tail -1 <<<"$found")"
}

# run_part <name>
run_part() {
  local name="$1" start=$SECONDS stopped=0 seconds rc words
  read -r -a words <<<"$(command_of "$name")"
  echo
  echo "=== $name: scripts/${words[*]} (after $SECONDS s, load average $(load))"
  # A signal in this part waits until PART_PID is known, or the cleanup would miss the part.
  trap 'stopped=129' HUP
  trap 'stopped=130' INT
  trap 'stopped=143' TERM
  # With set -m, bash starts the part in its own process group. In the background, a signal to
  # this script alone works at once.
  set -m
  "$ROOT/scripts/${words[0]}" "${words[@]:1}" </dev/null &
  PART_PID=$!
  set +m
  exit_on_signals
  [[ "$stopped" -eq 0 ]] || exit "$stopped"
  wait "$PART_PID"
  rc=$?
  PART_PID=""
  seconds=$((SECONDS - start))
  DONE+="${name// /_} "
  TIMES+="${TIMES:+,} $name $seconds s"
  if [[ "$rc" -eq 0 ]]; then
    LINES_DONE+=("PASS $name ($seconds s)")
  else
    FAILED+=("$name")
    LINES_DONE+=("FAIL $name (exit code $rc, $seconds s)")
  fi
  report_ollama_restart "$RESTARTS" "during $name"
  RESTARTS="$(ollama_restarts)"
  return "$rc"
}

echo "Full run, pid $$. It takes about 15 minutes, and longer on a busy machine."
LOAD_START="$(load)"
if ! take_live_lock; then
  finish 1 "no lock"
fi
# The chain takes the lock too. With this it knows that the lock is ours, so no other live run can
# start between two parts.
export LIVE_LOCK_HOLDER=$$
SECONDS=0
LOAD_START="$(load)"
if ! save_settings; then
  # Without them, this run could not put anything back.
  finish 1 "cannot read the settings of the app. Run make up first"
fi
# After kill -9 or a power loss, a reader can put them back with this line.
echo "Found settings: SYSTEM2_MODEL=$FOUND_MODEL FEEDBACK_MODE=$FOUND_FEEDBACK TEAM_MODE=$FOUND_TEAM OLLAMA_HOST=$FOUND_OLLAMA"
if ! known_ollama; then
  finish 1 "the app uses the Ollama $FOUND_OLLAMA. This run could not put that address back, so nothing was changed"
fi
RESTARTS="$(ollama_restarts)"
CHANGED=1
if found_host; then
  cat <<EOF
The app uses Ollama on this machine, but this run tests the models in the cluster.
So it now runs make up for the cluster:
  - It starts the Ollama pod, which reserves 6 GiB of the memory of Docker.
  - It downloads the models that the pod does not have, up to 1.9 GB.
At the end, the app uses Ollama on this machine again.
EOF
  if ! up cluster >"$TMP/up" 2>&1; then
    cat "$TMP/up"
    finish 1 "make up could not move the models to the cluster, see its output above"
  fi
  RESTARTS="$(ollama_restarts)"
fi

run_part m0
# make up in m0 sets the small model of deploy/base/app.yaml.
set_test_settings "after m0"
for part in "${PARTS[@]:1}"; do
  check_settings "$part"
  if ! run_part "$part" && [[ "$part" == chain ]]; then
    # An evaluation that still runs in the pod would slow down the next parts, and the chain may
    # have left the mode learning.
    set_test_settings "after the failed chain"
  fi
done
finish
