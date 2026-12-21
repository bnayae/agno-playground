#!/usr/bin/env bash
# curl for make targets that call the app: adds the OS_SECURITY_KEY bearer when it is on.
# Usage: app-curl.sh <curl arguments>
set -uo pipefail

KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# Guard first: reading the Secret must never touch another cluster.
"$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || exit 1
KUBECTL=(kubectl --context "$KUBE_CONTEXT" -n "$NS")
# shellcheck source=scripts/auth.sh
source "$ROOT/scripts/auth.sh"
app_curl "$@"
