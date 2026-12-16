#!/usr/bin/env bash
# Decide how our own images reach the kind node of Docker Desktop Kubernetes.
# Prints IMAGE_MODE=never|registry|none (and REGISTRY_ADDR for registry).
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: these scripts can be run directly, outside make.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
IMG=agno-demo-spike:dev

cleanup() { "${KUBECTL[@]}" delete pod spike --ignore-not-found --wait=false >/dev/null 2>&1; }
trap cleanup EXIT

# run_spike <image> <pull-policy>: true if the pod logs spike-ok within 60s.
run_spike() {
  cleanup
  "${KUBECTL[@]}" wait --for=delete pod/spike --timeout=30s >/dev/null 2>&1
  "${KUBECTL[@]}" run spike --image="$1" --image-pull-policy="$2" --restart=Never >/dev/null || return 1
  for _ in $(seq 1 30); do
    if grep -q spike-ok <<<"$("${KUBECTL[@]}" logs spike 2>/dev/null)"; then return 0; fi
    sleep 2
  done
  "${KUBECTL[@]}" get pod spike -o jsonpath='{.status.containerStatuses[0].state}' 2>/dev/null; echo
  return 1
}

docker build -q -t "$IMG" "$ROOT/deploy/spike" >/dev/null || { echo "IMAGE_MODE=none (docker build failed)"; exit 1; }

if run_spike "$IMG" Never; then
  echo "IMAGE_MODE=never"
  exit 0
fi

if ! grep -qx agno-registry <<<"$(docker ps --format "{{.Names}}")"; then
  docker run -d --restart=always -p 127.0.0.1:5001:5000 --name agno-registry registry:2.8.3 >/dev/null || true
fi
for addr in localhost:5001 host.docker.internal:5001; do
  docker tag "$IMG" "localhost:5001/$IMG"
  docker push -q "localhost:5001/$IMG" >/dev/null || continue
  if run_spike "$addr/$IMG" Always; then
    echo "IMAGE_MODE=registry"
    echo "REGISTRY_ADDR=$addr"
    exit 0
  fi
done

echo "IMAGE_MODE=none"
"${KUBECTL[@]}" describe pod spike 2>/dev/null | tail -8
exit 1
