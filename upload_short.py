import urllib.parse
import urllib.request
from googleapiclient.errors import ResumableUploadError
import json
import os
import sys
from pathlib import Path

import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def get_youtube_client():
    client_id = os.environ["YOUTUBE_CLIENT_ID"].strip()
    client_secret = os.environ["YOUTUBE_CLIENT_SECRET"].strip()
    refresh_token = os.environ["YOUTUBE_REFRESH_TOKEN"].strip()

    token_resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    token_resp.raise_for_status()
    token_data = token_resp.json()
    access_token = token_data["access_token"]
    granted_scope = token_data.get("scope", "")
    print(f"[oauth] granted scope: {granted_scope or '(none returned)'}")
    if "youtube.force-ssl" not in granted_scope:
        try:
            info = requests.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"access_token": access_token},
                timeout=15,
            ).json()
            print(f"[oauth] tokeninfo scope: {info.get('scope', '(unknown)')}")
        except Exception as exc:
            print(f"[warn] tokeninfo check failed: {exc}")

    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.force-ssl"],
    )
    return build("youtube", "v3", credentials=creds)


def build_cta_comment(series: str, ep: int, champ: str, power: str) -> str:
    if series == "in_this_world":
        return (
            f"In This World #{ep} is live! Drop YOUR wild rule + power (fire/ice/giant/tiny/ghost/magnet/sword) "
            "and it could enter the next episode."
        )
    return (
        f"Ep #{ep} winner: {champ} [{power.upper()}]! Comment your fighter name + power "
        "to battle in the next Arena Short."
    )


