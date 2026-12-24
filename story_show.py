import urllib.error
import json, os, subprocess, urllib.parse, urllib.request
from pathlib import Path

def generate_script(episode: int, champion: str, power: str) -> dict:
    fallback = {
        "title": f"Block Town Ep #{episode}: {champion}",
        "lines": [
            {"speaker": "Pip", "text": f"Ep {episode}: {champion} broke the checkpoint.", "visual": f"3d block hero neon obby {power} no text"},
            {"speaker": "Rex", "text": f"That {power} pulse is bending the floor!", "visual": f"cartoon rival sprinting magma bridge {power} no text"},
            {"speaker": "Pip", "text": "Did that jump actually count?", "visual": f"3d block mid-air leap finish gate no text"},
        ],
    }
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return fallback
    prompt = f"Return JSON only: {{\"title\":\"...\",\"lines\":[{{\"speaker\":\"Pip\",\"text\":\"...\",\"visual\":\"...\"}}]}} for 18s Roblox Short ep {episode} {champion} power {power}."
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(key)}"
    req = urllib.request.Request(url, data=json.dumps({"contents":[{"parts":[{"text":prompt}]}]}).encode(), headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            txt = json.loads(r.read().decode())["candidates"][0]["content"]["parts"][0]["text"].strip().strip("`").removeprefix("json").strip()
            data = json.loads(txt)
            return data if data.get("lines") else fallback
    except Exception:
        return fallback

def fetch_panel(prompt: str, out_img: Path, seed: int) -> bool:
    cache_dir = Path("build/pollinations_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"panel_{seed}.jpg"

    key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    encoded = urllib.parse.quote(prompt[:220], safe="")
    candidates = [
        (
            f"https://gen.pollinations.ai/image/{encoded}?width=768&height=1344&seed={seed}&nologo=true",
            {"Authorization": f"Bearer {key}", "User-Agent": "yt-shorts-autopilot/1.0"},
        ) if key else None,
        (
            f"https://image.pollinations.ai/prompt/{encoded}?width=768&height=1344&seed={seed}&nologo=true",
            {"User-Agent": "yt-shorts-autopilot/1.0"},
        ),
    ]

    for item in candidates:
        if not item:
            continue
        url, headers = item
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as r:
                    ctype = (r.headers.get("Content-Type") or "").lower()
                    data = r.read()
                if ("image" in ctype or data[:2] == b"\xff\xd8" or data[:8] == b"\x89PNG\r\n\x1a\n") and len(data) > 2048:
                    out_img.write_bytes(data)
                    cached.write_bytes(data)
                    return True
                print(f"[warn] pollinations non-image response ({ctype}, {len(data)}B) on {url.split('?')[0]}")
            except urllib.error.HTTPError as e:
                print(f"[warn] pollinations HTTP {e.code} ({url.split('?')[0]})")
                if e.code == 402:
                    break
            except Exception as e:
                print(f"[warn] pollinations attempt {attempt+1} failed ({url.split('?')[0]}): {e}")

    if cached.exists() and cached.stat().st_size > 2048:
        out_img.write_bytes(cached.read_bytes())
        print(f"[info] pollinations using cached panel {cached}")
        return True
    return False

def synth_line(text: str, out_wav: Path, idx: int) -> bool:
    try:
        from gtts import gTTS
        mp3 = out_wav.with_suffix(".mp3")
        gTTS(text=text, lang="en", tld="com" if idx % 2 == 0 else "co.uk").save(str(mp3))
        subprocess.run(["ffmpeg","-y","-i",str(mp3),"-ar","44100","-ac","1",str(out_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out_wav.exists() and out_wav.stat().st_size > 0
    except Exception:
        pass
    for b in ("espeak-ng", "espeak"):
        try:
            subprocess.run([b,"-p","62" if idx%2==0 else "42","-s","178","-w",str(out_wav),text], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if out_wav.exists() and out_wav.stat().st_size > 0:
                return True
        except Exception:
            pass
    return False

def fetch_fallback_panel(prompt: str, out_img: Path, seed: int) -> bool:
    hf_token = os.environ.get("HF_TOKEN", "").strip() or os.environ.get("HUGGINGFACE_API_KEY", "").strip()
    if not hf_token:
        return False
    url = "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-xl-base-1.0"
    body = json.dumps({"inputs": f"{prompt}, vertical 9:16, no text", "options": {"wait_for_model": True}}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Authorization": f"Bearer {hf_token}", "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            data = r.read()
        if len(data) > 2048 and (data[:2] == b"\xff\xd8" or data[:8] == b"\x89PNG\r\n\x1a\n"):
            out_img.write_bytes(data)
            return True
    except Exception as e:
        print(f"[warn] hf fallback panel failed: {e}")
    return False

def _esc(s: str) -> str:
    return s.replace("\\","\\\\").replace(":","\\:").replace("'","\\'")

def render_story_show(out_mp4: Path, episode: int = 1, champion: str = "Pip Block Obby", power: str = "pulse") -> Path:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    work = Path("/tmp/story_show_build"); work.mkdir(parents=True, exist_ok=True)
    lines = generate_script(episode, champion, power)["lines"][:4]
    dur, seg = 18.0, 18.0 / max(1, len(lines))
    clips, vf_parts, panels_ok = [], [], 0
    for i, item in enumerate(lines):
        img = work / f"p_{i}.jpg"
        ok = fetch_panel(str(item.get("visual") or f"3d block scene {champion} {power}"), img, episode*97+i) or fetch_fallback_panel(str(item.get("visual") or f"3d block scene {champion} {power}"), img, episode*97+i)
        panels_ok += int(ok)
        clip = work / f"c_{i}.mp4"
        n = max(1, int(round(seg*30)))
        if ok:
            vf = f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,zoompan=z='min(zoom+0.0016,1.16)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps=30,format=yuv420p"
            args = ["-loop","1","-i",str(img),"-vf",vf,"-t",f"{seg:.2f}"]
        else:
            fallback_img = work / f"fb_{i}.png"; subprocess.run(["ffmpeg","-y","-f","lavfi","-i","color=c=0x0f172a:s=1080x1920:d=1","-vf","drawgrid=width=120:height=120:thickness=2:color=0x1e293b@0.7,geq=r='clip(r(X,Y)+40*sin(Y/300),0,255)':g='clip(g(X,Y)+20,0,255)':b='clip(b(X,Y)+55*cos(X/350),0,255)'","-frames:v","1",str(fallback_img)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); vf = f"zoompan=z='min(zoom+0.0016,1.16)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps=30,format=yuv420p"; args = ["-loop","1","-i",str(fallback_img),"-vf",vf,"-t",f"{seg:.2f}"]
        subprocess.run(["ffmpeg","-y",*args,"-c:v","libx264","-preset","veryfast","-crf","23",str(clip)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        clips.append(clip)
        t0, t1 = i*seg, (i+1)*seg
        spk, txt = _esc(str(item.get("speaker","Cast"))[:16]), _esc(str(item.get("text",""))[:68])
        vf_parts += [
            f"drawbox=x=70:y=1240:w=940:h=320:color=0x090d16@0.86:t=fill:enable='between(t,{t0:.2f},{t1:.2f})'",
            f"drawtext=text='EP {episode} // {spk}':x=110:y=1285:fontsize=42:fontcolor=0x38bdf8:enable='between(t,{t0:.2f},{t1:.2f})'",
            f"drawtext=text='{txt}':x=110:y=1360:fontsize=38:fontcolor=white:enable='between(t,{t0:.2f},{t1:.2f})'",
        ]
    flist = work / "list.txt"
    flist.write_text("".join(f"file '{c}'\n" for c in clips))
    cat_mp4 = work / "cat.mp4"
    subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(flist),"-c","copy",str(cat_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    vf_parts.append(f"drawbox=x=0:y=1904:w='iw*t/{dur}':h=16:color=0x38bdf8@0.95:t=fill")
    vid_mp4 = work / "vid.mp4"
    subprocess.run(["ffmpeg","-y","-i",str(cat_mp4),"-vf",",".join(vf_parts),"-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-crf","23",str(vid_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    bed = work / "voice.wav"
    subprocess.run(["ffmpeg","-y","-f","lavfi","-i",f"anullsrc=r=44100:cl=mono:d={dur}",str(bed)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    voiced = 0
    for i, item in enumerate(lines):
        lw = work / f"l_{i}.wav"
        if synth_line(f"{item.get('speaker','')}: {item.get('text','')}", lw, i):
            voiced += 1
            d = int(i*seg*1000)
            nxt = work / "v_next.wav"
            subprocess.run(["ffmpeg","-y","-i",str(bed),"-i",str(lw),"-filter_complex",f"[1:a]adelay={d}|{d},volume=1.35[v];[0:a][v]amix=inputs=2:duration=first:normalize=0[a]","-map","[a]",str(nxt)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            nxt.replace(bed)
    bgm = work / "bgm.wav"
    subprocess.run(["ffmpeg","-y","-f","lavfi","-i",f"sine=frequency=55:sample_rate=44100:duration={dur}","-af","tremolo=f=4:d=0.55,lowpass=f=180,volume=0.28",str(bgm)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    mix = work / "mix.wav"
    subprocess.run(["ffmpeg","-y","-i",str(bgm),"-i",str(bed),"-filter_complex","[0:a][1:a]sidechaincompress=threshold=0.04:ratio=6:attack=20:release=250:makeup=1.2[d];[d][1:a]amix=inputs=2:duration=first:normalize=0[o]","-map","[o]",str(mix)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["ffmpeg","-y","-i",str(vid_mp4),"-i",str(mix),"-c:v","copy","-c:a","aac","-b:a","128k","-shortest",str(out_mp4)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[story_show] rendered {out_mp4} panels={panels_ok}/{len(lines)} voiced={voiced}/{len(lines)}")
    return out_mp4


def build_hook_variants(episode: int, champion: str, power: str) -> list[str]:
    return [
        f"Ep #{episode}: {champion} vs {power} — don't blink.",
        f"Why did {champion} trigger {power} right there?!",
        f"Plot twist in {champion}: {power} changes everything.",
    ]
