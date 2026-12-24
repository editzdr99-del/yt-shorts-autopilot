import time
import sys
from pathlib import Path
import asyncio
import json
import os
import subprocess
import urllib.parse
import requests
import edge_tts
from google import genai
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

HISTORY_FILE = "history.json"
os.makedirs("build", exist_ok=True)


def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    return []


def save_history(history):
    with open(HISTORY_FILE, "w") as f:
        json.dump(history[-50:], f, indent=2)


def generate_script(past_titles):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""
    Write a viral 30-second Roblox-style 3D cartoon story Short.
    Hook the viewer in the first 2 seconds (e.g., "In this town, nobody is allowed to jump...").
    Avoid repeating these past titles: {past_titles}

    Return STRICT JSON only, no markdown fences:
    {{
      "title": "Catchy short title #shorts #roblox",
      "description": "1 sentence description #shorts #roblox #animation",
      "narration": "Full spoken script under 75 words.",
      "scenes": [
        "3D Roblox avatar style, blocky character looking shocked in a glowing town, vibrant lighting, vertical",
        "3D Roblox avatar style, blocky character running from a giant shadow, neon street, vertical",
        "3D Roblox avatar style, close-up of glowing timer counting down, dramatic rim light, vertical",
        "3D Roblox avatar style, blocky character leaping over a laser barrier, dynamic angle, vertical",
        "3D Roblox avatar style, crowd cheering in a futuristic plaza, vibrant colors, vertical",
        "3D Roblox avatar style, blocky character winking at camera, comic 3D render, vertical"
      ]
    }}
    """
    resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
    text = resp.text.strip().removeprefix("```json").removesuffix("```").strip()
    return json.loads(text)


async def make_voice(text, out_path="build/voice.mp3"):
    communicate = edge_tts.Communicate(text, voice="en-US-ChristopherNeural", rate="+5%")
    await communicate.save(out_path)


def get_duration(file_path):
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", file_path,
        ],
        capture_output=True, text=True, check=True,
    )
    return float(res.stdout.strip())


def fetch_images(scenes):
    from urllib.parse import quote
    try:
        from PIL import Image, ImageDraw
    except Exception:
        Image = None
        ImageDraw = None

    out_dir = Path("build/frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    api_key = os.environ.get("POLLINATIONS_API_KEY", "").strip()
    print(f"[debug] POLLINATIONS_API_KEY set: {bool(api_key)} (len={len(api_key)})")

    if not isinstance(scenes, list) or not scenes:
        scenes = ["3D Roblox blocky character neon obstacle course"]

    paths = []
    palettes = [
        ((18, 12, 38), (0, 245, 255), (255, 65, 140)),
        ((24, 14, 24), (255, 140, 0), (255, 40, 90)),
        ((10, 26, 36), (70, 255, 170), (140, 90, 255)),
    ]

    for idx, scene in enumerate(scenes):
        if isinstance(scene, dict):
            prompt = (
                scene.get("image_prompt")
                or scene.get("visual")
                or scene.get("prompt")
                or scene.get("narration")
                or "3D Roblox neon scene"
            )
        elif isinstance(scene, str) and scene.strip():
            prompt = scene.strip()
        else:
            prompt = "3D Roblox neon scene"

        seed = 42 + idx
        encoded = quote(f"3D Roblox avatar style, {prompt}, vertical")
        out_path = out_dir / f"scene_{idx:02d}.png"
        ok = False

        if api_key and os.environ.get("SKIP_POLLINATIONS") != "1":
            attempts = [
                (
                    f"https://gen.pollinations.ai/image/{encoded}?width=720&height=1280&nologo=true&seed={seed}",
                    {"User-Agent": "Mozilla/5.0", "Authorization": f"Bearer {api_key}"},
                ),
                (
                    f"https://gen.pollinations.ai/image/{encoded}?width=720&height=1280&nologo=true&seed={seed}&key={quote(api_key)}",
                    {"User-Agent": "Mozilla/5.0"},
                ),
            ]
            for url, headers in attempts:
                try:
                    r = requests.get(url, headers=headers, timeout=45)
                    content = r.content or b""
                    is_img = content[:8] == b"\x89PNG\r\n\x1a\n" or content[:3] == b"\xff\xd8\xff"
                    if r.status_code == 200 and is_img and len(content) > 1024:
                        out_path.write_bytes(content)
                        ok = True
                        break
                    print(f"[warn] Pollinations scene {idx}: HTTP {r.status_code}")
                except Exception as exc:
                    print(f"[warn] Pollinations scene {idx}: {exc}")

        if not ok:
            if Image is not None and ImageDraw is not None:
                bg, c1, c2 = palettes[idx % len(palettes)]
                img = Image.new("RGB", (720, 1280), bg)
                draw = ImageDraw.Draw(img)
                for y in range(0, 1280, 40):
                    draw.line([(0, y), (720, y)], fill=(35, 30, 65), width=1)
                for x in range(0, 720, 80):
                    draw.line([(x, 0), (x, 1280)], fill=(35, 30, 65), width=1)
                draw.rectangle([120, 260, 600, 960], outline=c1, width=6)
                draw.rectangle([250, 430, 470, 650], fill=c2, outline=c1, width=4)
                draw.rectangle([270, 660, 450, 910], fill=c1, outline=(255, 255, 255), width=3)
                draw.text((255, 160), f"SCENE {idx + 1}", fill=c1)
                img.save(out_path)
            else:
                # Minimal valid 1x1 PNG fallback if Pillow is absent
                out_path.write_bytes(
                    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
                    b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00"
                    b"\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01"
                    b"\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
                )
            print(f"[fallback] Frame saved for scene {idx}")

        paths.append(str(out_path))
        if os.environ.get("FAST_TEST") != "1":
            time.sleep(1)

    return paths
def build_video(image_paths, audio_path, out_path="build/final.mp4"):
    total_dur = get_duration(audio_path)
    per_scene = total_dur / len(image_paths)
    frames = max(1, int(per_scene * 30))

    clips = []
    for i, img in enumerate(image_paths):
        clip = f"build/clip_{i}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-i", img,
                "-vf", f"scale=720:1280,zoompan=z='min(zoom+0.0015,1.15)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=720x1280:fps=30",
                "-t", f"{per_scene:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", clip,
            ],
            check=True,
        )
        clips.append(clip)

    concat_file = "build/concat.txt"
    with open(concat_file, "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
            "-i", audio_path, "-c:v", "libx264", "-c:a", "aac", "-shortest", out_path,
        ],
        check=True,
    )
    return out_path


def upload_to_youtube(video_path, title, description):
    privacy_status = os.getenv("YT_PRIVACY_STATUS", "private")
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
    )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": ["shorts", "roblox", "ai", "story"],
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    req = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=MediaFileUpload(video_path, chunksize=-1, resumable=True),
    )
    resp = req.execute()
    print("Uploaded Video ID:", resp["id"], "Privacy:", privacy_status)


if __name__ == "__main__":
    history = load_history()
    script = generate_script(history)
    print("Generated:", script["title"])

    asyncio.run(make_voice(script["narration"]))
    images = fetch_images(script["scenes"])
    video = build_video(images, "build/voice.mp3")

    if os.environ.get("YOUTUBE_REFRESH_TOKEN"):
        upload_to_youtube(video, script["title"], script["description"])

    history.append(script["title"])
    save_history(history)