def generate_reply_with_gemini(comment_text: str, series: str, ep: int) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = (os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip()
    fallback = f"Locked in for Ep #{ep + 1}! Drop a power too (fire/ice/giant/tiny/ghost/magnet/sword)."
    if not api_key:
        return fallback
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        prompt = (
            f"Reply in 1 short hype sentence (<=140 chars) to this YouTube Shorts comment "
            f"for {series} Ep #{ep}, inviting them to comment their fighter/rule for next episode: {comment_text}"
        )
        r = requests.post(url, params={"key": api_key}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=15)
        r.raise_for_status()
        parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
        reply = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        return reply[:220] if reply else fallback
    except Exception:
        return fallback


def post_cta_and_replies(youtube, video_id: str, channel_id: str, series: str, ep: int, champ: str, power: str) -> None:
    if not video_id:
        return
    try:
        cta = build_cta_comment(series, ep, champ, power)
        youtube.commentThreads().insert(
            part="snippet",
            body={
                "snippet": {
                    "channelId": channel_id or "",
                    "videoId": video_id,
                    "topLevelComment": {"snippet": {"textOriginal": cta}},
                }
            },
        ).execute()
        print(f"Posted CTA comment on {video_id}")
    except Exception as exc:
        print(f"[warn] CTA comment failed: {exc}")

    if not channel_id:
        return

    replied_path = Path("memory/replied_comments.json")
    try:
        replied = json.loads(replied_path.read_text(encoding="utf-8")) if replied_path.exists() else []
        if not isinstance(replied, list): replied = []
    except Exception:
        replied = []
    replied_set = set(replied if isinstance(replied, list) else [])

    try:
        threads = youtube.commentThreads().list(
            part="snippet",
            allThreadsRelatedToChannelId=channel_id,
            maxResults=10,
            order="time",
        ).execute()
        replies_sent = 0
        for item in threads.get("items", []):
            if replies_sent >= 3:
                break
            thread_id = item.get("id")
            top = item.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
            author_channel = (top.get("authorChannelId") or {}).get("value", "")
            text = (top.get("textOriginal") or "").strip()
            if not thread_id or thread_id in replied_set or not text or author_channel == channel_id:
                continue
            reply_text = generate_reply_with_gemini(text, series, ep)
            youtube.comments().insert(
                part="snippet",
                body={"snippet": {"parentId": thread_id, "textOriginal": reply_text}},
            ).execute()
            replied_set.add(thread_id)
            replies_sent += 1
            print(f"Replied to comment thread {thread_id}")
        replied_path.write_text(json.dumps(sorted(replied_set)[-500:], indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        print(f"[warn] comment reply bot skipped/failed: {exc}")


def _upload_slot(youtube, video_path: Path, ep: int, series: str, champ: str, power: str, comments_used: int, privacy_status: str) -> str:
    if series == "in_this_world":
        title = f"In This World #{ep}: {champ} [{power.upper()}] #Shorts"[:100]
    elif series == "story":
        title = f"Block Story #{ep}: {champ} #Shorts"[:100]
    elif series == "pipeline":
        title = f"CNS Trend #{ep}: {champ} #Shorts"[:100]
    else:
        title = f"Ep #{ep}: {champ} [{power.upper()}] Wins Comment Arena! #Shorts"[:100]

    description = (
        f"Series: {series} | Episode #{ep}\n"
        f"Highlight: {champ} ({power}) | Comments mapped: {comments_used}\n"
        "Drop a comment with your fighter name, block rule, or plot twist for the next Short!\n"
        "#Shorts #ArenaBattle #RobloxStory #InThisWorld"
    )
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["Shorts", "ArenaBattle", "RobloxStory", "InThisWorld", series, power],
            "categoryId": "24",
        },
        "status": {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        try:
            _, resp = req.next_chunk()
        except ResumableUploadError as e:
            msg = str(e)
            if "uploadLimitExceeded" in msg:
                print(f"[warn] YouTube uploadLimitExceeded for {series} ({video_path}); skipping remaining upload")
                return ""
            raise
    vid = resp.get("id", "")
    print(f"Uploaded Video ID: {vid} Series: {series} Privacy: {privacy_status}")
    return vid


def refresh_history_metrics(history_path: Path, api_key: str) -> None:
    if not api_key or not history_path.exists():
        return
    try:
        rows = json.loads(history_path.read_text(encoding="utf-8"))
    except Exception:
        return
    if not isinstance(rows, list):
        return
    ids = [str(r.get("video_id", "")).strip() for r in rows if str(r.get("video_id", "")).strip()]
    ids = list(dict.fromkeys(ids))[-40:]
    if not ids:
        return
    url = (
        "https://www.googleapis.com/youtube/v3/videos"
        f"?part=statistics&id={urllib.parse.quote(','.join(ids))}&key={urllib.parse.quote(api_key)}"
    )
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        print(f"[warn] metrics refresh skipped: {exc}")
        return
    stats_map = {
        item.get("id", ""): item.get("statistics", {})
        for item in payload.get("items", [])
        if isinstance(item, dict)
    }
    changed = False
    for r in rows:
        vid = str(r.get("video_id", "")).strip()
        if vid in stats_map:
            st = stats_map[vid]
            r["metrics"] = {
                "views": int(st.get("viewCount", 0) or 0),
                "likes": int(st.get("likeCount", 0) or 0),
                "comments": int(st.get("commentCount", 0) or 0),
            }
            changed = True
    if changed:
        history_path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

def main():
    default_video = Path(os.environ.get("VIDEO_PATH", "out/video.mp4"))
    state_path = Path(os.environ.get("STATE_PATH", "memory/state.json"))
    channel_id = os.environ.get("CHANNEL_ID", "").strip()
    privacy_status = (os.environ.get("PRIVACY_STATUS") or "private").strip().lower()
    if privacy_status not in {"public", "unlisted", "private"}:
        privacy_status = "private"

    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = state.get("episode", 1)
    comments_used = state.get("comments_used", 0)
    dual_enabled = os.environ.get("DUAL_UPLOAD", "true").lower() == "true"
    batch = state.get("dual_batch") if (dual_enabled and isinstance(state.get("dual_batch"), list) and state.get("dual_batch")) else [
        {
            "slot": 1,
            "series": state.get("series", "arena"),
            "champion": state.get("champion", "Champion"),
            "power": state.get("power", "arena"),
            "video_path": str(default_video),
        }
    ]

    youtube = get_youtube_client()
    history_path = Path("history.json")
    try:
        history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
        if not isinstance(history, list):
            history = []
    except Exception:
        history = []

    first_vid = ""
    first_item = batch[0]
    for item in batch:
        vpath = Path(item.get("video_path", str(default_video)))
        if not vpath.exists():
            print(f"[warn] missing {vpath}, skipping slot")
            continue
        series = str(item.get("series", "arena"))
        champ = str(item.get("champion", "Champion"))
        power = str(item.get("power", "arena"))
        vid = _upload_slot(youtube, vpath, ep, series, champ, power, comments_used, privacy_status)
        slot_utc = os.environ.get("SCHEDULE_SLOT_UTC", "manual")
        if vid:
            if not first_vid:
                first_vid = vid
            history.append({
                "episode": ep,
                "series": series,
                "video_id": vid,
                "champion": champ,
                "power": power,
                "slot_utc": slot_utc,
                "privacy": privacy_status,
            })
        else:
            print(f"[info] skipped history entry for {series} ep={ep} (empty video_id)")

    if not first_vid:
        sys.exit(1)

    if os.environ.get("ENABLE_COMMENT_BOT", "true").lower() == "true":
        try:
            post_cta_and_replies(
                youtube, first_vid, channel_id,
                str(first_item.get("series", "arena")), ep,
                str(first_item.get("champion", "Champion")),
                str(first_item.get("power", "arena")),
            )
        except Exception as exc:
            print(f"[warn] comment bot non-fatal error: {exc}")

    history_path.write_text(json.dumps(history[-150:], indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
