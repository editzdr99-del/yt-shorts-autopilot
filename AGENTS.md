# yt-shorts-autopilot

## Auto-Upload Workflow

After rendering a short with `make-short-final` and verifying its duration via `ffprobe` (10.0-14.5s), queue it for upload by running:

```bash
./scripts/queue_and_push.sh <slug> <privacy> queue
```

This will:
1. Copy the `.mp4` and `.json` from `videos/` to `queue/` with the next sequential number (e.g., `006_sonar_echo`).
2. Set `privacyStatus` in the copied `.json` file.
3. Commit only those two files to git with message `Queue next short: 006_sonar_echo (privacy=unlisted)`.
4. Push to remote.

To trigger immediate upload (run the workflow once), use:

```bash
./scripts/queue_and_push.sh <slug> <privacy> now
```

This commits the files and triggers GitHub Actions workflow ID 472755514 (`peak-shorts-autopilot`) with `dry_run=false`.

**Never** ask for or store YouTube OAuth secrets locally. The workflow uses `secrets.YOUTUBE_CLIENT_ID`, `secrets.YOUTUBE_CLIENT_SECRET`, and `secrets.YOUTUBE_REFRESH_TOKEN` from the GitHub repository settings.

Example:
```bash
./scripts/queue_and_push.sh horror_night unlisted queue
```