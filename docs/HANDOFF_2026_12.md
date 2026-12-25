# YT Shorts Autopilot CNS — Handoff
- Schedule: 3 daily UTC slots (30 6, 30 12, 30 14 UTC) through 2026-12-31
- Uploader: uploadLimitExceeded skips gracefully; empty video_id rows not appended
- Adaptation: refresh_history_metrics(), adaptive_weights_from_history(), build_hook_variants()
- Audio: gTTS is for narration/CI rendering (not required by videos.insert); keep local gTTS in ~/gtts-venv
