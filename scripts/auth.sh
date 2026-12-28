# Sourced by scripts that call the app (M6, ADR 0007). Needs KUBECTL (an array) to be set.
# When `make auth-on` created Secret os-security, app_curl sends its key as a bearer token;
# otherwise app_curl is plain curl. AgentOS then guards every route but /health, /, /info and the API docs.
# The key is never printed. It does show in this machine's process list while curl runs.

APP_AUTH=()
_os_key="$("${KUBECTL[@]}" get secret os-security -o jsonpath='{.data.OS_SECURITY_KEY}' 2>/dev/null |
  base64 --decode 2>/dev/null)"
if [[ -n "$_os_key" ]]; then
  APP_AUTH=(-H "Authorization: Bearer $_os_key")
fi
unset _os_key

app_curl() {
  # ${A[@]+"${A[@]}"}: an empty array under `set -u` breaks bash 3.2 (macOS) otherwise.
  curl ${APP_AUTH[@]+"${APP_AUTH[@]}"} "$@"
}
