#!/usr/bin/env python3
import hashlib, math, random, re, struct, subprocess, sys, tempfile, wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

SCALES = {
    "minor": [0, 3, 5, 7, 10, 12, 15, 17],
    "dorian": [0, 2, 3, 5, 7, 9, 10, 12],
    "lydian": [0, 2, 4, 6, 7, 9, 11, 12],
}

HERO_PALETTES = {
    "max": ((250, 200, 40), (90, 50, 30)),
    "mia": ((235, 80, 150), (40, 25, 60)),
    "bo": ((70, 190, 120), (225, 120, 40)),
}

BG_THEMES = {
    "night": ((8, 10, 38), (92, 52, 120), (35, 70, 50)),
    "ocean": ((4, 24, 54), (10, 96, 130), (14, 52, 74)),
    "neon": ((14, 8, 36), (140, 24, 118), (28, 22, 58)),
    "forest": ((6, 22, 24), (32, 86, 70), (24, 56, 42)),
    "space": ((4, 4, 18), (26, 20, 64), (58, 58, 76)),
    "town": ((14, 16, 44), (76, 48, 106), (38, 44, 62)),
    "school": ((24, 22, 50), (104, 62, 108), (74, 46, 44)),
    "bedroom": ((24, 16, 48), (68, 44, 98), (58, 36, 62)),
}

ACTION_PROFILES = {
    "happy":  {"bpm_mult": 1.05, "mood": "funny",  "zoom": 1.14, "shake": 0.7, "accent": (255, 225, 50),  "energy": 0.85},
    "flat":   {"bpm_mult": 0.92, "mood": "chill",  "zoom": 1.05, "shake": 0.3, "accent": (210, 220, 240), "energy": 0.50},
    "shock":  {"bpm_mult": 1.28, "mood": "hype",   "zoom": 1.28, "shake": 1.8, "accent": (255, 70, 70),   "energy": 1.25},
    "run":    {"bpm_mult": 1.35, "mood": "hype",   "zoom": 1.20, "shake": 1.5, "accent": (80, 235, 255),  "energy": 1.30},
    "huss":   {"bpm_mult": 1.22, "mood": "spooky", "zoom": 1.22, "shake": 1.6, "accent": (255, 145, 55),  "energy": 1.15},
    "moon":   {"bpm_mult": 0.85, "mood": "chill",  "zoom": 1.12, "shake": 0.4, "accent": (180, 220, 255), "energy": 0.55},
    "ghost":  {"bpm_mult": 0.95, "mood": "spooky", "zoom": 1.18, "shake": 1.1, "accent": (185, 245, 255), "energy": 0.75},
    "twist":  {"bpm_mult": 1.30, "mood": "hype",   "zoom": 1.32, "shake": 1.9, "accent": (255, 210, 60),  "energy": 1.35},
    "fish":   {"bpm_mult": 1.02, "mood": "chill",  "zoom": 1.12, "shake": 0.5, "accent": (56, 224, 248),  "energy": 0.70},
    "shark":  {"bpm_mult": 1.24, "mood": "spooky", "zoom": 1.24, "shake": 1.4, "accent": (148, 195, 235), "energy": 1.15},
    "whale":  {"bpm_mult": 0.84, "mood": "chill",  "zoom": 1.16, "shake": 0.6, "accent": (125, 210, 255), "energy": 0.65},
    "bird":   {"bpm_mult": 1.12, "mood": "funny",  "zoom": 1.15, "shake": 0.8, "accent": (255, 220, 90),  "energy": 0.85},
    "crab":   {"bpm_mult": 1.15, "mood": "funny",  "zoom": 1.16, "shake": 1.1, "accent": (255, 105, 85),  "energy": 0.95},
    "cat":    {"bpm_mult": 1.06, "mood": "funny",  "zoom": 1.14, "shake": 0.6, "accent": (255, 185, 95),  "energy": 0.80},
    "owl":    {"bpm_mult": 0.90, "mood": "spooky", "zoom": 1.12, "shake": 0.4, "accent": (250, 215, 120), "energy": 0.60},
    "burst":  {"bpm_mult": 1.32, "mood": "hype",   "zoom": 1.30, "shake": 1.7, "accent": (255, 80, 160),  "energy": 1.30},
    "wave":   {"bpm_mult": 1.00, "mood": "chill",  "zoom": 1.14, "shake": 0.7, "accent": (70, 220, 220),  "energy": 0.75},
    "prism":  {"bpm_mult": 1.18, "mood": "hype",   "zoom": 1.22, "shake": 1.0, "accent": (170, 120, 255), "energy": 1.00},
    "bars":   {"bpm_mult": 1.25, "mood": "hype",   "zoom": 1.20, "shake": 1.3, "accent": (90, 255, 165),  "energy": 1.20},
}

