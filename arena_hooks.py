import json, math, shutil
from pathlib import Path
import pygame
import arena_mode as am

def load_streak(streak_path: Path) -> dict:
    if streak_path.exists():
        try:
            data = json.loads(streak_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {"champion": str(data.get("champion", "")), "streak": int(data.get("streak", 0))}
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

    hook = f_hook.render("PICK YOUR WINNER", True, (255, 224, 96))
    surface.blit(hook, hook.get_rect(center=(am.WIDTH // 2, 625)))

    big = f_num.render(str(num), True, (255, 255, 255))
    surface.blit(big, big.get_rect(center=(am.WIDTH // 2, 725)))

    streak_txt = f"DEFENDING: {champ[:18]}  x{streak} STREAK" if streak > 1 else f"CROWN: {champ[:22]}"
    stk = f_stk.render(streak_txt, True, (110, 235, 255))
    surface.blit(stk, stk.get_rect(center=(am.WIDTH // 2, 795)))

def apply_slowmo_finish(frames_dir: Path, slowmo_sec: float = 1.6, fps: int = 30):
    frames = sorted(frames_dir.glob("frame_*.png"))
    if len(frames) < 30:
        return
    tail_count = min(len(frames), int(slowmo_sec * fps))
    tail = frames[-tail_count:]
    # Duplicate every 2nd tail frame once to create a crisp ~0.65x slow-mo KO hold
    extra = []
    for i, p in enumerate(tail[::2]):
        dst = frames_dir / f"frame_{9000 + i:04d}.png"
        shutil.copyfile(p, dst)
        extra.append(dst)
    # Re-index cleanly so ffmpeg reads contiguous PNGs
    all_frames = sorted(frames_dir.glob("frame_*.png"))
    tmp_dir = frames_dir.parent / "_slowmo_tmp"
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for idx, src in enumerate(all_frames):
        shutil.move(str(src), str(tmp_dir / f"frame_{idx:04d}.png"))
    for p in tmp_dir.glob("frame_*.png"):
        shutil.move(str(p), str(frames_dir / p.name))
    shutil.rmtree(tmp_dir, ignore_errors=True)
