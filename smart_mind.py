import json, math, os, random, shutil
from datetime import datetime, timezone
from pathlib import Path
import pygame, requests
import arena_mode as am
import arena_hooks as ah
import series_engine as se

WIDTH, HEIGHT, FPS, DURATION_SEC, TOTAL_FRAMES = am.WIDTH, am.HEIGHT, am.FPS, am.DURATION_SEC, am.TOTAL_FRAMES
POWERS, POWER_COLORS = am.POWERS, am.POWER_COLORS

STARTER_CAST = {
    "hero": "Pip Block",
    "world": "neon_obby",
    "faces": ("shocked", "angry", "crying"),
    "animations": ("walk", "run", "jump", "punch", "fall"),
}

def _norm(name: str) -> str:
    s = str(name or "arena").strip().lower()
    if s in {"story", "roblox_story", "block_story", "cartoon", "pipeline"}:
        return "story"
    return "in_this_world" if s in {"in_this_world", "world"} else "arena"

def load_adaptive_weights(history_path: Path, mind_path: Path) -> dict:
    base = {"arena": 0.50, "story": 0.35, "in_this_world": 0.15}
    prior = json.loads(mind_path.read_text(encoding="utf-8")) if mind_path.exists() else {}
    counts = {"arena": 0, "story": 0, "in_this_world": 0}
    hist = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    recent = hist[-20:] if isinstance(hist, list) else []
    for row in recent:
        counts[_norm(row.get("series", "arena"))] += 1
    total = sum(counts.values())
    raw = {
        k: max(fl, base[k] * (1.18 - 0.55 * (counts[k] / total)))
        for k, fl in (("arena", 0.42), ("story", 0.25), ("in_this_world", 0.10))
    } if total else dict(base)
    s = sum(raw.values()) or 1.0
    weights = {k: round(v / s, 4) for k, v in raw.items()}
    payload = {
        "weights": weights,
        "recent_counts": counts,
        "samples_evaluated": len(recent),
        "last_streak_series": _norm(recent[-1].get("series")) if recent else "none",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "adaptive_mind_v3",
        "runs": int(prior.get("runs", 0)),
    }
    mind_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return weights

