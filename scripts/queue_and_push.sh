#!/usr/bin/env bash
set -euo pipefail

# usage: ./scripts/queue_and_push.sh <slug> <privacy> <queue|now>
#   slug      - video file stem (e.g. prod_rollback) (no .mp4/.json)
#   privacy   - unlisted|public|private
#   mode      - queue|now (default: queue)

SLUG="${1:?Usage: queue_and_push.sh <slug> <privacy> <queue|now>}"
PRIVACY="${2:-unlisted}"
MODE="${3:-queue}"

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QUEUE_DIR="$REPO_ROOT/videos"
STATE_PATH="$REPO_ROOT/state.json"
QUEUE_NUM_DIR="$REPO_ROOT/queue"

# Validate slug has .mp4 and .json in videos/
MP4="$QUEUE_DIR/${SLUG}.mp4"
JSON="$QUEUE_DIR/${SLUG}.json"

if [[ ! -f "$MP4" || ! -f "$JSON" ]]; then
  echo "ERROR: Missing $MP4 or $JSON"
  exit 1
fi

# Determine next queue number
MAX_NUM=0
if [[ -d "$QUEUE_NUM_DIR" ]]; then
  for f in "$QUEUE_NUM_DIR"/*.mp4; do
    [[ -f "$f" ]] || continue
    num=$(basename "$f" .mp4 | grep -oP '^\d+' || true)
    [[ -z "$num" ]] && continue
    [[ "$num" -gt "$MAX_NUM" ]] && MAX_NUM="$num"
  done
fi
NEXT_NUM=$((MAX_NUM + 1))
NEXT_FILE=$(printf "%03d" "$NEXT_NUM")

# Copy .mp4 and .json to queue/ with next number
cp "$MP4" "$QUEUE_NUM_DIR/${NEXT_FILE}_${SLUG}.mp4"
cp "$JSON" "$QUEUE_NUM_DIR/${NEXT_FILE}_${SLUG}.json"

# Set privacyStatus in the copied .json using a temp python script
PY_SCRIPT=$(cat <<'PYEOF'
import json, sys
path = sys.argv[1]
data = json.load(open(path))
data['privacyStatus'] = sys.argv[2]
json.dump(data, open(path, 'w'), indent=2)
print('Set privacyStatus to', data['privacyStatus'])
PYEOF
)
echo "$PRIVACY" | python3 -c "$PY_SCRIPT" "$QUEUE_NUM_DIR/${NEXT_FILE}_${SLUG}.json"

# Commit only the two files to git
cd "$REPO_ROOT"
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

# Check if files are already tracked/identical, only add if changed
git add -f "$QUEUE_NUM_DIR/${NEXT_FILE}_${SLUG}.mp4" "$QUEUE_NUM_DIR/${NEXT_FILE}_${SLUG}.json"

if git diff --cached --quiet; then
  echo "No changes to commit (files identical to last version)."
else
  git commit -m "Queue next short: ${NEXT_FILE}_${SLUG} (privacy=$PRIVACY)"
  git push

  if [[ "$MODE" == "now" ]]; then
    # Trigger workflow 472755514 with dry_run=false
    gh workflow run 472755514 -R editzdr99-del/yt-shorts-autopilot -f dry_run=false -f privacy="$PRIVACY"
  fi
fi

echo "QUEUE_NEXT=${NEXT_FILE}_${SLUG}"