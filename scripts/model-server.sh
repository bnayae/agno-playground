#!/usr/bin/env bash
# Where the models run: in the cluster (default), or in Ollama on this machine (docs/adr/0008).
# Usage: model-server.sh <command>
#   show                 print the choice, cluster or host: the variable MODEL_SERVER first,
#                        then the file deploy/.model-server, then cluster
#   check                exit 0 when Ollama on this machine answers
#   list                 ollama list of this machine
#   pull                 download the missing models into Ollama on this machine (asks first)
#   matches-app          exit 0 when the running app uses the Ollama of the choice
#   set <cluster|host>   save the choice and run make up
# YES=1 skips the question of pull. MODELS replaces the list of deploy/base/models.env.
# This script never installs, starts or stops Ollama, and never replaces a model.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHOICE_FILE="$ROOT/deploy/.model-server"
ADDRESS=127.0.0.1:11434
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"

die() { echo "ERROR: $1" >&2; exit 1; }

# The address is fixed: an OLLAMA_HOST of the reader must not lead to another server.
host_ollama() { OLLAMA_HOST="$ADDRESS" ollama "$@"; }

show() {
  local choice="${MODEL_SERVER:-}" from="the variable MODEL_SERVER"
  if [[ -z "$choice" && -f "$CHOICE_FILE" ]]; then
    choice="$(cat "$CHOICE_FILE")"
    # Only the ends: "clu ster" is a wrong value.
    choice="${choice#"${choice%%[![:space:]]*}"}"
    choice="${choice%"${choice##*[![:space:]]}"}"
    from="the file deploy/.model-server"
  fi
  case "${choice:=cluster}" in
    cluster | host) echo "$choice" ;;
    *) die "$from holds '$choice'. Use cluster or host" ;;
  esac
}

check() {
  local version
  # `make ports` can put the Ollama of the cluster on this address. That one is the wrong server.
  if grep -q '^ckubectl' <<<"$(lsof -nP -a "-iTCP@$ADDRESS" -sTCP:LISTEN -Fc 2>/dev/null)"; then
    die "port 11434 leads to the Ollama in the cluster (make ports). Stop make ports, start your own Ollama, and try again"
  fi
  if command -v ollama >/dev/null 2>&1 &&
    version="$(curl -fsS -m 5 "http://$ADDRESS/api/version" 2>/dev/null)"; then
    echo "Ollama on this machine answers: $version"
    return
  fi
  cat >&2 <<EOF
ERROR: Ollama does not answer on $ADDRESS of this machine.
  1. Install it, if you do not have it: https://ollama.com/download
  2. Start it: open the Ollama app, or run 'ollama serve' in a second terminal.
     Keep its default address, so that only this machine can reach it.
  3. Run the same command again.
Nothing was changed.
EOF
  exit 1
}

# check comes first: on a Mac, the ollama command itself can start the Ollama app.
list() {
  check >&2
  host_ollama list
}

# has_model <name>: true when `ollama list` in LISTED shows the name.
has_model() {
  # A name without a tag (nomic-embed-text) is listed as "<name>:latest".
  awk -v name="$1" '$1 == name || $1 == name ":latest" { found = 1 } END { exit !found }' <<<"$LISTED"
}

