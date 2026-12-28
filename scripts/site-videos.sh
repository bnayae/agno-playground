#!/usr/bin/env bash
# Put the lesson videos and their captions into site/public/videos (not in git).
# Usage: site-videos.sh                   copy the videos that were built on this machine
#        site-videos.sh --release <tag>   download them from the GitHub Release
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="${REPO:-bnayae/agno-playground}"
OUT="$ROOT/site/public/videos"
NAMES=(overview m0 m1 m2 m3 m4 m5 m6 m7 m8)

part="$(mktemp -d)"
trap 'rm -rf "$part"' EXIT

case "${1:-}" in
  "")
    for name in "${NAMES[@]}"; do
      cp "$ROOT/videos/out/$name.mp4" "$ROOT/videos/out/$name.vtt" "$part/"
    done
    ;;
  --release)
    tag="${2:?usage: site-videos.sh --release <tag>}"
    for name in "${NAMES[@]}"; do
      gh release download "$tag" --repo "$REPO" --dir "$part" --pattern "$name.mp4" --pattern "$name.vtt"
    done
    ;;
  *)
    echo "usage: site-videos.sh [--release <tag>]" >&2
    exit 1
    ;;
esac

# Check before the copy, so that a bad download never reaches the site.
node "$ROOT/site/scripts/check-videos.ts" --files "$part"
mkdir -p "$OUT"
cp "$part"/* "$OUT/"
echo "OK: ${#NAMES[@]} videos in site/public/videos"
