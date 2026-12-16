#!/usr/bin/env bash
# Refuse to touch any cluster except the local Docker Desktop one.
# Usage: preflight.sh <kube-context>
set -euo pipefail

ctx="${1:?usage: preflight.sh <kube-context>}"
readonly ALLOWED_CONTEXT="docker-desktop"
readonly MIN_DOCKER_GB=8

# This machine also has EKS contexts; a typo in KUBE_CONTEXT must never reach them.
if [[ "$ctx" != "$ALLOWED_CONTEXT" ]]; then
  echo "ERROR: context '$ctx' is not $ALLOWED_CONTEXT" >&2
  exit 1
fi

if ! kubectl config get-contexts "$ctx" >/dev/null 2>&1; then
  echo "ERROR: context '$ctx' not found in kubeconfig (is Kubernetes enabled in Docker Desktop?)" >&2
  exit 1
fi

mem_bytes="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
mem_gb=$((mem_bytes / 1024 / 1024 / 1024))
if ((mem_gb < MIN_DOCKER_GB)); then
  echo "WARN: Docker has ${mem_gb} GB RAM; ${MIN_DOCKER_GB} GB recommended"
fi
