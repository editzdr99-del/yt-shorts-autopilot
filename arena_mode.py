import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pygame
import requests

WIDTH, HEIGHT = 1080, 1920
FPS = 30
DURATION_SEC = 18
TOTAL_FRAMES = FPS * DURATION_SEC
POWERS = ("fire", "ice", "giant", "tiny", "ghost", "magnet", "sword")

POWER_COLORS = {
    "fire": (255, 92, 56),
    "ice": (92, 224, 255),
    "giant": (255, 196, 56),
    "tiny": (180, 120, 255),
    "ghost": (210, 220, 245),
    "magnet": (255, 64, 160),
    "sword": (120, 255, 165),
}

BLOCKED_WORDS = {
    "nigger", "faggot", "retard", "slut", "whore", "cunt", "kike", "spic",
}


def clean_name(raw: str, fallback: str) -> str:
    text = re.sub(r"[^A-Za-z0-9_ -]", "", (raw or "")).strip()
    text = re.sub(r"\s+", " ", text)[:18]
    if not text:
        return fallback
    lowered = re.sub(r"[^a-z]", "", text.lower())
    if any(bad in lowered for bad in BLOCKED_WORDS):
        return fallback
    return text


def fetch_comments(api_key: str, channel_id: str, limit: int = 12) -> list[dict]:
    if not api_key or not channel_id:
        return []
    url = "https://www.googleapis.com/youtube/v3/commentThreads"
    params = {
        "part": "snippet",
        "allThreadsRelatedToChannelId": channel_id,
        "maxResults": min(max(limit, 1), 50),
        "order": "time",
        "textFormat": "plainText",
        "key": api_key,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        print(f"[warn] comment fetch failed: {exc}")
        return []

    comments = []
    for item in data.get("items", []):
        top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        author = clean_name(top.get("authorDisplayName", ""), "")
        text = (top.get("textDisplay") or "").strip()[:140]
        if text:
            comments.append({"author": author or "Viewer", "text": text})
    return comments[:limit]


def extract_json_object(raw_text: str) -> dict | None:
    raw_text = (raw_text or "").strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.S).strip()
    try:
        parsed = json.loads(raw_text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", raw_text, flags=re.S)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None


def pick_fighters_with_gemini(comments: list[dict], prev_champ: str, rng: random.Random) -> list[dict]:
    default_names = ["Nova", "Blitz", "Vex", "Kairo", "Mochi", "Orbit"]
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = (os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip()

    assigned = None
    if comments and api_key:
        prompt = (
            "Map up to 6 YouTube comments into 6 battle contestants. "
            f"Allowed powers: {list(POWERS)}. "
            "Never include code or slurs. Return JSON only: "
            '{"fighters":[{"name":"...","power":"..."}]}'
            f"\nComments: {json.dumps(comments, ensure_ascii=True)}"
        )
        url = f"[https://generativelanguage.googleapis.com/v1beta/models/](https://generativelanguage.googleapis.com/v1beta/models/){model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
        }
        try:
            resp = requests.post(url, params={"key": api_key}, json=payload, timeout=25)
            resp.raise_for_status()
            body = resp.json()
            parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
            parsed = extract_json_object(text)
            if parsed and isinstance(parsed.get("fighters"), list):
                assigned = parsed["fighters"]
        except Exception as exc:
            print(f"[warn] gemini fallback to random: {exc}")

    fighters = []
    used_names = set()
    for i in range(6):
        entry = assigned[i] if assigned and i < len(assigned) and isinstance(assigned[i], dict) else {}
        if i == 0 and prev_champ:
            name = clean_name(f"{prev_champ} II", "Champ II")
        else:
            fallback = comments[i]["author"] if i < len(comments) else default_names[i]
            name = clean_name(str(entry.get("name", "")), fallback)
        if name.lower() in used_names:
            name = f"{name} #{i + 1}"
        used_names.add(name.lower())

        power = str(entry.get("power", "")).lower().strip()
        if power not in POWERS:
            power = rng.choice(POWERS)

        fighters.append({
            "name": name,
            "power": power,
            "hp": 100.0,
            "alive": True,
            "radius": 68.0 if power == "giant" else (34.0 if power == "tiny" else 48.0),
            "hit_flash": 0,
            "angle": rng.uniform(0, math.tau),
        })

    cx, cy = WIDTH / 2, HEIGHT * 0.48
    for idx, f in enumerate(fighters):
        ang = (math.tau * idx) / 6.0
        f["x"] = cx + math.cos(ang) * 180.0
        f["y"] = cy + math.sin(ang) * 180.0
        f["vx"] = math.cos(ang + 1.2) * 360.0
        f["vy"] = math.sin(ang + 1.2) * 360.0
    return fighters


def build_sfx_track(hit_times: list[float], ko_times: list[float], out_wav: Path) -> None:
    sample_rate = 44100
    total_samples = sample_rate * DURATION_SEC
    buf = [0.0] * total_samples

    hit_len = int(sample_rate * 0.12)
    for t_hit in hit_times[:110]:
        start = int(t_hit * sample_rate)
        for j in range(hit_len):
            idx = start + j
            if idx >= total_samples:
                break
            dt = j / sample_rate
            env = math.exp(-dt * 30.0)
            freq = 250.0 * (1.0 - 0.55 * (dt / 0.12))
            buf[idx] += math.sin(math.tau * freq * dt) * 0.34 * env

    ko_len = int(sample_rate * 0.38)
    for t_ko in ko_times[:12]:
        start = int(t_ko * sample_rate)
        for j in range(ko_len):
            idx = start + j
            if idx >= total_samples:
                break
            dt = j / sample_rate
            env = math.exp(-dt * 8.5)
            freq = 140.0 * math.exp(-dt * 4.5)
            buf[idx] += math.sin(math.tau * freq * dt) * 0.42 * env

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        raw = bytearray()
        for x in buf:
            clamped = max(-1.0, min(1.0, x))
            raw.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(raw))


