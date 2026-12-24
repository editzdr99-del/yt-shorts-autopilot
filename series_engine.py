import json
import math
import os
import random
import re
import shutil
import subprocess
from pathlib import Path

import pygame
import requests

import arena_mode as am

WIDTH, HEIGHT = am.WIDTH, am.HEIGHT
FPS = am.FPS
DURATION_SEC = am.DURATION_SEC
TOTAL_FRAMES = am.TOTAL_FRAMES
POWERS = am.POWERS
POWER_COLORS = am.POWER_COLORS


def _clean_gemini_url(model: str) -> str:
    return f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def gemini_json(prompt: str, temperature: float = 0.7) -> dict | None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    primary = (os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip()
    if not api_key:
        return None

    candidates = [m for m in [primary, "gemini-2.0-flash", "gemini-1.5-flash"] if m]
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    last_exc = None
    for model in candidates:
        url = _clean_gemini_url(model)
        try:
            resp = requests.post(url, params={"key": api_key}, json=payload, timeout=25)
            if resp.status_code == 404:
                last_exc = Exception(f"404 for {model}")
                continue
            resp.raise_for_status()
            body = resp.json()
            parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            return am.extract_json_object(text)
        except Exception as exc:
            last_exc = exc
            break
    print(f"[warn] gemini_json fallback: {last_exc}")
    return None


def get_ball_sprite(power: str, radius: int) -> pygame.Surface:
    cache_dir = Path("build/sprites")
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw_path = cache_dir / f"ball_{power}.png"

    if not raw_path.exists():
        api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
        prompt = (
            f"2D game orb icon, {power} elemental energy sphere, glowing rim, "
            "clean dark background, centered, no text, high contrast vector"
        )
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}"
        try:
            r = requests.get(
                url,
                params={"width": 256, "height": 256, "nologo": "true"},
                headers=headers,
                timeout=20,
            )
            if r.status_code == 200 and r.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1"):
                raw_path.write_bytes(r.content)
        except Exception as exc:
            print(f"[warn] sprite gen fallback ({power}): {exc}")

    size = max(32, radius * 2)
    if raw_path.exists():
        try:
            img = pygame.image.load(str(raw_path)).convert_alpha()
            img = pygame.transform.smoothscale(img, (size, size))
            mask = pygame.Surface((size, size), pygame.SRCALPHA)
            pygame.draw.circle(mask, (255, 255, 255, 255), (size // 2, size // 2), size // 2)
            out = pygame.Surface((size, size), pygame.SRCALPHA)
            out.blit(img, (0, 0))
            out.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            return out
        except Exception:
            pass

    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    col = POWER_COLORS.get(power, (120, 200, 255))
    pygame.draw.circle(surf, (*col, 255), (size // 2, size // 2), size // 2)
    pygame.draw.circle(surf, (255, 255, 255, 210), (size // 2, size // 2), size // 2, 4)
    return surf


def choose_series(requested_mode: str, state: dict, rng: random.Random) -> str:
    mode = (requested_mode or "auto").strip().lower()
    if mode in {"battle", "arena"}:
        return "arena"
    if mode in {"in_this_world", "world"}:
        return "in_this_world"
    if mode in {"pipeline", "trend"}:
        return "pipeline"

    # Weighted CNS priority: Arena dominates, In This World is secondary, Pipeline fills occasional slots
    episode = int(state.get("episode", 0))
    last_series = state.get("series", "arena")
    if episode % 5 == 3 and last_series != "in_this_world":
        return "in_this_world"
    roll = rng.random()
    if roll < 0.70:
        return "arena"
    if roll < 0.92:
        return "in_this_world"
    return "pipeline"


def run_in_this_world_short(state_path: Path, out_mp4: Path) -> dict:
    frames_dir = Path("build/world_frames")
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    prev_state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    episode = int(prev_state.get("episode", 0)) + 1
    rng = random.Random(episode * 104729 + 7)

    comments = am.fetch_comments(
        os.environ.get("YOUTUBE_API_KEY", "").strip(),
        os.environ.get("CHANNEL_ID", "").strip(),
    )
    fallback_cards = [
        {"title": "Gravity flips every 3s", "rule": "Objects fall sideways", "power": "magnet"},
        {"title": "Comments become laws", "rule": "Top comment warps HP", "power": "ghost"},
        {"title": "One giant orb rules", "rule": "Shrinks the arena twice as fast", "power": "giant"},
        {"title": "Zero friction ice", "rule": "Every bump is a crit", "power": "ice"},
    ]
    ai_data = gemini_json(
        "Create 4 punchy 'In This World' Shorts cards (<=6 words title, <=8 words rule, "
        f"power from {list(POWERS)}). Comments: {json.dumps(comments[:6], ensure_ascii=True)}. "
        'Return JSON: {"cards":[{"title":"...","rule":"...","power":"..."}]}'
    )
    cards = ai_data.get("cards") if isinstance(ai_data, dict) and isinstance(ai_data.get("cards"), list) else fallback_cards
    cards = [c for c in cards if isinstance(c, dict)][:4] or fallback_cards

    pygame.init()
    surface = pygame.Surface((WIDTH, HEIGHT))
    font_h1 = pygame.font.SysFont("dejavusans", 58, bold=True)
    font_h2 = pygame.font.SysFont("dejavusans", 42, bold=True)
    font_body = pygame.font.SysFont("dejavusans", 32, bold=False)

    sprites = {p: get_ball_sprite(p, 120) for p in POWERS}
    hit_times, ko_times = [0.5, 4.8, 9.2, 13.6], [16.5]

    for frame in range(TOTAL_FRAMES):
        t = frame / FPS
        idx = min(len(cards) - 1, int(t / (DURATION_SEC / len(cards))))
        card = cards[idx]
        power = str(card.get("power", "magnet")).lower()
        if power not in POWERS:
            power = rng.choice(POWERS)

        surface.fill((12, 15, 28))
        col = POWER_COLORS.get(power, (120, 200, 255))
        pygame.draw.rect(surface, col, (60, 120, WIDTH - 120, 12), border_radius=6)

        title = font_h1.render(f"IN THIS WORLD #{episode}", True, (250, 252, 255))
        surface.blit(title, title.get_rect(center=(WIDTH // 2, 220)))

        pulse = int(12 * math.sin(t * 6.0))
        sp = pygame.transform.smoothscale(sprites[power], (240 + pulse, 240 + pulse))
        surface.blit(sp, sp.get_rect(center=(WIDTH // 2, 620)))

        card_title = font_h2.render(str(card.get("title", "Wild Rule"))[:34], True, col)
        surface.blit(card_title, card_title.get_rect(center=(WIDTH // 2, 980)))

        rule = font_body.render(str(card.get("rule", "Drop a comment to shape Ep #next"))[:46], True, (215, 225, 245))
        surface.blit(rule, rule.get_rect(center=(WIDTH // 2, 1060)))

        cta = font_h2.render("COMMENT YOUR RULE FOR NEXT EP", True, (255, 220, 90))
        surface.blit(cta, cta.get_rect(center=(WIDTH // 2, 1520)))

        pygame.image.save(surface, str(frames_dir / f"frame_{frame:04d}.png"))

    pygame.quit()

    recent_tracks = list(prev_state.get("recent_tracks", []))
    sfx_wav = Path("build/world_sfx.wav")
    am.build_sfx_track(hit_times, ko_times, sfx_wav)
    track_used = am.mux_video(frames_dir, sfx_wav, out_mp4, recent_tracks, rng)

    champ_name = am.clean_name(str(cards[-1].get("title", "WorldShift")), "WorldShift")
    next_state = {
        "episode": episode,
        "series": "in_this_world",
        "champion": champ_name,
        "power": str(cards[-1].get("power", "magnet")),
        "comments_used": len(comments),
        "music_track": track_used,
        "recent_tracks": (recent_tracks + [track_used])[-8:],
        "recent_hooks": (prev_state.get("recent_hooks", []) + [f"World #{episode}: {champ_name}"])[-12:],
    }
    state_path.write_text(json.dumps(next_state, indent=2) + "\n", encoding="utf-8")
    return next_state


def run_cns_episode(state_path: Path, out_mp4: Path, requested_mode: str = "auto") -> dict:
    prev_state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    rng = random.Random(int(prev_state.get("episode", 0)) * 31 + 17)
    series = choose_series(requested_mode, prev_state, rng)

    if series == "pipeline" and Path("pipeline.py").exists():
        subprocess.run(["python", "-u", "pipeline.py"], check=True)
        ep = int(prev_state.get("episode", 0)) + 1
        updated = {
            **prev_state,
            "episode": ep,
            "series": "pipeline",
            "champion": prev_state.get("champion", "TrendRunner"),
            "power": prev_state.get("power", "fire"),
        }
        state_path.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
        return updated

    if series == "in_this_world":
        return run_in_this_world_short(state_path, out_mp4)

    res = am.run_battle_short(state_path, out_mp4)
    res["series"] = "arena"
    state_path.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    return res
