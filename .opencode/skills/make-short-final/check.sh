#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
command -v ffmpeg >/dev/null || { echo "Missing: sudo apt install ffmpeg"; exit 1; }
python3 -c "import PIL" 2>/dev/null || { echo "Missing: sudo apt install python3-pil"; exit 1; }
t="$(mktemp -d)"
trap 'rm -rf "$t"' EXIT
cd "$t"
mkdir -p stories
cat <<'STORY' > stories/demo.txt
music=adaptive
key=dorian
bpm=128
fish | Reef wakes up @bg=ocean @pos=left @dur=1.4
shark | Shadow closes in @bg=ocean @mood=spooky @bpm=150 @zoom=1.3
bars | Drop hits hard @bg=neon @mood=hype @dur=1.2
twist | Whale laughs back @mood=funny @zoom=1.35
STORY
python3 "$here/make_video.py" stories/demo.txt
ls -lh "$t/videos/demo.mp4" "$t/videos/demo.jpg" "$t/videos/demo.txt"
echo "OK: $t/videos/demo.mp4"
