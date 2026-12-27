# Sourced by a tape before its first visible line: `make evaluate` then also saves its output,
# so that the takes after it can use the run id. The command on screen stays the one of the lesson.
keep_file="videos/.takes/$1/kept.txt"
make() {
  if [ "$1" = evaluate ]; then command make "$@" | tee "$keep_file"; else command make "$@"; fi
}
kept_run() { sed -n 's/.*"run_id": "\([^"]*\)".*/\1/p' "$keep_file" | head -1; }