# model_bytes <source>: the size of the model at Hugging Face.
model_bytes() {
  local repo="${1#hf.co/}"
  [[ "$1" == hf.co/*:* ]] || return 1
  curl -fsSL -m 30 "https://huggingface.co/v2/${repo%:*}/manifests/${repo##*:}" 2>/dev/null | python3 -c '
import json, sys
manifest = json.load(sys.stdin)
print(sum(item["size"] for item in [manifest["config"], *manifest["layers"]]))' 2>/dev/null
}

pull_source() {
  host_ollama pull "$1" && return
  [[ "$1" == hf.co/*:* ]] || die "ollama pull $1 failed"
  echo "The normal download failed. Sending the small files to Ollama first, then trying again."
  OLLAMA_HOST="http://$ADDRESS" MODELS="model=$1" sh "$ROOT/deploy/base/small-files.sh" ||
    die "cannot get the small files of $1. See the line above, and check your network"
  host_ollama pull "$1" || die "ollama pull $1 failed again. Check your network"
}

pull() {
  local models entry name src bytes total=0 unknown="" answer missing=() to_download=()
  check
  models="${MODELS:-$(sed -n 's/^MODELS=//p' "$ROOT/deploy/base/models.env")}"
  [[ -n "$models" ]] || die "no models in deploy/base/models.env"
  LISTED="$(host_ollama list)" || die "ollama list failed"
  for entry in $models; do
    name="${entry%%=*}" src="${entry#*=}"
    if has_model "$name"; then
      echo "KEEP $name: you already have a model with this name, the demo uses it"
      continue
    fi
    missing+=("$entry")
    # The reader has the source: only the short name is missing. A new pull could replace it.
    has_model "$src" || to_download+=("$entry")
  done
  [[ ${#missing[@]} -gt 0 ]] || return 0

  if [[ ${#to_download[@]} -gt 0 ]]; then
    echo "Models to download into Ollama on this machine:"
    for entry in "${to_download[@]}"; do
      name="${entry%%=*}" src="${entry#*=}"
      if bytes="$(model_bytes "$src")"; then
        total=$((total + bytes))
        echo "  $name  $((bytes / 1000000)) MB  ($src)"
      else
        unknown=" and the models of unknown size"
        echo "  $name  size unknown  ($src)"
      fi
    done
    echo "Total: $((total / 1000000)) MB$unknown"
    if [[ "${YES:-}" != "1" ]]; then
      answer=""
      read -r -p "Download? [y/N] " answer
      [[ "$answer" == [yY] ]] || { echo "Stopped. Nothing was changed."; exit 1; }
    fi
  fi

  for entry in "${missing[@]}"; do
    name="${entry%%=*}" src="${entry#*=}"
    has_model "$src" || pull_source "$src"
    host_ollama cp "$src" "$name" || die "ollama cp $src $name failed"
  done
}

# matches_app: fail when the running app uses another Ollama than the choice.
matches_app() {
  local choice expected actual
  choice="$(show)" || exit 1
  expected=http://ollama:11434
  [[ "$choice" == host ]] && expected=http://host.docker.internal:11434
  "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
  actual="$(kubectl --context "$KUBE_CONTEXT" -n "$NS" exec deploy/app -- printenv OLLAMA_HOST 2>&1)"
  [[ "$actual" == "$expected" ]] ||
    die "the choice is $choice, but OLLAMA_HOST of the app is '$actual'. Run make up"
}

not_finished() {
  local other=cluster again="Run make up again"
  [[ "$1" == cluster ]] && other=host
  if [[ -n "${MODEL_SERVER:-}" && "$MODEL_SERVER" != "$1" ]]; then
    # A plain `make up` would follow the variable, not the saved choice.
    again="Unset the variable MODEL_SERVER=$MODEL_SERVER and run make up again"
  fi
  echo "ERROR: The choice $1 is saved, but make up did not finish. $again, or run make model-server M=$other to go back." >&2
}

set_choice() {
  local choice="${1:-}"
  case "$choice" in
    cluster | host) ;;
    *) echo "usage: make model-server M=cluster|host" >&2; exit 1 ;;
  esac
  "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" || exit 1
  if [[ "$choice" == host ]]; then pull; fi
  echo "$choice" >"$CHOICE_FILE" || die "cannot write $CHOICE_FILE"
  # shellcheck disable=SC2064 # the choice of now
  trap "not_finished $choice; exit 130" INT
  # As an argument, the new choice wins over the variable MODEL_SERVER in this run.
  if ! make --no-print-directory -C "$ROOT" up MODEL_SERVER="$choice"; then
    not_finished "$choice"
    exit 1
  fi
  if [[ -n "${MODEL_SERVER:-}" && "$MODEL_SERVER" != "$choice" ]]; then
    echo "Models run on: $choice. Saved in deploy/.model-server."
    echo "WARN: the variable MODEL_SERVER=$MODEL_SERVER is set, and it wins over the saved choice. Unset it, or the next make up does not use $choice"
  else
    echo "Models run on: $choice. Saved in deploy/.model-server, so make up keeps it."
  fi
}

# Without this, Ctrl-C in a download would only stop `ollama pull`, and the script would go on.
trap 'exit 130' INT

case "${1:-}" in
  show) show ;;
  check) check ;;
  list) list ;;
  pull) pull ;;
  matches-app) matches_app ;;
  set) set_choice "${2:-}" ;;
  *) echo "usage: model-server.sh show|check|list|pull|matches-app|set <cluster|host>" >&2; exit 1 ;;
esac