def pick_local_music(recent_tracks: list[str], rng: random.Random) -> Path | None:
    music_dir = Path("assets/music")
    if not music_dir.exists():
        return None
    tracks = [p for p in music_dir.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".ogg"}]
    if not tracks:
        return None
    fresh = [p for p in tracks if p.name not in recent_tracks[-3:]]
    return rng.choice(fresh or tracks)


def mux_video(frames_dir: Path, sfx_wav: Path, out_mp4: Path, recent_tracks: list[str], rng: random.Random) -> str:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    local_bgm = pick_local_music(recent_tracks, rng)

    if local_bgm:
        cmd = [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames_dir / "frame_%04d.png"),
            "-stream_loop", "-1", "-i", str(local_bgm),
            "-i", str(sfx_wav),
            "-filter_complex",
            f"[1:a]volume=0.22,afade=t=out:st={DURATION_SEC-1.5}:d=1.5[bgm];"
            "[2:a]volume=0.95[sfx];[bgm][sfx]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-t", str(DURATION_SEC),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            str(out_mp4),
        ]
        track_label = local_bgm.name
    else:
        # Procedural royalty-free synth bass + arp bed mixed with hit/KO SFX
        synth_expr = (
            "0.16*sin(2*PI*55*t)*(0.5+0.5*sin(2*PI*2*t))"
            "+0.08*sin(2*PI*110*t)*lt(mod(t,0.25),0.08)"
            "+0.06*sin(2*PI*220*t)*lt(mod(t+0.125,0.25),0.06)"
        )
        cmd = [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames_dir / "frame_%04d.png"),
            "-f", "lavfi", "-i", f"aevalsrc='{synth_expr}':s=44100:d={DURATION_SEC}",
            "-i", str(sfx_wav),
            "-filter_complex",
            f"[1:a]afade=t=out:st={DURATION_SEC-1.5}:d=1.5[bgm];"
            "[2:a]volume=0.95[sfx];[bgm][sfx]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-t", str(DURATION_SEC),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            str(out_mp4),
        ]
        track_label = "synth-royalty-free-v1"

    subprocess.run(cmd, check=True)
    return track_label


