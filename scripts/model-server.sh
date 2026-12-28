#!/usr/bin/env bash
# Where the models run: in the cluster (default), or in Ollama on this machine (docs/adr/0008).
# Usage: model-server.sh <command>
#   show                 print the choice, cluster or host: the variable MODEL_SERVER first,
#                        then the file deploy/.model-server, then cluster
#   check                exit 0 when Ollama on this machine answers
#   list                 ollama list of this machine
#   pull                 download the missing models into Ollama on this machine (asks first)
#   set <cluster|host>   save the choice and run make up
# YES=1 skips the question of pull. MODELS replaces the list of deploy/base/models.env.
# This script never installs, starts or stops Ollama, and never replaces a model.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHOICE_FILE="$ROOT/deploy/.model-server"
ADDRESS=127.0.0.1:11434
readonly SMALL_FILE_LIMIT=1048576 # 1 MB

die() { echo "ERROR: $1" >&2; exit 1; }

# The address is fixed: an OLLAMA_HOST of the reader must not lead to another server.
host_ollama() { OLLAMA_HOST="$ADDRESS" ollama "$@"; }

show() {
  local choice="${MODEL_SERVER:-}" from="the variable MODEL_SERVER"
  if [[ -z "$choice" && -f "$CHOICE_FILE" ]]; then
    choice="$(tr -d '[:space:]' <"$CHOICE_FILE")"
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

# hf_url <source> <manifests|blobs> [<digest>]: the address at Hugging Face.
hf_url() {
  local repo="${1#hf.co/}"
  echo "https://huggingface.co/v2/${repo%:*}/$2/${3:-${repo##*:}}"
}

# manifest_files <source>: one line "<size> <digest>" for each file of the model.
manifest_files() {
  [[ "$1" == hf.co/*:* ]] || return 1
  curl -fsSL -m 30 "$(hf_url "$1" manifests)" 2>/dev/null | python3 -c '
import json, sys
manifest = json.load(sys.stdin)
for item in [manifest["config"], *manifest["layers"]]:
    print(item["size"], item["digest"])' 2>/dev/null
}

# Hugging Face sends small files without a redirect, and `ollama pull` stops there with
# "no Location header in response" (ollama issue 20912). A file that is already in the
# folder of Ollama is not downloaded, so put the small ones there, checked by their hash.
fetch_small_files() {
  local src=$1 blobs="${OLLAMA_MODELS:-$HOME/.ollama/models}/blobs" files size digest hash target part actual
  if [[ ! -d "$blobs" || ! -w "$blobs" ]]; then
    die "cannot write to $blobs, the folder where Ollama should keep its models.
If your Ollama uses another folder, set OLLAMA_MODELS to it and try again.
If Ollama runs as another user, this script cannot add the files. Use make model-server M=cluster"
  fi
  files="$(manifest_files "$src")" || die "cannot read the file list of $src from Hugging Face. Check your network"
  while read -r size digest; do
    hash="${digest#sha256:}"
    [[ "$size" =~ ^[0-9]+$ && "$hash" =~ ^[0-9a-f]{64}$ ]] || die "strange entry in the file list of $src: $size $digest"
    target="$blobs/sha256-$hash"
    [[ $size -lt $SMALL_FILE_LIMIT && ! -e "$target" ]] || continue
    part="$target.part-$$"
    if ! curl -fsSL -m 60 -o "$part" "$(hf_url "$src" blobs "$digest")"; then
      rm -f "$part"
      die "cannot download a small file of $src. Check your network"
    fi
    actual="$(python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$part")"
    if [[ "$actual" != "$hash" ]]; then
      rm -f "$part"
      die "a file of $src has the wrong hash. It was not used"
    fi
    mv "$part" "$target" || die "cannot write $target"
    echo "  got $digest ($size bytes)"
  done <<<"$files"
}

pull_source() {
  host_ollama pull "$1" && return
  [[ "$1" == hf.co/*:* ]] || die "ollama pull $1 failed"
  echo "The normal download failed. Getting the small files first, then trying again."
  fetch_small_files "$1"
  host_ollama pull "$1" || die "ollama pull $1 failed again. Check your network.
If your Ollama keeps its models in another folder than ${OLLAMA_MODELS:-$HOME/.ollama/models}, set OLLAMA_MODELS to it"
}

pull() {
  local models entry name src files bytes total=0 unknown="" answer missing=() to_download=()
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
      if files="$(manifest_files "$src")" && [[ -n "$files" ]]; then
        bytes="$(awk '{ sum += $1 } END { printf "%.0f", sum }' <<<"$files")"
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

set_choice() {
  local choice="${1:-}"
  case "$choice" in
    cluster | host) ;;
    *) echo "usage: make model-server M=cluster|host" >&2; exit 1 ;;
  esac
  "$ROOT/scripts/preflight.sh" "${KUBE_CONTEXT:-docker-desktop}" "${NS:-agno-demo}" || exit 1
  if [[ "$choice" == host ]]; then pull; fi
  echo "$choice" >"$CHOICE_FILE" || die "cannot write $CHOICE_FILE"
  if [[ -n "${MODEL_SERVER:-}" && "$MODEL_SERVER" != "$choice" ]]; then
    echo "WARN: the variable MODEL_SERVER=$MODEL_SERVER is set. It wins over the saved choice in later commands"
  fi
  # As an argument, the new choice wins over the variable MODEL_SERVER in this run.
  make --no-print-directory -C "$ROOT" up MODEL_SERVER="$choice" || exit 1
  echo "Models run on: $choice. Saved in deploy/.model-server, so make up keeps it."
}

# Without this, Ctrl-C in a download would only stop `ollama pull`, and the script would go on.
trap 'exit 130' INT

case "${1:-}" in
  show) show ;;
  check) check ;;
  list) list ;;
  pull) pull ;;
  set) set_choice "${2:-}" ;;
  *) echo "usage: model-server.sh show|check|list|pull|set <cluster|host>" >&2; exit 1 ;;
esac
