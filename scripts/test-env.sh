# shellcheck shell=bash
# Sourced by the test scripts: free ports, port-forwards and one new test database.
# Run preflight.sh first and set KUBECTL (an array), as for auth.sh. Then:
#   trap cleanup_test_env EXIT
#   trap 'exit 130' INT TERM
# Call forward and create_test_db in the shell itself, not in $(...): they save what they made,
# and the cleanup only removes that.

# The name of this run's database. A value from the environment is not ours.
TEST_DB=""
_made_db=""
TEST_FORWARDS=()

# Prints a free local port. The system picks a high one, so never 5432, 7777 or 11434.
free_port() {
  python3 -c 'import socket
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    print(s.getsockname()[1])'
}

# forward <svc> <port> <remote>: port-forward on 127.0.0.1. Returns 1 when it does not start.
forward() {
  local svc="$1" port="$2" remote="$3" log pid
  case "$port" in
    5432 | 7777 | 11434)
      echo "ERROR: port $port belongs to make ports" >&2
      return 1
      ;;
  esac
  log="$(mktemp)" || return 1
  "${KUBECTL[@]}" port-forward --address 127.0.0.1 "svc/$svc" "$port:$remote" >"$log" 2>&1 &
  pid=$!
  TEST_FORWARDS+=("$pid")
  # kubectl prints this line when it listens. An open port alone can belong to another program.
  for _ in $(seq 1 60); do
    if grep -q "^Forwarding from" "$log"; then
      rm -f "$log"
      return 0
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.25
  done
  echo "ERROR: no port-forward to svc/$svc: $(tail -1 "$log")" >&2
  rm -f "$log"
  return 1
}

# _psql <database> <sql>
_psql() {
  "${KUBECTL[@]}" exec deploy/postgres -- psql -q -v ON_ERROR_STOP=1 -U agno -d "$1" -c "$2"
}

# Makes a database test_<8 letters> with the vector extension and sets TEST_DB.
create_test_db() {
  local name out
  if [[ -n "$_made_db" ]]; then
    echo "ERROR: this run already has the test database $_made_db" >&2
    return 1
  fi
  name="test_$(head -c 1000 /dev/urandom | LC_ALL=C tr -dc '[:lower:]' | cut -c 1-8)"
  # Saved before the create: Ctrl-C or a lost connection must not leave a database behind.
  TEST_DB="$name"
  _made_db="$name"
  if ! out="$(_psql postgres "create database $name" 2>&1)"; then
    echo "ERROR: no test database: $out" >&2
    if [[ "$out" == *"already exists"* ]]; then
      TEST_DB=""
      _made_db=""
    fi
    return 1
  fi
  if ! out="$(_psql "$name" "create extension vector" 2>&1)"; then
    echo "ERROR: no vector extension in $name: $out" >&2
    return 1
  fi
}

# Drops the database in TEST_DB, only when create_test_db made it in this run.
drop_test_db() {
  local LC_ALL=C out
  if [[ ! "$TEST_DB" =~ ^test_[a-z]{8}$ || "$TEST_DB" != "$_made_db" ]]; then
    echo "ERROR: '$TEST_DB' is not a test database of this run" >&2
    return 1
  fi
  # force: a killed test process can still have an open connection.
  if ! out="$(_psql postgres "drop database if exists $TEST_DB with (force)" 2>&1)"; then
    echo "ERROR: the test database $TEST_DB is still there: $out" >&2
    return 1
  fi
  TEST_DB=""
  _made_db=""
}

# Stops the port-forwards of this run and drops its database. Safe to call twice.
cleanup_test_env() {
  local pid
  # A second Ctrl-C must not stop the cleanup halfway.
  trap '' INT TERM
  for pid in ${TEST_FORWARDS[@]+"${TEST_FORWARDS[@]}"}; do
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  done
  TEST_FORWARDS=()
  if [[ -n "$_made_db" ]]; then
    TEST_DB="$_made_db"
    drop_test_db
  fi
}
