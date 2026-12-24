import json
import math
import os
import random
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pygame
import requests

import arena_mode as am
import series_engine as se

WIDTH, HEIGHT = am.WIDTH, am.HEIGHT
FPS = am.FPS
DURATION_SEC = am.DURATION_SEC
TOTAL_FRAMES = am.TOTAL_FRAMES
POWERS = am.POWERS
POWER_COLORS = am.POWER_COLORS


def _normalize_series(name: str) -> str:
    s = str(name or "arena").strip().lower()
    if s in {"story", "roblox_story", "block_story", "cartoon", "pipeline"}:
        return "story"
    if s in {"in_this_world", "world"}:
        return "in_this_world"
    return "arena"


def load_adaptive_weights(history_path: Path, mind_path: Path) -> dict:
    base = {"arena": 0.50, "story": 0.35, "in_this_world": 0.15}
    prior = {}
    if mind_path.exists():
        try:
            saved = json.loads(mind_path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                prior = saved
                if isinstance(saved.get("weights"), dict):
                    for k in base:
                        if k in saved["weights"]:
                            base[k] = float(saved["weights"][k])
        except Exception:
            prior = {}

    counts = {"arena": 0, "story": 0, "in_this_world": 0}
    recent_rows = []
    if history_path.exists():
        try:
            hist = json.loads(history_path.read_text(encoding="utf-8"))
            if isinstance(hist, list) and hist:
                recent_rows = hist[-20:]
                for row in recent_rows:
                    counts[_normalize_series(row.get("series", "arena"))] += 1
        except Exception:
            recent_rows = []

    total = sum(counts.values())
    if total > 0:
        # Softmax-like inverse-frequency boost so Arena stays #1 while Block/Roblox Story & World rotate fairly
        raw = {}
        for k, floor in (("arena", 0.42), ("story", 0.25), ("in_this_world", 0.10)):
            share = counts[k] / total
            raw[k] = max(floor, base[k] * (1.18 - 0.55 * share))
    else:
        raw = dict(base)

    s = sum(raw.values()) or 1.0
    weights = {k: round(v / s, 4) for k, v in raw.items()}

    payload = {
        "weights": weights,
        "recent_counts": counts,
        "samples_evaluated": len(recent_rows),
        "last_streak_series": _normalize_series(recent_rows[-1].get("series")) if recent_rows else "none",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "adaptive_mind_v2",
    }
    if prior.get("runs"):
        payload["runs"] = int(prior["runs"])
    mind_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return weights


def fetch_animated_panel(prompt_tag: str, style_prompt: str, size: int = 512) -> pygame.Surface:
    cache_dir = Path("build/sprites")
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in prompt_tag)[:48]
    raw_path = cache_dir / f"panel_{safe}.png"

    if not raw_path.exists():
        api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(style_prompt)}"
        try:
            r = requests.get(
                url,
                params={"width": size, "height": size, "nologo": "true"},
                headers=headers,
                timeout=20,
            )
            if r.status_code == 200 and r.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1"):
                raw_path.write_bytes(r.content)
        except Exception:
            pass

    if raw_path.exists():
        try:
            return pygame.image.load(str(raw_path)).convert_alpha()
        except Exception:
            pass

    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((20, 24, 44, 255))
    pygame.draw.rect(surf, (88, 196, 255, 255), (24, 24, size - 48, size - 48), width=6, border_radius=28)
    pygame.draw.rect(surf, (255, 118, 92, 255), (size // 4, size // 3, size // 2, size // 3), border_radius=18)
    return surf


def generate_story_script(episode: int, comments: list[str]) -> dict:
    fallback = {
        "title": f"Roblox Obby Betrayal #{episode}",
        "theme": "block_roblox_cartoon",
        "beats": [
            {"caption": "Last noob on the glass bridge", "power": "ghost", "fx": "pan_left"},
            {"caption": "Admin flips the gravity switch", "power": "magnet", "fx": "zoom_in"},
            {"caption": "Tiny block dodges the lava wave", "power": "tiny", "fx": "pan_right"},
            {"caption": "Plot twist: the pet was the boss", "power": "sword", "fx": "zoom_pulse"},
        ],
    }
    ai = se.gemini_json(
        "Write a punchy 4-beat YouTube Shorts block/Roblox cartoon story script. "
        f"Episode {episode}. Powers allowed: {list(POWERS)}. Viewer comments: {json.dumps(comments[:5], ensure_ascii=True)}. "
        'Return JSON: {"title":"...","theme":"block_roblox_cartoon","beats":[{"caption":"<=7 words","power":"...","fx":"zoom_in|pan_left|pan_right|zoom_pulse"}]}'
    )
    if not isinstance(ai, dict) or not isinstance(ai.get("beats"), list) or not ai["beats"]:
        return fallback
    beats = [b for b in ai["beats"] if isinstance(b, dict)][:4] or fallback["beats"]
    return {
        "title": am.clean_name(str(ai.get("title", fallback["title"])), fallback["title"])[:48],
        "theme": str(ai.get("theme", "block_roblox_cartoon")),
        "beats": beats,
    }


def run_story_short(state_path: Path, out_mp4: Path, episode_override: int | None = None) -> dict:
    frames_dir = Path("build/story_frames")
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = int(episode_override if episode_override is not None else int(prev.get("episode", 0)) + 1)
    rng = random.Random(ep * 7919 + 13)

    comments = am.fetch_comments(
        os.environ.get("YOUTUBE_API_KEY", "").strip(),
        os.environ.get("CHANNEL_ID", "").strip(),
    )
    script = generate_story_script(ep, comments)
    beats = script["beats"]

    pygame.init()
    surface = pygame.Surface((WIDTH, HEIGHT))
    font_h1 = pygame.font.SysFont("dejavusans", 52, bold=True)
    font_h2 = pygame.font.SysFont("dejavusans", 40, bold=True)
    font_cta = pygame.font.SysFont("dejavusans", 34, bold=True)

    panels = []
    for i, b in enumerate(beats):
        pwr = str(b.get("power", "sword")).lower()
        if pwr not in POWERS:
            pwr = rng.choice(POWERS)
        b["power"] = pwr
        prompt = (
            f"3D block toy cartoon scene, Roblox obby style, {b.get('caption', 'action')}, "
            f"{pwr} aura lighting, crisp edges, no text"
        )
        panels.append(fetch_animated_panel(f"story_{pwr}_{i}", prompt, size=640))

    hit_times = [0.4, 4.6, 9.0, 13.4]
    ko_times = [16.6]

    for frame in range(TOTAL_FRAMES):
        t = frame / FPS
        idx = min(len(beats) - 1, int(t / (DURATION_SEC / len(beats))))
        local_t = (t % (DURATION_SEC / len(beats))) / (DURATION_SEC / len(beats))
        beat = beats[idx]
        pwr = beat["power"]
        col = POWER_COLORS.get(pwr, (120, 210, 255))

        shake = int(10 * math.exp(-local_t * 9.0) * math.sin(frame * 1.9))
        surface.fill((14, 16, 30))

        scale = 1.05 + 0.14 * local_t
        panel = panels[idx]
        sw, sh = int(760 * scale), int(760 * scale)
        anim_img = pygame.transform.smoothscale(panel, (sw, sh))
        fx = str(beat.get("fx", "zoom_in"))
        ox = int((local_t - 0.5) * 90) if fx == "pan_left" else (int((0.5 - local_t) * 90) if fx == "pan_right" else 0)
        oy = int(14 * math.sin(t * 5.0)) if fx == "zoom_pulse" else 0

        rect = anim_img.get_rect(center=(WIDTH // 2 + ox + shake, 780 + oy))
        pygame.draw.rect(surface, col, (90 + shake, 370, WIDTH - 180, 820), border_radius=32)
        clip_rect = pygame.Rect(102 + shake, 382, WIDTH - 204, 796)
        surface.set_clip(clip_rect)
        surface.blit(anim_img, rect)
        surface.set_clip(None)

        hdr = font_h1.render(script["title"][:28], True, (255, 255, 255))
        surface.blit(hdr, hdr.get_rect(center=(WIDTH // 2, 210)))

        cap = font_h2.render(str(beat.get("caption", ""))[:36], True, col)
        surface.blit(cap, cap.get_rect(center=(WIDTH // 2, 1310)))

        cta = font_cta.render("DROP YOUR PLOT TWIST!", True, (255, 224, 96))
        surface.blit(cta, cta.get_rect(center=(WIDTH // 2, 1540)))

        pygame.image.save(surface, str(frames_dir / f"frame_{frame:04d}.png"))

    pygame.quit()

    recent_tracks = list(prev.get("recent_tracks", []))
    sfx_wav = Path("build/story_sfx.wav")
    am.build_sfx_track(hit_times, ko_times, sfx_wav)
    track_used = am.mux_video(frames_dir, sfx_wav, out_mp4, recent_tracks, rng)

    return {
        "episode": ep,
        "series": "story",
        "champion": script["title"],
        "power": beats[-1]["power"],
        "comments_used": len(comments),
        "music_track": track_used,
        "recent_tracks": (recent_tracks + [track_used])[-8:],
    }


def run_dual_cns(state_path: Path, history_path: Path, requested_mode: str = "auto", dual_upload: bool = True) -> list[dict]:
    mind_path = Path("memory/adaptive_mind.json")
    weights = load_adaptive_weights(history_path, mind_path)
    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = int(prev.get("episode", 0)) + 1
    rng = random.Random(ep * 97 + 23)

    mode = (requested_mode or "auto").strip().lower()
    if mode in {"story", "roblox_story", "block_story", "cartoon"}:
        slots = [("story", Path("out/video_1.mp4"))]
    elif mode in {"in_this_world", "world"}:
        slots = [("in_this_world", Path("out/video_1.mp4"))]
    elif mode in {"battle", "arena"}:
        slots = [("arena", Path("out/video_1.mp4"))]
    elif mode == "dual_arena_story" or dual_upload:
        # Always pair Arena + Block/Roblox Story (or In This World occasionally) on dual runs
        second = "in_this_world" if (mode == "auto" and rng.random() < weights["in_this_world"] * 1.1) else "story"
        slots = [("arena", Path("out/video_1.mp4")), (second, Path("out/video_2.mp4"))]
    else:
        slots = [("arena", Path("out/video_1.mp4"))]

    results = []
    for idx, (series_kind, out_mp4) in enumerate(slots):
        sub_state = Path(f"build/state_slot_{idx}.json")
        sub_state.parent.mkdir(parents=True, exist_ok=True)
        seed_state = {**prev, "episode": ep - 1}
        sub_state.write_text(json.dumps(seed_state, indent=2) + "\n", encoding="utf-8")

        if series_kind == "story":
            res = run_story_short(sub_state, out_mp4, episode_override=ep)
        elif series_kind == "in_this_world":
            res = se.run_in_this_world_short(sub_state, out_mp4)
            res["episode"] = ep
        else:
            res = am.run_battle_short(sub_state, out_mp4)
            res["episode"] = ep
            res["series"] = "arena"

        res["slot"] = idx + 1
        res["video_path"] = str(out_mp4)
        res["adaptive_weights"] = weights
        results.append(res)

    primary = results[0]
    mind_data = json.loads(mind_path.read_text(encoding="utf-8")) if mind_path.exists() else {}
    mind_data["runs"] = int(mind_data.get("runs", 0)) + 1
    mind_data["last_batch"] = [r["series"] for r in results]
    mind_path.write_text(json.dumps(mind_data, indent=2) + "\n", encoding="utf-8")

    merged_state = {
        **prev,
        "episode": ep,
        "series": primary["series"],
        "champion": primary["champion"],
        "power": primary["power"],
        "comments_used": max(int(r.get("comments_used", 0)) for r in results),
        "music_track": primary.get("music_track", ""),
        "dual_batch": [
            {
                "slot": r["slot"],
                "series": r["series"],
                "champion": r["champion"],
                "power": r["power"],
                "video_path": r["video_path"],
            }
            for r in results
        ],
        "adaptive_weights": weights,
    }
    state_path.write_text(json.dumps(merged_state, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(results[0]["video_path"], "out/video.mp4")
    return results
