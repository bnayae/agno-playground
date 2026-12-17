#!/usr/bin/env bash
# Ensure the local image registry runs. The kind node pulls localhost:5001/<image> (ADR 0006).
# Plumbing only: a Docker container, not a Kubernetes workload. Loopback-only on purpose.
set -euo pipefail

NAME=agno-registry
IMAGE=registry:2.8.3

if ! docker inspect "$NAME" >/dev/null 2>&1; then
  docker run -d --restart=always -p 127.0.0.1:5001:5000 --name "$NAME" "$IMAGE" >/dev/null
elif [[ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != "true" ]]; then
  docker start "$NAME" >/dev/null
fi

for _ in $(seq 1 20); do
  curl -fsS -o /dev/null http://localhost:5001/v2/ && exit 0
  sleep 0.5
done
echo "ERROR: $NAME is not answering on localhost:5001" >&2
exit 1
