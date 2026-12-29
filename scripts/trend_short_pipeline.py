#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / ".opencode/skills/make-short-final"
if not (SKILL_DIR / "make_video.py").exists():
    SKILL_DIR = Path.home() / ".config/opencode/skills/make-short-final"

STORIES_DIR = SKILL_DIR / "stories"
VIDEOS_DIR = SKILL_DIR / "videos"
OUT_DIR = REPO_ROOT / "out"


def http_post_json(url: str, headers: dict, payload: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_trending_seeds(niche: str) -> list[str]:
    seeds = []
    for q in (f"{niche} shorts", f"{niche} story", "viral animation shorts"):
        url = f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={urllib.parse.quote(q)}"
        try:
            with urllib.request.urlopen(url, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
                if isinstance(data, list) and len(data) > 1:
                    seeds.extend(data[1][:4])
        except Exception:
            continue
    return list(dict.fromkeys(seeds))[:8]


def generate_story_with_free_llm(niche: str, seeds: list[str]) -> dict:
    prompt = (
        "Create a punchy 4-scene YouTube Short script for make-short-final.\n"
        f"Niche: {niche}\n"
        f"Trend seeds: {', '.join(seeds) if seeds else 'late night mystery, plot twist'}\n"
        "Return ONLY valid JSON:\n"
        '{"slug":"short_snake_case","title":"... #shorts","description":"... #shorts",'
        '"tags":["shorts"],"hero":"bo","key":"dorian","bpm":136,'
        '"lines":["fish | Line 1 @bg=ocean @dur=1.2","shark | Line 2 @mood=spooky @zoom=1.3"]}'
    )

    openrouter_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        try:
            data = http_post_json(
                "https://openrouter.ai/api/v1/chat/completions",
                {
                    "Authorization": f"Bearer {openrouter_key}",
                    "HTTP-Referer": "https://github.com/editzdr99-del/yt-shorts-autopilot",
                },
                {
                    "model": "openrouter/free",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                },
            )
            content = data["choices"][0]["message"]["content"]
            match = re.search(r"\{.*\}", content, re.S)
            if match:
                return json.loads(match.group(0))
        except Exception as e:
            print(f"[WARN] OpenRouter free call failed: {e}", file=sys.stderr)

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            data = http_post_json(url, {}, {"contents": [{"parts": [{"text": prompt}]}]})
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            match = re.search(r"\{.*\}", content, re.S)
            if match:
                return json.loads(match.group(0))
        except Exception as e:
            print(f"[WARN] Gemini fallback failed: {e}", file=sys.stderr)

    stamp = datetime.now(timezone.utc).strftime("%H%M")
    seed_label = seeds[0] if seeds else niche
    return {
        "slug": f"trend_{stamp}",
        "title": f"{seed_label.title()[:75]} #shorts",
        "description": f"{seed_label}. Fast-paced animated short. #shorts #animation",
        "tags": ["shorts", "animation", "trending"],
        "hero": "bo",
        "key": "dorian",
        "bpm": 138,
        "lines": [
            f"fish | Nobody expected {seed_label} @bg=ocean @dur=1.2",
            "shark | Signal spikes at 2 AM @bg=ocean @mood=spooky @bpm=152 @zoom=1.3",
            "bars | Drop hits underwater @bg=neon @mood=hype @dur=1.1",
            "twist | Plot twist: it was live @mood=funny @zoom=1.35",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--niche", default="ocean mystery")
    parser.add_argument("--privacy", default="unlisted", choices=["private", "unlisted", "public"])
    parser.add_argument("--upload", action="store_true")
    args = parser.parse_args()

    STORIES_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    seeds = fetch_trending_seeds(args.niche)
    spec = generate_story_with_free_llm(args.niche, seeds)

    slug = re.sub(r"[^a-z0-9_]+", "_", str(spec.get("slug", "trend_short")).lower()).strip("_") or "trend_short"
    story_path = STORIES_DIR / f"{slug}.txt"
    header = [
        f"hero={spec.get('hero', 'bo')}",
        "music=adaptive",
        f"key={spec.get('key', 'dorian')}",
        f"bpm={int(spec.get('bpm', 136))}",
    ]
    lines = spec.get("lines") or ["fish | Trend alert @bg=ocean @dur=1.3"]
    story_path.write_text("\n".join(header + list(lines)) + "\n", encoding="utf-8")

    subprocess.run(
        [sys.executable, str(SKILL_DIR / "make_video.py"), str(story_path)],
        cwd=str(SKILL_DIR),
        check=True,
    )

    mp4_src = VIDEOS_DIR / f"{slug}.mp4"
    mp4_dst = OUT_DIR / "short.mp4"
    meta_dst = OUT_DIR / "short.json"
    mp4_dst.write_bytes(mp4_src.read_bytes())

    meta = {
        "title": str(spec.get("title", f"{slug} #shorts"))[:100],
        "description": str(spec.get("description", "#shorts")),
        "tags": list(spec.get("tags", ["shorts"]))[:15],
        "privacyStatus": args.privacy,
        "seeds": seeds,
    }
    meta_dst.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("STAGED_VIDEO=", mp4_dst)
    print("STAGED_META=", meta_dst)

    if args.upload:
        subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts/upload_short.py"), str(mp4_dst), str(meta_dst), args.privacy],
            cwd=str(REPO_ROOT),
            check=True,
        )


if __name__ == "__main__":
    main()
