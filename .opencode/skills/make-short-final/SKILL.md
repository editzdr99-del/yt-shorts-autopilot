---
name: make-short-final
description: Final adaptive vertical Short generator for OpenCode/Claude. Keeps original blocky-story authenticity while adapting music, BPM, zooms, pacing, life, colors, and emotion per scene.
---

# Make Short Final

1. Create a lowercase slug (e.g., `midnight_reef`) and write `stories/<slug>.txt`.
2. Optional header defaults (no hard line/word limits):
   - `hero=max|mia|bo|<custom>`, `bg=night|ocean|neon|forest|space|town|school|bedroom`
   - `mood=funny|spooky|hype|chill`, `music=adaptive|synthwave|lofi|chiptune|tension|ambient|off`
   - `key=minor|dorian|lydian`, `bpm=132`, `speed=fast|normal|slow|<sec>`, `size=720x1280`, `fps=30`, `part=1`
3. Story lines: `action | caption` plus optional per-scene tags:
   - `@dur=1.4`, `@bpm=150`, `@mood=spooky`, `@zoom=1.25`, `@shake=1.4`, `@scale=1.2`, `@pos=left|center|right`, `@bg=ocean`, `@accent=#38bdf8`
   - Actions: `happy`, `flat`, `shock`, `run`, `huss`, `moon`, `ghost`, `twist`, `fish`, `shark`, `whale`, `bird`, `crab`, `cat`, `owl`, `burst`, `wave`, `prism`, `bars`.
4. Render: `python3 <skill_dir>/make_video.py stories/<slug>.txt`
5. Narration: if `stories/<slug>.mp3` exists, mix with automatic music ducking.
6. Batch: `bash <skill_dir>/make_all.sh` (skips already-rendered `videos/<slug>.mp4`).
7. Output `.mp4`, `.jpg`, and `.txt` title/description. Never claim you watched the video; never enable push/cron auto-uploads unless explicitly asked.
