#!/usr/bin/env python3
import json, re
from pathlib import Path

REPO_ROOT = Path.cwd()
VIDEOS_DIR = REPO_ROOT / "videos"
STORIES_DIR = REPO_ROOT / "stories"

def slug_to_title(slug):
    parts = slug.split("_", 1)
    if len(parts) > 1:
        name = parts[1]
    else:
        name = slug
    return name.replace("_", " ").title()

def parse_story(story_path):
    lines = story_path.read_text(encoding="utf-8-sig").splitlines()
    opt = {}
    captions = []
    for raw in lines:
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if "|" in s:
            act, cap_raw = s.split("|", 1)
            # Strip @tags so they don't appear in metadata
            captions.append(re.sub(r"\s*@\S+(?:\s|$)", "", cap_raw.strip()).strip())
        elif "=" in s:
            k, v = s.split("=", 1)
            opt[k.strip().lower()] = v.strip()
    title = slug_to_title(story_path.stem)
    description = ". ".join(captions)
    if not description.endswith("."):
        description += "."
    tags = ["shorts", opt.get("mood", "funny"), opt.get("bg", "night"), opt.get("hero", "max")]
    return {
        "title": title,
        "description": description,
        "tags": tags[:15],
        "categoryId": "24",
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
    }

count = 0
for f in sorted(STORIES_DIR.glob("batch_*.txt")):
    if "_temp" in f.name:
        continue
    meta = parse_story(f)
    json_path = VIDEOS_DIR / f"{f.stem}.json"
    json_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote: {json_path.name} title='{meta['title']}'")
    count += 1

print(f"Done: {count} JSON files")
