#!/usr/bin/env python3
import asyncio
import edge_tts
import re
import time
from pathlib import Path

stories_dir = Path("stories")
voice_name = 'en-US-ChristopherNeural'

count = 0
for f in sorted(stories_dir.glob("batch_*.txt")):
    if "_temp" in f.name:
        continue
    voice_path = f.with_suffix('.mp3')
    if voice_path.is_file() and voice_path.stat().st_size > 1000:
        print(f"SKIP (exists): {f.name}")
        count += 1
        continue
    # Parse captions
    lines = f.read_text(encoding='utf-8-sig').splitlines()
    captions = []
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if "|" in s:
            act, cap_raw = s.split("|", 1)
            captions.append(cap_raw.strip())
    full_text = '. '.join(captions) + '.'
    print(f"Generating TTS: {f.name} (voice={voice_name})")
    for attempt in range(15):
        try:
            async def gen():
                c = edge_tts.Communicate(full_text, voice_name)
                await c.save(str(voice_path))
            asyncio.run(gen())
            if voice_path.is_file() and voice_path.stat().st_size > 1000:
                print(f"  OK ({voice_path.stat().st_size} bytes)")
                count += 1
                break
        except Exception as e:
            print(f"  Attempt {attempt+1} failed: {e}")
            if attempt < 14:
                time.sleep(15 * (attempt + 1))
    time.sleep(8)  # delay between files to avoid rate limiting

print(f"Done: {count} files")
