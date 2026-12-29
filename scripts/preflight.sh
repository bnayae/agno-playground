#!/usr/bin/env bash
# Refuse to touch any cluster except the local Docker Desktop one.
# Usage: preflight.sh <kube-context> [namespace]
set -euo pipefail

ctx="${1:?usage: preflight.sh <kube-context> [namespace]}"
ns="${2:-agno-demo}"
readonly ALLOWED_CONTEXT="docker-desktop"
readonly ALLOWED_NS="agno-demo"

# This machine also has EKS contexts; a typo in KUBE_CONTEXT must never reach them.
if [[ "$ctx" != "$ALLOWED_CONTEXT" ]]; then
  echo "ERROR: context '$ctx' is not $ALLOWED_CONTEXT" >&2
  exit 1
fi

# NS is passed to `kubectl delete --all` by `make down`; only our namespace is allowed.
if [[ "$ns" != "$ALLOWED_NS" ]]; then
  echo "ERROR: namespace '$ns' is not $ALLOWED_NS" >&2
  exit 1
fi

if ! kubectl config get-contexts "$ctx" >/dev/null 2>&1; then
  echo "ERROR: context '$ctx' not found in kubeconfig (is Kubernetes enabled in Docker Desktop?)" >&2
  exit 1
fi

# What Docker needs, in tenths of a GiB: the pods reserve 8.25 (cluster) or 2.25 (host), Kubernetes
# needs about 0.3, and a restart of the app 1 more for a short time.
# A wrong saved choice is not an error here: the targets that use it stop with their own message.
server="$("$(dirname "${BASH_SOURCE[0]}")/model-server.sh" show 2>/dev/null)" || server=cluster
if [[ "$server" == host ]]; then
  need=36 where="on this machine"
else
  need=96 where="in the cluster"
fi

# With Docker off, docker info prints 0 and fails.
bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null)" || bytes=""
if [[ ! "$bytes" =~ ^[1-9][0-9]*$ ]]; then
  echo "WARN: cannot read the memory of Docker (is Docker running?)"
  exit 0
fi
mib=$((bytes / 1024 / 1024))
if ((mib < need * 1024 / 10)); then
  # Cut, not rounded: 9.59 must not show as 9.6.
  have=$((mib * 10 / 1024))
  echo "WARN: Docker has $((have / 10)).$((have % 10)) GiB of memory; $((need / 10)).$((need % 10)) GiB needed with the models $where"
fi
