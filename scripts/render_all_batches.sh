#!/bin/bash
set -e
cd /home/mrrobot/yt-shorts-autopilot

# Render all 30 real batch story files (exclude _temp.txt files)
COUNT=0
for f in $(find stories -name "batch_*.txt" | sort | grep -v "_temp.txt"); do
    base=$(basename "$f" .txt)
    echo "=== Rendering: $base ==="
    python3 .opencode/skills/make-short-final/make_video.py "$f" 2>&1 | tail -3
    COUNT=$((COUNT + 1))
    echo "Waiting 6s before next... ($COUNT/30)"
    sleep 6
done
echo "Done rendering $COUNT videos"
