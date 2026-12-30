#!/usr/bin/env bash
# Start the whole demo: Docker Desktop, the cluster, the pods, the ports and the pages.
# Usage: demo.sh   (make demo)
# WAIT_S is the limit in seconds for Docker, and again for Kubernetes. ANSWER_S is the one for a
# single call to Docker: a Docker Desktop that hangs can take the call and never answer.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KUBE_CONTEXT="${KUBE_CONTEXT:-docker-desktop}"
NS="${NS:-agno-demo}"
APP_PORT="${APP_PORT:-7777}"
ASPIRE_UI_PORT="${ASPIRE_UI_PORT:-18888}"
PG_PORT="${PG_PORT:-5432}"
OLLAMA_LOCAL_PORT="${OLLAMA_LOCAL_PORT:-11434}"
WAIT_S="${WAIT_S:-180}"
ANSWER_S="${ANSWER_S:-20}"

die() { echo "ERROR: $1" >&2; exit 1; }

# limited <command>...: kills the command and its programs after ANSWER_S, and returns 124.
limited() {
  python3 -c '
import os, signal, subprocess, sys
program = subprocess.Popen(sys.argv[2:], start_new_session=True)
try:
    sys.exit(program.wait(int(sys.argv[1])))
except (subprocess.TimeoutExpired, KeyboardInterrupt):
    os.killpg(program.pid, signal.SIGKILL)
    sys.exit(124)
' "$ANSWER_S" "$@"
}

docker_answers() { limited docker info >/dev/null 2>&1; }

in_use() { lsof -nP "-iTCP:$1" -sTCP:LISTEN >/dev/null 2>&1; }

# The port of the app is most often taken by another make ports, and make up would break that one.
check_app_port() {
  if in_use "$APP_PORT"; then
    die "port $APP_PORT is in use. If make ports or make demo runs in another terminal, stop it. Or use another port: make demo APP_PORT=7778"
  fi
}

# free_port <variable> <other port>: another port when the one in the variable is taken.
free_port() {
  local port="${!1}"
  in_use "$port" || return 0
  if in_use "$2"; then die "the ports $port and $2 are in use. Choose another one: make demo $1=<port>"; fi
  echo "Port $port is in use, so the demo uses $2 ($1)."
  printf -v "$1" %s "$2"
}

start_docker() {
  local end=$((SECONDS + WAIT_S))
  docker_answers && return
  echo "Docker is off. Starting Docker Desktop (at most $WAIT_S s)."
  docker desktop start --timeout "$WAIT_S" ||
    die "Docker Desktop did not start. Start it yourself, then run make demo again"
  # The start also succeeds when the app is open: while Docker still starts, or when it hangs.
  until docker_answers; do
    ((SECONDS < end)) ||
      die "Docker Desktop is open, but Docker does not answer. Quit Docker Desktop, then run make demo again"
    sleep 2
  done
}

wait_kubernetes() {
  local end=$((SECONDS + WAIT_S)) told=""
  until kubectl --context "$KUBE_CONTEXT" get --raw /readyz --request-timeout=5s >/dev/null 2>&1; do
    [[ -n "$told" ]] || echo "Waiting for Kubernetes (at most $WAIT_S s)."
    told=1
    ((SECONDS < end)) ||
      die "Kubernetes does not answer. Check that it is turned on in the settings of Docker Desktop, then run make demo again"
    sleep 2
  done
}

open_pages() {
  local url port opener="" end=$((SECONDS + 60))
  for port in "$APP_PORT" "$ASPIRE_UI_PORT"; do
    until curl -s -o /dev/null -m 2 "http://127.0.0.1:$port/"; do
      # $$ is make ports by now. Without it, there is nothing to wait for.
      kill -0 $$ 2>/dev/null || return
      if ((SECONDS >= end)); then
        echo "WARN: port $port does not answer, so no page was opened. Look at the lines above, then press Ctrl-C and run make demo again" >&2
        return
      fi
      sleep 1
    done
  done
  for opener in open xdg-open ""; do
    [[ -n "$opener" ]] && command -v "$opener" >/dev/null 2>&1 && break
  done
  echo
  echo "The demo is ready. Ctrl-C closes the ports, and the pods stay. make demo-down stops the pods."
  echo "In os.agno.com, connect to http://localhost:$APP_PORT"
  for url in "http://localhost:$ASPIRE_UI_PORT" https://os.agno.com; do
    if [[ -z "$opener" ]] || ! "$opener" "$url" >/dev/null 2>&1; then echo "Open $url"; fi
  done
}

# Only the errors: with Docker off, its warning about the memory says nothing new. make up repeats it.
# It checks the context first, and asks Docker last: 124 only says that Docker does not answer.
limited "$ROOT/scripts/preflight.sh" "$KUBE_CONTEXT" "$NS" >/dev/null || [[ $? -eq 124 ]] || exit 1
server="$("$ROOT/scripts/model-server.sh" show)" || exit 1
check_app_port
if [[ "$server" == host ]]; then "$ROOT/scripts/model-server.sh" check || exit 1; fi

start_docker
wait_kubernetes
# Again: a container of another project can start together with Docker and take the port.
check_app_port
make --no-print-directory -C "$ROOT" up || die "make up failed, see the lines above"

# As late as possible, for the same reason.
free_port ASPIRE_UI_PORT 18898
free_port PG_PORT 5433
if [[ "$server" == cluster ]]; then free_port OLLAMA_LOCAL_PORT 11435; fi

open_pages &
# exec: a signal to this script must reach make ports, or its port-forwards stay.
exec make --no-print-directory -C "$ROOT" ports APP_PORT="$APP_PORT" ASPIRE_UI_PORT="$ASPIRE_UI_PORT" \
  PG_PORT="$PG_PORT" OLLAMA_LOCAL_PORT="$OLLAMA_LOCAL_PORT"