def fetch_animated_panel(prompt_tag: str, style_prompt: str, size: int = 512) -> pygame.Surface:
    cache_dir = Path("build/sprites")
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in prompt_tag)[:48]
    raw = cache_dir / f"panel_{safe}.png"
    if not raw.exists():
        key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
        hdr = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            r = requests.get(
                f"https://image.pollinations.ai/prompt/{requests.utils.quote(style_prompt)}",
                params={"width": size, "height": size, "nologo": "true"},
                headers=hdr,
                timeout=20,
            )
            if r.status_code == 200 and r.content[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1"):
                raw.write_bytes(r.content)
        except Exception:
            pass
    if raw.exists():
        try:
            return pygame.image.load(str(raw)).convert_alpha()
        except Exception:
            pass
    surf = pygame.Surface((size, size), pygame.SRCALPHA)
    surf.fill((20, 24, 44, 255))
    pygame.draw.rect(surf, (88, 196, 255, 255), (24, 24, size - 48, size - 48), width=6, border_radius=28)
    pygame.draw.rect(surf, (255, 118, 92, 255), (size // 4, size // 3, size // 2, size // 3), border_radius=18)
    return surf

def _draw_character_face(surface, cx: int, cy: int, face: str, anim: str, t: float, col):
    bob = int(16 * abs(math.sin(t * (9.0 if anim == "run" else 5.0))))
    jump_y = -int(48 * abs(math.sin(t * 4.2))) if anim == "jump" else (int(34 * min(1.0, t * 0.4)) if anim == "fall" else 0)
    punch_x = int(26 * math.sin(t * 14.0)) if anim == "punch" else 0
    x, y = cx + punch_x, cy - bob + jump_y

    pygame.draw.rect(surface, (28, 32, 54), (x - 68, y - 68, 136, 136), border_radius=24)
    pygame.draw.rect(surface, col, (x - 68, y - 68, 136, 136), width=5, border_radius=24)

    # Eyes
    pygame.draw.circle(surface, (255, 255, 255), (x - 28, y - 16), 16 if face == "shocked" else 12)
    pygame.draw.circle(surface, (255, 255, 255), (x + 28, y - 16), 16 if face == "shocked" else 12)
    pygame.draw.circle(surface, (15, 18, 30), (x - 28, y - 16), 6)
    pygame.draw.circle(surface, (15, 18, 30), (x + 28, y - 16), 6)

    if face == "angry":
        pygame.draw.line(surface, (255, 80, 80), (x - 46, y - 38), (x - 10, y - 24), 6)
        pygame.draw.line(surface, (255, 80, 80), (x + 46, y - 38), (x + 10, y - 24), 6)
        pygame.draw.rect(surface, (255, 110, 110), (x - 24, y + 22, 48, 12), border_radius=5)
    elif face == "crying":
        pygame.draw.line(surface, (90, 210, 255), (x - 28, y), (x - 32, y + 48), 7)
        pygame.draw.line(surface, (90, 210, 255), (x + 28, y), (x + 32, y + 48), 7)
        pygame.draw.arc(surface, (255, 255, 255), (x - 26, y + 18, 52, 30), math.pi, 2 * math.pi, 5)
    else:
        pygame.draw.circle(surface, (255, 224, 96), (x, y + 28), 16)

def generate_story_script(episode: int, comments: list[str]) -> dict:
    fallback = {
        "title": f"{STARTER_CAST['hero']} Obby #{episode}",
        "beats": [
            {"caption": "Walks the neon obby tiles", "power": "ghost", "face": "shocked", "anim": "walk", "fx": "pan_left"},
            {"caption": "Rivals rush behind him", "power": "magnet", "face": "angry", "anim": "run", "fx": "zoom_in"},
            {"caption": "Leaps the magma gap", "power": "tiny", "face": "shocked", "anim": "jump", "fx": "pan_right"},
            {"caption": "Crying KO at the finish", "power": "sword", "face": "crying", "anim": "fall", "fx": "zoom_pulse"},
        ],
    }
    ai = se.gemini_json(
        f"4-beat obby cartoon Short ep {episode} featuring hero {STARTER_CAST['hero']}. "
        f"Faces: {list(STARTER_CAST['faces'])}. Anims: {list(STARTER_CAST['animations'])}. Powers: {list(POWERS)}. "
        f"Comments: {comments[:4]}. "
        "JSON: {\"title\":\"...\",\"beats\":[{\"caption\":\"<=6 words\",\"power\":\"...\",\"face\":\"...\",\"anim\":\"...\",\"fx\":\"zoom_in|pan_left|pan_right|zoom_pulse\"}]}"
    )
    if isinstance(ai, dict) and isinstance(ai.get("beats"), list) and ai["beats"]:
        return {
            "title": am.clean_name(str(ai.get("title", fallback["title"])), fallback["title"])[:48],
            "beats": [b for b in ai["beats"] if isinstance(b, dict)][:4] or fallback["beats"],
        }
    return fallback

def run_story_short(state_path: Path, out_mp4: Path, episode_override: int | None = None) -> dict:
    frames_dir = Path("build/story_frames")
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)
    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = int(episode_override if episode_override is not None else int(prev.get("episode", 0)) + 1)
    rng = random.Random(ep * 7919 + 13)
    streak_info = ah.load_streak(Path("memory/streak.json"))
    comments = am.fetch_comments(os.environ.get("YOUTUBE_API_KEY", "").strip(), os.environ.get("CHANNEL_ID", "").strip())
    script = generate_story_script(ep, comments)
    beats = script["beats"]
    pygame.init()
    surface = pygame.Surface((WIDTH, HEIGHT))
    f1 = pygame.font.SysFont("dejavusans", 50, bold=True)
    f2 = pygame.font.SysFont("dejavusans", 40, bold=True)
    f3 = pygame.font.SysFont("dejavusans", 34, bold=True)
    panels = [
        fetch_animated_panel(f"obby_{b.get('power','sword')}_{i}", f"original 3D block character in neon obby obstacle course, {b.get('caption','')}, no text", 640)
        for i, b in enumerate(beats)
    ]
    pwr = "sword"
    for frame in range(TOTAL_FRAMES):
        t = frame / FPS
        seg = DURATION_SEC / len(beats)
        idx = min(len(beats) - 1, int(t / seg))
        lt = (t % seg) / seg
        beat = beats[idx]
        pwr = beat.get("power") if beat.get("power") in POWERS else rng.choice(POWERS)
        face = beat.get("face") if beat.get("face") in STARTER_CAST["faces"] else STARTER_CAST["faces"][idx % 3]
        anim = beat.get("anim") if beat.get("anim") in STARTER_CAST["animations"] else STARTER_CAST["animations"][idx % 5]
        col = POWER_COLORS.get(pwr, (120, 210, 255))
        shake = int(10 * math.exp(-lt * 9.0) * math.sin(frame * 1.9))
        surface.fill((14, 16, 30))
        img = pygame.transform.smoothscale(panels[idx], (int(760 * (1.05 + 0.14 * lt)), int(760 * (1.05 + 0.14 * lt))))
        fx = beat.get("fx", "zoom_in")
        ox = int((lt - 0.5) * 90) if fx == "pan_left" else (int((0.5 - lt) * 90) if fx == "pan_right" else 0)
        oy = int(14 * math.sin(t * 5.0)) if fx == "zoom_pulse" else 0
        pygame.draw.rect(surface, col, (90 + shake, 370, WIDTH - 180, 820), border_radius=32)
        surface.set_clip(pygame.Rect(102 + shake, 382, WIDTH - 204, 796))
        surface.blit(img, img.get_rect(center=(WIDTH // 2 + ox + shake, 780 + oy)))
        surface.set_clip(None)
        _draw_character_face(surface, WIDTH // 2 + shake, 1030, face, anim, t, col)
        for txt, y, fnt, c in [
            (script["title"][:28], 210, f1, (255, 255, 255)),
            (str(beat.get("caption", ""))[:36], 1310, f2, col),
            ("COMMENT NEXT OBBY TWIST!", 1540, f3, (255, 224, 96)),
        ]:
            surf = fnt.render(txt, True, c)
            surface.blit(surf, surf.get_rect(center=(WIDTH // 2, y)))
        ah.render_countdown_overlay(surface, t, streak_info["champion"] or STARTER_CAST["hero"], streak_info["streak"])
        pygame.image.save(surface, str(frames_dir / f"frame_{frame:04d}.png"))
    pygame.quit()
    ah.apply_slowmo_finish(frames_dir, slowmo_sec=1.6, fps=FPS)
    recent_tracks = list(prev.get("recent_tracks", []))
    sfx_wav = Path("build/story_sfx.wav")
    am.build_sfx_track([0.4, 4.6, 9.0, 13.4], [16.6], sfx_wav)
    track_used = am.mux_video(frames_dir, sfx_wav, out_mp4, recent_tracks, rng)
    return {
        "episode": ep,
        "series": "story",
        "champion": script["title"],
        "power": pwr,
        "comments_used": len(comments),
        "music_track": track_used,
        "recent_tracks": (recent_tracks + [track_used])[-8:],
    }

def run_dual_cns(state_path: Path, history_path: Path, requested_mode: str = "auto", dual_upload: bool = True) -> list[dict]:
    mind_path = Path("memory/adaptive_mind.json")
    streak_path = Path("memory/streak.json")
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
        second = "in_this_world" if (mode == "auto" and rng.random() < weights["in_this_world"] * 1.1) else "story"
        slots = [("arena", Path("out/video_1.mp4")), (second, Path("out/video_2.mp4"))]
    else:
        slots = [("arena", Path("out/video_1.mp4"))]
    results = []
    for idx, (kind, out_mp4) in enumerate(slots):
        sub = Path(f"build/state_slot_{idx}.json")
        sub.parent.mkdir(parents=True, exist_ok=True)
        sub.write_text(json.dumps({**prev, "episode": ep - 1}, indent=2) + "\n", encoding="utf-8")
        if kind == "story":
            res = run_story_short(sub, out_mp4, episode_override=ep)
        elif kind == "in_this_world":
            res = se.run_in_this_world_short(sub, out_mp4)
            res["episode"] = ep
        else:
            res = am.run_battle_short(sub, out_mp4)
            res.update({"episode": ep, "series": "arena"})
        res.update({"slot": idx + 1, "video_path": str(out_mp4), "adaptive_weights": weights})
        results.append(res)
    p0 = results[0]
    streak_info = ah.update_streak(streak_path, str(p0.get("champion", "Champion")))
    mind = json.loads(mind_path.read_text(encoding="utf-8")) if mind_path.exists() else {}
    mind["runs"] = int(mind.get("runs", 0)) + 1
    mind["last_batch"] = [r["series"] for r in results]
    mind["champion_streak"] = streak_info
    mind_path.write_text(json.dumps(mind, indent=2) + "\n", encoding="utf-8")
    state_path.write_text(json.dumps({
        **prev,
        "episode": ep,
        "series": p0["series"],
        "champion": p0["champion"],
        "streak": streak_info["streak"],
        "power": p0["power"],
        "comments_used": max(int(r.get("comments_used", 0)) for r in results),
        "music_track": p0.get("music_track", ""),
        "dual_batch": [
            {"slot": r["slot"], "series": r["series"], "champion": r["champion"], "power": r["power"], "video_path": r["video_path"]}
            for r in results
        ],
        "adaptive_weights": weights,
    }, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(results[0]["video_path"], "out/video.mp4")
    return results
