import json, shutil
from pathlib import Path
import pygame
import arena_mode as am

def load_streak(streak_path: Path) -> dict:
    if streak_path.exists():
        try:
            d = json.loads(streak_path.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return {"champion": str(d.get("champion", "")), "streak": int(d.get("streak", 0))}
        except Exception:
            pass
    return {"champion": "", "streak": 0}

def update_streak(streak_path: Path, champion: str) -> dict:
    cur = load_streak(streak_path)
    champ = am.clean_name(champion, "Champion")
    streak = cur["streak"] + 1 if cur["champion"] == champ else 1
    out = {"champion": champ, "streak": streak}
    streak_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return out

def render_countdown_overlay(surface, t: float, champ: str, streak: int, total_sec: float = 2.0):
    if t >= total_sec:
        return
    num = max(1, 3 - int(t * 3 / total_sec))
    f_hook = pygame.font.SysFont("dejavusans", 42, bold=True)
    f_num = pygame.font.SysFont("dejavusans", 120, bold=True)
    f_stk = pygame.font.SysFont("dejavusans", 32, bold=True)
    bar = pygame.Surface((am.WIDTH - 120, 260), pygame.SRCALPHA)
    bar.fill((10, 12, 24, 210))
    surface.blit(bar, (60, 560))
    for txt, y, fnt, col in [
        ("PICK YOUR WINNER", 625, f_hook, (255, 224, 96)),
        (str(num), 725, f_num, (255, 255, 255)),
        ((f"DEFENDING: {champ[:18]}  x{streak} STREAK" if streak > 1 else f"CROWN: {champ[:22]}"), 795, f_stk, (110, 235, 255)),
    ]:
        s = fnt.render(txt, True, col)
        surface.blit(s, s.get_rect(center=(am.WIDTH // 2, y)))

def apply_slowmo_finish(frames_dir: Path, slowmo_sec: float = 1.6, fps: int = 30):
    frames = sorted(frames_dir.glob("frame_*.png"))
    if len(frames) < 30:
        return
    tail = frames[-min(len(frames), int(slowmo_sec * fps)):]
    for i, src in enumerate(tail[::2]):
        shutil.copyfile(src, frames_dir / f"frame_{9000 + i:04d}.png")
    all_frames = sorted(frames_dir.glob("frame_*.png"))
    tmp = frames_dir.parent / "_slowmo_tmp"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True, exist_ok=True)
    for idx, src in enumerate(all_frames):
        shutil.move(str(src), str(tmp / f"frame_{idx:04d}.png"))
    for p in tmp.glob("frame_*.png"):
        shutil.move(str(p), str(frames_dir / p.name))
    shutil.rmtree(tmp, ignore_errors=True)
