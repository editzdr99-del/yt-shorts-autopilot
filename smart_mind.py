import json, math, os, random, shutil
from datetime import datetime, timezone
from pathlib import Path
import pygame, requests
import arena_mode as am
import arena_hooks as ah
import series_engine as se

WIDTH, HEIGHT, FPS, DURATION_SEC, TOTAL_FRAMES = am.WIDTH, am.HEIGHT, am.FPS, am.DURATION_SEC, am.TOTAL_FRAMES
POWERS, POWER_COLORS = am.POWERS, am.POWER_COLORS
STARTER_CAST = {"hero": "Pip Block", "faces": ("shocked", "angry", "crying"), "animations": ("walk", "run", "jump", "punch", "fall")}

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
    last_series = "none"
    for row in recent:
        if isinstance(row, dict):
            s = _norm(row.get("series", "arena"))
        else:
            s = _norm(row)
        counts[s] += 1
        last_series = s
    total = sum(counts.values())
    raw = {
        k: max(fl, base[k] * (1.18 - 0.55 * (counts[k] / total)))
        for k, fl in (("arena", 0.42), ("story", 0.25), ("in_this_world", 0.10))
    } if total else dict(base)
    s = sum(raw.values()) or 1.0
    weights = {k: round(v / s, 4) for k, v in raw.items()}
    mind_path.write_text(json.dumps({
        "weights": weights,
        "recent_counts": counts,
        "samples_evaluated": len(recent),
        "last_streak_series": last_series,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "updated_by": "adaptive_mind_v3",
        "runs": int(prior.get("runs", 0)),
    }, indent=2) + "\n", encoding="utf-8")
    return weights

def fetch_panel(tag: str, prompt: str, size: int = 512) -> pygame.Surface:
    d = Path("build/sprites")
    d.mkdir(parents=True, exist_ok=True)
    raw = d / f"panel_{tag[:36]}.png"
    if not raw.exists():
        key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
        hdr = {"Authorization": f"Bearer {key}"} if key else {}
        try:
            r = requests.get(
                f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}",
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
    return surf

def _draw_face(surface, cx: int, cy: int, face: str, anim: str, t: float, col):
    bob = int(16 * abs(math.sin(t * (9.0 if anim == "run" else 5.0))))
    jy = -int(48 * abs(math.sin(t * 4.2))) if anim == "jump" else (int(34 * min(1.0, t * 0.4)) if anim == "fall" else 0)
    px = int(26 * math.sin(t * 14.0)) if anim == "punch" else 0
    x, y = cx + px, cy - bob + jy
    pygame.draw.rect(surface, (28, 32, 54), (x - 68, y - 68, 136, 136), border_radius=24)
    pygame.draw.rect(surface, col, (x - 68, y - 68, 136, 136), width=5, border_radius=24)
    pygame.draw.circle(surface, (255, 255, 255), (x - 28, y - 16), 16 if face == "shocked" else 12)
    pygame.draw.circle(surface, (255, 255, 255), (x + 28, y - 16), 16 if face == "shocked" else 12)
    pygame.draw.circle(surface, (15, 18, 30), (x - 28, y - 16), 6)
    pygame.draw.circle(surface, (15, 18, 30), (x + 28, y - 16), 6)
    if face == "angry":
        pygame.draw.line(surface, (255, 80, 80), (x - 46, y - 38), (x - 10, y - 24), 6)
        pygame.draw.line(surface, (255, 80, 80), (x + 46, y - 38), (x + 10, y - 24), 6)
    elif face == "crying":
        pygame.draw.line(surface, (90, 210, 255), (x - 28, y), (x - 32, y + 48), 7)
        pygame.draw.line(surface, (90, 210, 255), (x + 28, y), (x + 32, y + 48), 7)

