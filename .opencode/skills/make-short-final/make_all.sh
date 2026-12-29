#!/usr/bin/env bash
set -u
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p stories videos
found=0
failures=0
for f in stories/*.txt; do
  [ -f "$f" ] || continue
  found=1
  n="$(basename "$f" .txt)"
  if [ -f "videos/$n.mp4" ]; then
    echo "SKIP: videos/$n.mp4"
    continue
  fi
  attempt=1
  ok=0
  while [ "$attempt" -le 2 ]; do
    echo "RENDER ($attempt/2): $f"
    if python3 "$here/make_video.py" "$f"; then
      ok=1
      break
    fi
    attempt=$((attempt + 1))
  done
  if [ "$ok" -eq 0 ]; then
    echo "FAILED: $f"
    failures=$((failures + 1))
  fi
done
[ "$found" -eq 0 ] && { echo "Put story files in stories/"; exit 1; }
echo "BATCH COMPLETE: failures=$failures"
exit "$failures"
