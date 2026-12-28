#!/usr/bin/env bash
# Record the screen takes of one lesson. Usage: video-takes.sh <lesson> [<take>]
# Skips takes whose tape or script did not change. With <take>, records that one again.
set -euo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
# Not 18888: another Aspire may run there. videos/scripts/browser.ts uses the same port.
ASPIRE_PORT=18898
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

lesson="${1:?usage: video-takes.sh <lesson> [<take>]}"
if ! [[ "$lesson" =~ ^[a-z0-9]+$ && -f "videos/$lesson/script.md" ]]; then
  echo "ERROR: no lesson '$lesson' with a script.md under videos/" >&2
  exit 1
fi
only="${2:-}"
takes="$(node videos/scripts/takes.ts "$lesson")"
if [[ -n "$only" ]] && ! cut -f1 <<<"$takes" | grep -qx "$only"; then
  echo "ERROR: lesson $lesson has no take '$only'" >&2
  exit 1
fi
scripts/preflight.sh "$KUBE_CONTEXT" "$NS"

pids=()
cleanup() { for pid in ${pids[@]+"${pids[@]}"}; do kill "$pid" 2>/dev/null || true; done; }
trap cleanup EXIT

# forward <svc> <local> <remote>: the tapes show port 7777, so a busy port is an error.
forward() {
  if lsof -nP -iTCP:"$2" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "ERROR: port $2 is in use. Stop make ports, or the program that uses it" >&2
    exit 1
  fi
  # Some takes restart the app. The forward ends with its pod, so it starts again.
  (
    trap 'kill "$child" 2>/dev/null; exit' TERM
    while true; do
      kubectl --context "$KUBE_CONTEXT" -n "$NS" port-forward "svc/$1" "$2:$3" >/dev/null 2>&1 &
      child=$!
      wait "$child" || true
      sleep 1
    done
  ) &
  pids+=($!)
  for _ in $(seq 1 30); do
    curl -s -o /dev/null "http://localhost:$2/" && return 0
    sleep 0.5
  done
  echo "ERROR: no answer from $1 on port $2" >&2
  exit 1
}
forward app 7777 7777
forward aspire-dashboard "$ASPIRE_PORT" 18888

mkdir -p "videos/.takes/$lesson"
for take in $(cut -f1 <<<"$takes"); do
  # Read the state again for each take: a new terminal take makes the takes after it stale.
  IFS=$'\t' read -r _ state source file hash_file hash < <(node videos/scripts/takes.ts "$lesson" | grep "^$take"$'\t')
  [[ -n "$only" && "$take" != "$only" ]] && continue
  if [[ -z "$only" && "$state" == fresh ]]; then
    echo "KEEP $take"
    continue
  fi
  part="videos/.takes/$lesson/part-$take.${file##*.}"
  rm -f "$part"
  if [[ "$source" == *.tape ]]; then
    vhs --quiet --output "$part" "videos/$source" </dev/null
  else
    node "videos/$source" "$part" </dev/null
  fi
  [[ -s "$part" ]] || { echo "FAIL $take: nothing was recorded" >&2; exit 1; }
  mv "$part" "videos/$file"
  echo "$hash" >"videos/$hash_file"
  echo "DONE $take"
done
