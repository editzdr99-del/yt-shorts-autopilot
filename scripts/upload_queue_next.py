#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
QUEUE_DIR = REPO_ROOT / "queue"
STATE_PATH = REPO_ROOT / "state.json"
UPLOAD_SCRIPT = REPO_ROOT / "scripts/upload_short.py"


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("uploaded_files", {})
                return data
        except Exception:
            pass
    return {"uploaded_files": {}}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--privacy", default="auto", choices=["auto", "private", "unlisted", "public"])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    state = load_state()
    uploaded = state["uploaded_files"]

    candidates = sorted(
        p for p in QUEUE_DIR.iterdir()
        if p.is_file() and p.suffix.lower() == ".mp4" and p.name not in uploaded
    )
    if not candidates:
        print("QUEUE_EMPTY: no pending .mp4 files in queue/")
        return

    video_path = candidates[0]
    meta_path = video_path.with_suffix(".json")
    privacy = "unlisted" if args.privacy == "auto" else args.privacy

    if args.privacy == "auto" and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("privacyStatus") in {"private", "unlisted", "public"}:
                privacy = meta["privacyStatus"]
        except Exception:
            pass

    print(f"NEXT_VIDEO={video_path.name} PRIVACY={privacy}")
    if args.dry_run:
        return

    cmd = [sys.executable, str(UPLOAD_SCRIPT), str(video_path), str(meta_path), privacy]
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=True)
    sys.stdout.write(proc.stdout)
    sys.stderr.write(proc.stderr)

    video_id = ""
    for line in proc.stdout.splitlines():
        if line.startswith("UPLOADED_VIDEO_ID:"):
            video_id = line.split(":", 1)[1].strip()

    uploaded[video_path.name] = {
        "video_id": video_id,
        "privacy": privacy,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    save_state(state)


if __name__ == "__main__":
    main()