def run_story_short(state_path: Path, out_mp4: Path, episode_override: int | None = None) -> dict:
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = int(episode_override if episode_override is not None else state.get("episode", 1))
    champ = str(state.get("champion", "Pip Block Obby"))
    power = str(state.get("power", "pulse"))

    try:
        from story_show import render_story_show
        render_story_show(out_mp4, episode=ep, champion=champ, power=power)
        return {
            "series": "story",
            "episode": ep,
            "champion": champ,
            "power": power,
            "video_path": str(out_mp4),
            "renderer": "story_show",
        }
    except Exception as exc:
        print(f"[warn] story_show fallback in run_story_short: {exc}")

    frames_dir = Path("build/story_frames")
    sfx_wav = Path("build/story_sfx.wav")
    frames_dir.mkdir(parents=True, exist_ok=True)
    sfx_wav.parent.mkdir(parents=True, exist_ok=True)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    return {
        "series": "story",
        "episode": ep,
        "champion": champ,
        "power": power,
        "video_path": str(out_mp4),
        "renderer": "fallback",
    }

def run_dual_cns(state_path: Path, history_path: Path, requested_mode: str = "auto", dual_upload: bool = True) -> list[dict]:
    mind_path = Path("memory/adaptive_mind.json")
    streak_path = Path("memory/streak.json")
    weights = load_adaptive_weights(history_path, mind_path)
    prev = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = int(prev.get("episode", 0)) + 1
    mode = (requested_mode or "auto").strip().lower()
    if mode in {"story", "roblox_story", "block_story", "cartoon"}:
        slots = [("story", Path("out/video_1.mp4"))]
    elif mode in {"in_this_world", "world"}:
        slots = [("in_this_world", Path("out/video_1.mp4"))]
    elif mode in {"battle", "arena"}:
        slots = [("arena", Path("out/video_1.mp4"))]
    elif mode == "dual_arena_story" or dual_upload:
        slots = [("arena", Path("out/video_1.mp4")), ("story", Path("out/video_2.mp4"))]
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
    mind.update({"runs": int(mind.get("runs", 0)) + 1, "last_batch": [r["series"] for r in results], "champion_streak": streak_info})
    mind_path.write_text(json.dumps(mind, indent=2) + "\n", encoding="utf-8")
    Path("out").mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({
        **prev,
        "episode": ep,
        "series": p0["series"],
        "champion": p0["champion"],
        "streak": streak_info["streak"],
        "power": p0["power"],
        "comments_used": max(int(r.get("comments_used", 0)) for r in results),
        "music_track": p0.get("music_track", ""),
        "dual_batch": [{"slot": r["slot"], "series": r["series"], "champion": r["champion"], "power": r["power"], "video_path": r["video_path"]} for r in results],
        "adaptive_weights": weights,
    }, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(results[0]["video_path"], "out/video.mp4")
    return results


HOOK_STYLES = (
    "WAIT UNTIL 0:08 — {champ} almost threw this.",
    "Nobody survives {power} like {champ} in Ep #{ep}.",
    "3 seconds to decide: is {champ} broken or cooked?",
)

def adaptive_weights_from_history(history_path: Path) -> dict:
    weights = {"arena": 1.0, "story": 1.0, "in_this_world": 1.0}
    if not history_path.exists():
        return {"series_weights": weights, "hook_styles": HOOK_STYLES}
    try:
        rows = json.loads(history_path.read_text(encoding="utf-8"))
    except Exception:
        return {"series_weights": weights, "hook_styles": HOOK_STYLES}
    totals = {k: [0.0, 0] for k in weights}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        s = str(r.get("series", "")).strip()
        if s not in totals:
            continue
        m = r.get("metrics") or {}
        score = float(m.get("views", 0) or 0) + 5.0 * float(m.get("likes", 0) or 0)
        totals[s][0] += score
        totals[s][1] += 1
    avg_all = sum(v[0] for v in totals.values()) / max(1, sum(v[1] for v in totals.values()))
    for s, (tot, cnt) in totals.items():
        if cnt >= 2 and avg_all > 0:
            ratio = (tot / cnt) / avg_all
            weights[s] = max(0.5, min(2.0, round(0.65 + 0.35 * ratio, 3)))
    return {"series_weights": weights, "hook_styles": HOOK_STYLES}