def find_font(override: str) -> str:
    if override and Path(override).is_file():
        return override
    for p in FONT_CANDIDATES:
        if Path(p).is_file():
            return p
    sys.exit("No bold TTF font found. Set font=/path/to/font.ttf or install fonts-dejavu.")

def hex_rgb(val: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    h = val.strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return fallback

def lerp_rgb(a: tuple[int, int, int], b: tuple[int, int, int], u: float) -> tuple[int, int, int]:
    u = max(0.0, min(1.0, u))
    return tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))

def hero_colors(name: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    if name in HERO_PALETTES:
        return HERO_PALETTES[name]
    d = hashlib.md5(name.encode("utf-8")).digest()
    return (70 + d[0] % 170, 70 + d[1] % 170, 70 + d[2] % 170), (25 + d[3] % 120, 20 + d[4] % 90, 20 + d[5] % 80)

def parse_float_safe(val: str, default: float, lo: float, hi: float) -> float:
    try:
        return max(lo, min(hi, float(val)))
    except ValueError:
        return default

def parse_scene_meta(raw: str, defaults: dict) -> tuple[str, dict]:
    meta = {
        "scale": 1.0,
        "pos": "center",
        "dur": None,
        "bpm": defaults["bpm"],
        "mood": defaults["mood"],
        "zoom": None,
        "shake": None,
        "bg": defaults["bg"],
        "accent": None,
    }
    for m in re.finditer(r"@([a-zA-Z0-9_]+)=([^\s]+)", raw):
        k, v = m.group(1).lower(), m.group(2).lower()
        if k == "scale":
            meta["scale"] = parse_float_safe(v, 1.0, 0.5, 2.4)
        elif k == "dur":
            meta["dur"] = parse_float_safe(v, 1.25, 0.45, 12.0)
        elif k == "bpm":
            meta["bpm"] = parse_float_safe(v, defaults["bpm"], 60.0, 210.0)
        elif k == "zoom":
            meta["zoom"] = parse_float_safe(v, 1.15, 1.0, 1.8)
        elif k == "shake":
            meta["shake"] = parse_float_safe(v, 0.8, 0.0, 3.0)
        elif k in ("pos", "mood", "bg"):
            meta[k] = v
        elif k == "accent":
            meta["accent"] = hex_rgb(v, (255, 225, 50))
    clean = " ".join("".join(ch for ch in re.sub(r"@[a-zA-Z0-9_]+=[^\s]+", "", raw) if ord(ch) < 0x2500).split())
    return clean, meta

def sky_grad(w: int, h: int, top: tuple[int, int, int], bot: tuple[int, int, int]) -> Image.Image:
    g = Image.new("RGB", (1, h))
    horizon = max(1, int(h * 0.78))
    for y in range(h):
        u = min(1.0, y / horizon)
        g.putpixel((0, y), tuple(int(a + (b - a) * u) for a, b in zip(top, bot)))
    return g.resize((w, h))

def draw_animal(d: ImageDraw.ImageDraw, kind: str, x: float, y: float, s: float, t: float) -> None:
    bob = math.sin(t * 7.5) * 10 * s
    if kind in ("fish", "shark", "whale"):
        col = (95, 115, 138) if kind == "shark" else (65, 125, 210) if kind == "whale" else (55, 215, 235)
        wag = math.sin(t * (14 if kind != "whale" else 6)) * 18 * s
        rx, ry = (130 if kind == "whale" else 88 if kind == "shark" else 62) * s, (62 if kind == "whale" else 38 if kind == "shark" else 30) * s
        d.ellipse((x - rx, y - ry + bob * 0.4, x + rx, y + ry + bob * 0.4), fill=col, outline=(15, 25, 35), width=max(2, int(3 * s)))
        tail = [(x - rx, y + bob * 0.4), (x - rx - 52 * s, y - 34 * s + wag), (x - rx - 40 * s, y + wag * 0.4), (x - rx - 52 * s, y + 34 * s + wag)]
        d.polygon(tail, fill=col, outline=(15, 25, 35))
        if kind in ("shark", "whale"):
            d.polygon([(x - 8 * s, y - ry + 4 * s), (x + 22 * s, y - ry - 44 * s), (x + 42 * s, y - ry + 6 * s)], fill=col, outline=(15, 25, 35))
        d.ellipse((x + rx * 0.48 - 7 * s, y - 10 * s, x + rx * 0.48 + 7 * s, y + 4 * s), fill="white")
        d.ellipse((x + rx * 0.52 - 4 * s, y - 8 * s, x + rx * 0.52 + 4 * s, y + 2 * s), fill=(10, 10, 15))
    elif kind == "bird":
        flap = math.sin(t * 16) * 28 * s
        d.ellipse((x - 45 * s, y - 22 * s + bob, x + 45 * s, y + 22 * s + bob), fill=(245, 220, 90), outline=(20, 20, 20), width=3)
        d.polygon([(x - 10 * s, y + bob), (x - 50 * s, y - 35 * s + flap), (x + 20 * s, y - 5 * s + bob)], fill=(255, 255, 255))
        d.polygon([(x + 45 * s, y - 6 * s + bob), (x + 70 * s, y + bob), (x + 45 * s, y + 8 * s + bob)], fill=(245, 130, 30))
    elif kind == "crab":
        d.ellipse((x - 68 * s, y - 24 * s + bob, x + 68 * s, y + 28 * s + bob), fill=(235, 70, 55), outline=(25, 10, 10), width=3)
        for side in (-1, 1):
            d.ellipse((x + side * 78 * s - 22 * s, y - 35 * s + bob, x + side * 78 * s + 22 * s, y + 5 * s + bob), fill=(245, 95, 70))
    elif kind == "cat":
        d.ellipse((x - 54 * s, y - 48 * s + bob, x + 54 * s, y + 48 * s + bob), fill=(245, 165, 65), outline=(20, 20, 20), width=3)
        for side in (-1, 1):
            d.polygon([(x + side * 44 * s, y - 28 * s + bob), (x + side * 52 * s, y - 82 * s + bob), (x + side * 8 * s, y - 44 * s + bob)], fill=(245, 165, 65))
    elif kind == "owl":
        d.ellipse((x - 56 * s, y - 68 * s + bob, x + 56 * s, y + 72 * s + bob), fill=(130, 92, 62), outline=(20, 15, 10), width=3)
        for dx in (-22, 22):
            d.ellipse((x + dx * s - 18 * s, y - 32 * s + bob, x + dx * s + 18 * s, y + 4 * s + bob), fill=(250, 225, 90))
            d.ellipse((x + dx * s - 7 * s, y - 21 * s + bob, x + dx * s + 7 * s, y - 7 * s + bob), fill=(15, 15, 20))

def draw_shape(d: ImageDraw.ImageDraw, kind: str, x: float, y: float, s: float, t: float, accent: tuple[int, int, int]) -> None:
    if kind == "burst":
        for i in range(16):
            ang = i * math.pi / 8 + t * 1.4
            r1, r2 = 40 * s, (170 + 35 * math.sin(t * 9 + i)) * s
            d.line((x + r1 * math.cos(ang), y + r1 * math.sin(ang), x + r2 * math.cos(ang), y + r2 * math.sin(ang)), fill=accent, width=max(3, int(8 * s)))
    elif kind == "wave":
        pts = [(x - 280 * s + i * 28 * s, y + math.sin(t * 6 + i * 0.65) * 65 * s) for i in range(21)]
        d.line(pts, fill=accent, width=max(4, int(12 * s)))
    elif kind == "prism":
        rot = t * 1.8
        pts = [(x + 120 * s * math.cos(rot + i * 2 * math.pi / 3), y + 120 * s * math.sin(rot + i * 2 * math.pi / 3)) for i in range(3)]
        d.polygon(pts, outline=accent, width=max(4, int(10 * s)))
    elif kind == "bars":
        for i in range(12):
            bh = (45 + 135 * abs(math.sin(t * 7.5 + i * 0.7))) * s
            bx = x - 240 * s + i * 44 * s
            d.rounded_rectangle((bx, y + 90 * s - bh, bx + 30 * s, y + 90 * s), radius=6, fill=accent)

def draw_kid(d: ImageDraw.ImageDraw, x: float, y: float, k: float, shirt: tuple[int, int, int], hair: tuple[int, int, int], mood: str, t: float, run: bool = False) -> None:
    d.ellipse((x - 95 * k, y + 188 * k, x + 95 * k, y + 214 * k), fill=(16, 30, 28))
    def box(a, b, c, e, col):
        d.rounded_rectangle((x + a * k, y + b * k, x + c * k, y + e * k), radius=max(2, int(8 * k)), fill=col, outline=(0, 0, 0), width=max(2, int(4 * k)))
    sw = 25 * math.sin(t * 18) if run else 0
    y += 4.5 * math.sin(t * 5.5)
    box(-48 + sw, 110, -6 + sw, 200, (50, 60, 110)); box(6 - sw, 110, 48 - sw, 200, (50, 60, 110))
    box(-92, -5, -58, 100, (240, 190, 140)); box(58, -5, 92, 100, (240, 190, 140))
    box(-56, -10, 56, 115, shirt); box(-58, -125, 58, -12, (245, 200, 150)); box(-62, -140, 62, -105, hair)
    for ex in (-25, 25):
        r = 15 if mood == "shock" else 8
        ry = 2 if (t % 2.4) < 0.12 and mood != "shock" else r
        d.ellipse((x + (ex - r) * k, y + (-78 - ry) * k, x + (ex + r) * k, y + (-78 + ry) * k), fill=(20, 20, 20))
    if mood == "shock":
        d.ellipse((x - 16 * k, y - 50 * k, x + 16 * k, y - 20 * k), fill=(60, 10, 10))
    elif mood == "happy":
        d.chord((x - 28 * k, y - 62 * k, x + 28 * k, y - 22 * k), 0, 180, fill=(60, 10, 10))
    else:
        d.line((x - 20 * k, y - 38 * k, x + 20 * k, y - 38 * k), fill=(60, 10, 10), width=max(3, int(6 * k)))

def render_adaptive_music(wav_path: Path, cuts: list[float], scene_specs: list[dict], scale_name: str, style: str, has_voice: bool) -> None:
    sr = 22050
    total_dur = max(0.2, cuts[-1])
    if style == "off":
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
            wf.writeframes(b"\x00\x00" * int(total_dur * sr))
        return
    intervals = SCALES.get(scale_name, SCALES["minor"])
    rng = random.Random(19)
    buf = bytearray()
    s_idx = 0
    n = len(scene_specs)
    prev_sample = 0.0
    for i in range(int(total_dur * sr)):
        t = i / sr
        while s_idx < n - 1 and t >= cuts[s_idx + 1]:
            s_idx += 1
        spec = scene_specs[s_idx]
        dt = t - cuts[s_idx]
        seg_d = max(0.05, cuts[s_idx + 1] - cuts[s_idx])
        prof = ACTION_PROFILES.get(spec["action"], ACTION_PROFILES["flat"])
        bpm = spec["bpm"] * prof["bpm_mult"]
        beat = 60.0 / max(60.0, min(220.0, bpm))
        b_pos = (t % beat) / beat
        mood = spec["mood"]
        root = 103.8 if mood == "spooky" else 123.5 if mood == "chill" else 146.8

        fade = max(0.15, min(1.0, dt / 0.08, (seg_d - dt) / 0.08))
        kick = math.sin(2 * math.pi * (52 + 96 * math.exp(-b_pos * 26)) * t) * math.exp(-b_pos * 8.5)
        duck = 0.30 + 0.70 * min(1.0, b_pos * 3.5)

        step_i = int(t / (beat * 0.5))
        deg = intervals[(step_i + s_idx * 2) % len(intervals)]
        freq = root * (2.0 ** (deg / 12.0))
        env = math.exp(-((t % (beat * 0.5)) / (beat * 0.5)) * 3.0)
        mode_style = style if style != "adaptive" else ("tension" if mood == "spooky" else "ambient" if mood == "chill" else "synthwave")

        if mode_style == "chiptune":
            lead = (1.0 if math.sin(2 * math.pi * freq * 2 * t) > 0 else -1.0) * 0.14 * env
        elif mode_style == "lofi":
            lead = (math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(2 * math.pi * freq * 1.5 * t)) * 0.17 * env
        elif mode_style == "ambient":
            lead = math.sin(2 * math.pi * freq * 0.5 * t) * 0.16 * (0.65 + 0.35 * math.sin(t * 0.9))
        elif mode_style == "tension":
            lead = (math.sin(2 * math.pi * freq * t) + 0.4 * math.sin(2 * math.pi * freq * 1.414 * t)) * 0.15 * env
        else:
            lead = (math.sin(2 * math.pi * freq * t) + 0.32 * math.sin(2 * math.pi * freq * 2 * t)) * 0.17 * env

        riser = 0.0
        if spec["action"] in ("twist", "shock") and dt < 0.35:
            riser = 0.18 * math.sin(2 * math.pi * (180 + 1400 * (dt / 0.35)) * t) * (1 - dt / 0.35)

        hat = rng.uniform(-1, 1) * math.exp(-((t % (beat * 0.5)) / (beat * 0.5)) * 18) * 0.05
        raw_mix = (lead * duck + kick * 0.26 * prof["energy"] + hat + riser) * fade
        alpha = 0.35 if mood == "spooky" else 0.65
        prev_sample = prev_sample + alpha * (raw_mix - prev_sample)
        gain = 0.42 if has_voice else 0.85
        buf += struct.pack("<h", int(max(-1.0, min(1.0, prev_sample * gain)) * 28000))

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes(buf)

def main() -> None:
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "story.txt")
    if not src.is_file():
        sys.exit(f"Story file not found: {src}")

    opt = {
        "hero": "max", "bg": "night", "mood": "funny", "music": "adaptive",
        "key": "minor", "bpm": "132", "speed": "fast", "size": "720x1280",
        "fps": "30", "part": "", "font": "",
    }
    raw_rows: list[tuple[str, str]] = []
    for raw in src.read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        if "|" in s:
            act, cap_raw = s.split("|", 1)
            raw_rows.append((act.strip().lower(), cap_raw.strip()))
        elif "=" in s:
            k, v = s.split("=", 1)
            key = k.strip().lower()
            opt[key] = v.strip() if key == "font" else v.strip().lower()
    if not raw_rows:
        sys.exit("No story lines found. Use: action | caption")

    defaults = {"bpm": parse_float_safe(opt["bpm"], 132.0, 60.0, 210.0), "mood": opt["mood"], "bg": opt["bg"]}
    step_map = {"fast": 1.15, "normal": 1.6, "slow": 2.2}
    base_step = step_map.get(opt["speed"], parse_float_safe(opt["speed"], 1.25, 0.45, 12.0))

    scenes: list[dict] = []
    for act, cap_raw in raw_rows:
        cap, meta = parse_scene_meta(cap_raw, defaults)
        if not cap:
            continue
        prof = ACTION_PROFILES.get(act, ACTION_PROFILES["flat"])
        dur = meta["dur"] if meta["dur"] is not None else max(base_step, min(6.0, 0.24 * len(cap.split()) + 0.55))
        scenes.append({
            "action": act,
            "caption": cap,
            "dur": dur,
            "bpm": meta["bpm"],
            "mood": meta["mood"],
            "zoom": meta["zoom"] if meta["zoom"] is not None else prof["zoom"],
            "shake": meta["shake"] if meta["shake"] is not None else prof["shake"],
            "scale": meta["scale"],
            "pos": meta["pos"],
            "bg": meta["bg"],
            "accent": meta["accent"] if meta["accent"] is not None else prof["accent"],
        })
    if not scenes:
        sys.exit("No valid captions found.")

    w, h = (int(x) for x in opt["size"].split("x", 1)) if "x" in opt["size"] else (720, 1280)
    w = max(240, w + (w % 2))
    h = max(240, h + (h % 2))
    fps = max(12, min(60, int(opt["fps"]) if opt["fps"].isdigit() else 30))
    font_path = find_font(opt["font"])
    shirt, hair = hero_colors(opt["hero"])

    cuts = [0.0]
    for s in scenes:
        cuts.append(cuts[-1] + s["dur"])
    total_dur = cuts[-1]

    out_dir = Path("videos"); out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{src.stem}.mp4"
    k_idx = 2
    while out_file.exists():
        out_file = out_dir / f"{src.stem}_{k_idx}.mp4"
        k_idx += 1

    voice = src.with_suffix('.mp3')
    has_voice = voice.is_file()

    # Generate voiceover if it doesn't already exist
    if not has_voice:
        # Determine voice style based on mood
        mood = opt['mood']
        # Pick voice style: 'cheerful' for funny, 'empathetic' for serious, 'energetic' for hype
        if mood == 'funny':
            voice_style = 'cheerful'
        elif mood in ('spooky', 'sad'):
            voice_style = 'empathetic'
        elif mood == 'hype':
            voice_style = 'energetic'
        else:
            voice_style = 'neutral'

        # Build caption text from all scenes
        caption_parts = []
        for sc in scenes:
            caption_parts.append(sc['caption'])
        full_text = '. '.join(caption_parts) + '.'

        # Use edge-tts to generate voiceover matching the script mood
        # Map mood to edge-tts voice preset
        voice_preset = {
            'cheerful': 'en-US-JennyNeural',
            'empathetic': 'en-US-SaraNeural',
            'energetic': 'en-US-GuyNeural',
            'neutral': 'en-US-ChristopherNeural',
        }[voice_style]

        import edge_tts
        import asyncio

        async def _gen_voice():
            try:
                communicate = edge_tts.Communicate(full_text, voice_preset)
                voice.parent.mkdir(parents=True, exist_ok=True)
                await communicate.save(str(voice))
                # Verify the file was created and has content
                if voice.is_file() and voice.stat().st_size > 0:
                    return True
                # Otherwise fall through to ffmpeg fallback
            except Exception:
                pass  # TTS failed, try ffmpeg fallback

            # Fallback: generate silent mp3 via ffmpeg so ffmpeg muxer won't crash
            import subprocess
            try:
                subprocess.run([
                    'ffmpeg', '-y', '-loglevel', 'error',
                    '-f', 'lavfi', '-i', 'sine=frequency=440:duration=0.3',
                    '-c:a', 'mp3', '-b:a', '64k',
                    str(voice)
                ], check=True, capture_output=True)
                if voice.is_file() and voice.stat().st_size > 0:
                    return True
            except Exception:
                pass
            return False

        result = asyncio.run(_gen_voice())
        has_voice = result

    bg_cache: dict[str, Image.Image] = {}
    bg_cache: dict[str, Image.Image] = {}
    def get_bg(name: str) -> Image.Image:
        if name not in bg_cache:
            top_c, bot_c, _ = BG_THEMES.get(name, BG_THEMES["night"])
            bg_cache[name] = sky_grad(w, h, top_c, bot_c)
        return bg_cache[name]
    finale_bg = sky_grad(w, h, (35, 8, 55), (190, 60, 110))

    scale_w, scale_h = w / 720.0, h / 1280.0
    font_cache: dict[int, ImageFont.FreeTypeFont] = {}
    def get_font(sz: int) -> ImageFont.FreeTypeFont:
        sz = max(14, sz)
        if sz not in font_cache:
            font_cache[sz] = ImageFont.truetype(font_path, sz)
        return font_cache[sz]

    rng = random.Random(1)
    stars = [(rng.randrange(w), rng.randrange(h)) for _ in range(135)]

    with tempfile.TemporaryDirectory() as td:
        wav_path = Path(td) / "adaptive_music.wav"
        render_adaptive_music(wav_path, cuts, scenes, opt["key"], opt["music"], has_voice)

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-i", str(wav_path)]
        if has_voice:
            cmd += ["-i", str(voice), "-filter_complex", "[1:a]volume=0.45[m];[2:a]volume=1.65,apad[v];[m][v]amix=inputs=2:duration=first[a]", "-map", "0:v", "-map", "[a]"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out_file)]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

        s_idx = 0
        for frame_n in range(int(total_dur * fps)):
            t = frame_n / fps
            while s_idx < len(scenes) - 1 and t >= cuts[s_idx + 1]:
                s_idx += 1
            sc = scenes[s_idx]
            act = sc["action"]
            dt = t - cuts[s_idx]
            seg_d = max(0.05, sc["dur"])
            u = dt / seg_d

            base_sky = finale_bg if act == "twist" else get_bg(sc["bg"])
            if s_idx > 0 and dt < 0.14:
                prev_sky = finale_bg if scenes[s_idx - 1]["action"] == "twist" else get_bg(scenes[s_idx - 1]["bg"])
                im = Image.blend(prev_sky, base_sky, dt / 0.14).copy()
            else:
                im = base_sky.copy()

            d = ImageDraw.Draw(im)
            for sx, sy in stars:
                d.ellipse((sx, sy, sx + 3, sy + 3), fill=(215, 215, 230))
            _, _, ground_c = BG_THEMES.get(sc["bg"], BG_THEMES["night"])
            d.rectangle((0, int(980 * scale_h), w, h), fill=ground_c)

            pos_x = {"left": 0.28, "right": 0.72}.get(sc["pos"], 0.5) * w
            subj_s = sc["scale"] * scale_w
            if act in ("fish", "shark", "whale", "bird", "crab", "cat", "owl"):
                draw_animal(d, act, pos_x, 780 * scale_h, subj_s * 1.35, t)
            elif act in ("burst", "wave", "prism", "bars"):
                draw_shape(d, act, pos_x, 780 * scale_h, subj_s * 1.3, t, sc["accent"])
            else:
                mood = "shock" if act in ("shock", "run", "huss", "ghost") else ("happy" if act in ("happy", "twist") else "flat")
                run_x = (100 + 520 * u) * scale_w if act == "run" else pos_x
                draw_kid(d, run_x, 840 * scale_h, subj_s * 1.35, shirt, hair, mood, t, act == "run")

            if dt < 0.26:
                punch = 1.0 + (sc["zoom"] - 1.0) * (1.0 - dt / 0.26)
                big = im.resize((int(w * punch), int(h * punch)))
                j = int(8 * sc["shake"] * scale_w)
                ox = max(0, min(big.width - w, (big.width - w) // 2 + (rng.randint(-j, j) if j else 0)))
                oy = max(0, min(big.height - h, (big.height - h) // 2 + (rng.randint(-j, j) if j else 0)))
                im = big.crop((ox, oy, ox + w, oy + h))
            if act in ("shock", "twist") and dt < 0.10:
                im = Image.blend(im, Image.new("RGB", (w, h), "white"), (1.0 - dt / 0.10) * 0.45)

            d = ImageDraw.Draw(im)
            words = sc["caption"].split()
            chunk = 2 if len(words) <= 6 else 3
            groups = [" ".join(words[i:i + chunk]) for i in range(0, len(words), chunk)] or [""]
            gi = min(len(groups) - 1, int(u * len(groups) * 1.12))
            cap_col = lerp_rgb((255, 255, 255), sc["accent"], 0.65)
            f = get_font(int(62 * scale_w))
            d.text((w // 2, int(250 * scale_h)), groups[gi], font=f, fill=cap_col, anchor="mm", stroke_width=max(2, int(7 * scale_w)), stroke_fill="black")
            d.rectangle((0, 0, int(w * t / total_dur), max(6, int(12 * scale_h))), fill=sc["accent"])
            if opt["part"]:
                d.text((w // 2, int(95 * scale_h)), f"PART {opt['part'].upper()}", font=get_font(int(34 * scale_w)), fill="white", anchor="mm")
            try:
                if proc.stdin is not None:
                    proc.stdin.write(im.tobytes())
            except BrokenPipeError:
                break
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except BrokenPipeError:
            pass
        if proc.wait() != 0:
            out_file.unlink(missing_ok=True)
            sys.exit("FFmpeg failed.")

    out_file.with_suffix(".txt").write_text(f"Title: {scenes[0]['caption'][:90]} #shorts\n\nDescription: {scenes[0]['caption']}.\n#shorts #animation\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(min(total_dur * 0.5, scenes[0]["dur"] * 0.6)), "-i", str(out_file), "-frames:v", "1", str(out_file.with_suffix(".jpg"))], check=False)
    print("Done:", out_file)

if __name__ == "__main__":
    main()