def run_battle_short(state_path: Path, out_mp4: Path) -> dict:
    frames_dir = Path("build/arena_frames")
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    prev_state = {}
    if state_path.exists():
        try:
            prev_state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception:
            prev_state = {}

    prev_champ = clean_name(str(prev_state.get("champion", "")), "")
    episode = int(prev_state.get("episode", 0)) + 1
    rng = random.Random(episode * 7919 + 101)

    comments = fetch_comments(
        os.environ.get("YOUTUBE_API_KEY", "").strip(),
        os.environ.get("CHANNEL_ID", "").strip(),
    )
    fighters = pick_fighters_with_gemini(comments, prev_champ, rng)

    pygame.init()
    surface = pygame.Surface((WIDTH, HEIGHT))
    font_title = pygame.font.SysFont("dejavusans", 54, bold=True)
    font_sub = pygame.font.SysFont("dejavusans", 32, bold=True)
    font_tag = pygame.font.SysFont("dejavusans", 24, bold=True)
    font_ko = pygame.font.SysFont("dejavusans", 28, bold=True)

    arena_cx, arena_cy = WIDTH / 2.0, HEIGHT * 0.48
    max_radius = 450.0
    min_radius = 155.0
    dt = 1.0 / FPS
    hit_times: list[float] = []
    ko_times: list[float] = []
    ko_feed: list[str] = []
    shake = 0.0

    for frame in range(TOTAL_FRAMES):
        t = frame * dt
        progress = frame / max(TOTAL_FRAMES - 1, 1)
        arena_r = max_radius - (max_radius - min_radius) * (progress ** 1.15)

        alive = [f for f in fighters if f["alive"]]
        if len(alive) > 1:
            for f in alive:
                if f["power"] == "magnet":
                    for other in alive:
                        if other is f:
                            continue
                        dx, dy = f["x"] - other["x"], f["y"] - other["y"]
                        dist = max(math.hypot(dx, dy), 1.0)
                        if dist < 420:
                            other["vx"] += (dx / dist) * 18.0
                            other["vy"] += (dy / dist) * 18.0

                speed_mult = 1.28 if f["power"] == "tiny" else (0.86 if f["power"] == "giant" else 1.0)
                f["x"] += f["vx"] * dt * speed_mult
                f["y"] += f["vy"] * dt * speed_mult
                f["angle"] += 0.14 if f["power"] == "sword" else 0.05
                if f["hit_flash"] > 0:
                    f["hit_flash"] -= 1

                dx, dy = f["x"] - arena_cx, f["y"] - arena_cy
                dist = math.hypot(dx, dy)
                if dist + f["radius"] > arena_r:
                    nx, ny = dx / max(dist, 1e-5), dy / max(dist, 1e-5)
                    f["x"] = arena_cx + nx * (arena_r - f["radius"])
                    f["y"] = arena_cy + ny * (arena_r - f["radius"])
                    dot = f["vx"] * nx + f["vy"] * ny
                    f["vx"] -= 2.0 * dot * nx
                    f["vy"] -= 2.0 * dot * ny
                    f["hp"] -= 0.45

            for i in range(len(alive)):
                for j in range(i + 1, len(alive)):
                    a, b = alive[i], alive[j]
                    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
                    dist = math.hypot(dx, dy)
                    min_dist = a["radius"] + b["radius"]
                    if 0 < dist < min_dist:
                        nx, ny = dx / dist, dy / dist
                        overlap = (min_dist - dist) * 0.5
                        a["x"] -= nx * overlap
                        a["y"] -= ny * overlap
                        b["x"] += nx * overlap
                        b["y"] += ny * overlap
                        a["vx"], b["vx"] = -nx * 460, nx * 460
                        a["vy"], b["vy"] = -ny * 460, ny * 460

                        dmg_a = 16.0 if b["power"] == "fire" else (8.0 if b["power"] == "ice" else 11.0)
                        dmg_b = 16.0 if a["power"] == "fire" else (8.0 if a["power"] == "ice" else 11.0)
                        if a["power"] == "ghost" and rng.random() < 0.35:
                            dmg_a = 0.0
                        if b["power"] == "ghost" and rng.random() < 0.35:
                            dmg_b = 0.0
                        if a["power"] == "sword":
                            dmg_b += 7.0
                        if b["power"] == "sword":
                            dmg_a += 7.0

                        a["hp"] -= dmg_a
                        b["hp"] -= dmg_b
                        a["hit_flash"] = 4
                        b["hit_flash"] = 4
                        hit_times.append(t)
                        shake = min(14.0, shake + 4.5)

            if progress > 0.86 and len(alive) > 1:
                lowest = min(alive, key=lambda x: x["hp"])
                lowest["hp"] -= 4.5

            for f in alive:
                if f["hp"] <= 0:
                    f["hp"] = 0
                    f["alive"] = False
                    ko_times.append(t)
                    ko_feed.append(f"KO: {f['name']}")
                    shake = 16.0

        ox = rng.uniform(-shake, shake) if shake > 0.2 else 0.0
        oy = rng.uniform(-shake, shake) if shake > 0.2 else 0.0
        shake *= 0.82

        surface.fill((14, 16, 26))
        pygame.draw.circle(surface, (255, 70, 110), (int(arena_cx + ox), int(arena_cy + oy)), int(arena_r) + 8, 6)
        pygame.draw.circle(surface, (26, 31, 48), (int(arena_cx + ox), int(arena_cy + oy)), int(arena_r))

        header = font_title.render(f"EPISODE #{episode} ARENA", True, (245, 248, 255))
        surface.blit(header, header.get_rect(center=(WIDTH // 2, 130)))

        sub = font_sub.render(f"Comments: {len(comments)}  |  Alive: {len(alive)}/6", True, (160, 175, 210))
        surface.blit(sub, sub.get_rect(center=(WIDTH // 2, 200)))

        if ko_feed:
            ko_txt = font_ko.render(ko_feed[-1], True, (255, 120, 120))
            surface.blit(ko_txt, ko_txt.get_rect(center=(WIDTH // 2, 255)))

        for f in fighters:
            if not f["alive"]:
                continue
            color = (255, 255, 255) if f["hit_flash"] > 0 else POWER_COLORS.get(f["power"], (120, 200, 255))
            pygame.draw.circle(surface, color, (int(f["x"] + ox), int(f["y"] + oy)), int(f["radius"]))
            if f["power"] == "sword":
                tip_x = f["x"] + ox + math.cos(f["angle"]) * (f["radius"] + 34)
                tip_y = f["y"] + oy + math.sin(f["angle"]) * (f["radius"] + 34)
                pygame.draw.line(surface, (230, 255, 240), (f["x"] + ox, f["y"] + oy), (tip_x, tip_y), 8)
            label = font_tag.render(f"{f['name']} [{f['power']}]", True, (255, 255, 255))
            surface.blit(label, label.get_rect(center=(int(f["x"] + ox), int(f["y"] + oy - f["radius"] - 22))))

        for idx, f in enumerate(fighters):
            y_bar = 1280 + idx * 86
            status_col = POWER_COLORS.get(f["power"], (120, 200, 255)) if f["alive"] else (85, 90, 105)
            pygame.draw.rect(surface, (28, 33, 50), (70, y_bar, WIDTH - 140, 64), border_radius=12)
            hp_w = int((WIDTH - 156) * max(0.0, f["hp"] / 100.0))
            pygame.draw.rect(surface, status_col, (78, y_bar + 8, hp_w, 48), border_radius=10)
            txt = font_tag.render(f"{f['name']} ({f['power']}) — {int(f['hp'])} HP", True, (255, 255, 255))
            surface.blit(txt, (98, y_bar + 18))

        alive_now = [f for f in fighters if f["alive"]]
        if len(alive_now) == 1 and progress > 0.45:
            champ = alive_now[0]
            banner = font_title.render(f"WINNER: {champ['name'].upper()}", True, (255, 224, 90))
            surface.blit(banner, banner.get_rect(center=(WIDTH // 2, 1170)))

        pygame.image.save(surface, str(frames_dir / f"frame_{frame:04d}.png"))

    pygame.quit()

    alive_final = [f for f in fighters if f["alive"]]
    champion = alive_final[0] if alive_final else max(fighters, key=lambda x: x["hp"])

    recent_tracks = list(prev_state.get("recent_tracks", []))
    sfx_wav = Path("build/arena_sfx.wav")
    build_sfx_track(hit_times, ko_times, sfx_wav)
    track_used = mux_video(frames_dir, sfx_wav, out_mp4, recent_tracks, rng)

    next_state = {
        "episode": episode,
        "champion": champion["name"],
        "power": champion["power"],
        "comments_used": len(comments),
        "music_track": track_used,
        "recent_tracks": (recent_tracks + [track_used])[-8:],
        "recent_hooks": (prev_state.get("recent_hooks", []) + [f"Ep #{episode}: {champion['name']}"])[-12:],
    }
    state_path.write_text(json.dumps(next_state, indent=2) + "\n", encoding="utf-8")
    return next_state
