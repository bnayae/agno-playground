#!/bin/sh
# Works around ollama issue 20912: Hugging Face sends small files without a redirect, and
# `ollama pull` stops there with "no Location header in response". It skips a file that the
# server already has. So this script sends the files below 1 MB of each model to the server first,
# through its API ("Push a Blob" in docs/api.md of ollama). Remove it when `ollama pull` works.
# Usage: OLLAMA_HOST=http://<host>:<port> MODELS="<alias>=<source> ..." small-files.sh
# Used by the job ollama-pull and by scripts/model-server.sh. It needs only sh, curl and the usual small tools.
# Exit code is 0 only when every small file of every hf.co source is on the server.
set -u

LIMIT=1048576 # 1 MB
problems=0
problem() { echo "WARN: $1" >&2; problems=1; }

tmp="$(mktemp -d "${TMPDIR:-/tmp}/small-files.XXXXXX")" || exit 1
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -c1-64
}

# download <address> <file>: two tries. Not `curl --retry`: with -f, the curl 8.14.1 of macOS
# then ends with 0 after an HTTP error.
download() {
  curl -fsSL -m 60 -o "$2" "$1" || { sleep 2; curl -fsSL -m 60 -o "$2" "$1"; }
}

# list_files <manifest>: one line for each file, the object with its digest and size. An object
# inside such an object (annotations) is replaced by 0. Fails when a digest was not found.
list_files() {
  tr -d ' \t\r\n' <"$1" | sed -e ':a' -e 's/{\([^{}<>]*"digest":[^{}<>]*\)}/<\1>/g' \
    -e 's/{[^{}<>]*}/0/g' -e 'ta' | grep -o '<[^<>]*>' >"$tmp/list"
  [ "$(grep -o '"digest":' "$1" | wc -l)" -eq "$(wc -l <"$tmp/list")" ]
}

# send_file <source> <address of the repository> <digest>
send_file() {
  blob="$OLLAMA_HOST/api/blobs/$3"
  curl -fsS -m 30 -o /dev/null --head "$blob" 2>/dev/null && return
  if ! download "$2/blobs/$3" "$tmp/file"; then
    problem "cannot download a small file of $1"
    return
  fi
  # Before the upload: the server keeps the bytes of a file that it refused.
  if [ "sha256:$(sha256 "$tmp/file")" != "$3" ]; then
    problem "a file of $1 has the wrong hash. It was not used"
    return
  fi
  code="$(curl -sS -m 60 -o /dev/null -w '%{http_code}' -X POST --data-binary "@$tmp/file" "$blob")"
  case "$code" in
    200 | 201) echo "  sent $3 ($(($(wc -c <"$tmp/file"))) bytes)" ;;
    *) problem "Ollama did not take a small file of $1 (HTTP $code)" ;;
  esac
}

for entry in $MODELS; do
  src="${entry#*=}"
  case "$src" in hf.co/*:*) ;; *) continue ;; esac
  path="${src#hf.co/}"
  repo="https://huggingface.co/v2/${path%:*}"
  if ! download "$repo/manifests/${path##*:}" "$tmp/manifest" || ! grep -q '"digest"' "$tmp/manifest"; then
    problem "cannot read the file list of $src from Hugging Face"
    continue
  fi
  list_files "$tmp/manifest" || problem "cannot read every entry in the file list of $src"
  while read -r item; do
    digest="$(echo "$item" | sed -n 's/.*"digest":"\(sha256:[0-9a-f]*\)".*/\1/p')"
    size="$(echo "$item" | sed -n 's/.*"size":\([0-9][0-9]*\).*/\1/p')"
    if [ "${#digest}" -ne 71 ] || [ -z "$size" ]; then
      problem "strange entry in the file list of $src"
    elif [ "$size" -lt "$LIMIT" ]; then
      send_file "$src" "$repo" "$digest"
    fi
  done <"$tmp/list"
done
exit "$problems"
