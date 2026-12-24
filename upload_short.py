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
    replied = json.loads(replied_path.read_text(encoding="utf-8")) if replied_path.exists() else []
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


def main():
    video_path = Path(os.environ.get("VIDEO_PATH", "out/video.mp4"))
    state_path = Path(os.environ.get("STATE_PATH", "memory/state.json"))
    channel_id = os.environ.get("CHANNEL_ID", "").strip()
    privacy_status = (os.environ.get("PRIVACY_STATUS") or "public").strip().lower()
    if privacy_status not in {"public", "unlisted", "private"}:
        privacy_status = "public"

    if not video_path.exists():
        print(f"[error] missing {video_path}")
        sys.exit(1)

    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = state.get("episode", 1)
    series = state.get("series", "arena")
    champ = state.get("champion", "Champion")
    power = state.get("power", "arena")
    comments_used = state.get("comments_used", 0)

    if series == "in_this_world":
        title = f"In This World #{ep}: {champ} [{power.upper()}] #Shorts"[:100]
    elif series == "pipeline":
        title = f"CNS Trend #{ep}: {champ} #Shorts"[:100]
    else:
        title = f"Ep #{ep}: {champ} [{power.upper()}] Wins Comment Arena! #Shorts"[:100]

    description = (
        f"Series: {series} | Episode #{ep}\n"
        f"Highlight: {champ} ({power}) | Comments mapped: {comments_used}\n"
        "Drop a comment with your fighter name & power for the next Short!\n"
        "#Shorts #ArenaBattle #InThisWorld #CommentBattle"
    )

    youtube = get_youtube_client()
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["Shorts", "ArenaBattle", "InThisWorld", series, power],
            "categoryId": "24",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    video_id = response.get("id", "")
    print(f"Uploaded Video ID: {video_id} Series: {series} Privacy: {privacy_status}")

    if os.environ.get("ENABLE_COMMENT_BOT", "true").lower() == "true":
        try:
            post_cta_and_replies(youtube, video_id, channel_id, series, ep, champ, power)
        except Exception as exc:
            print(f"[warn] comment bot non-fatal error: {exc}")

    history_path = Path("history.json")
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    if not isinstance(history, list):
        history = []
    history.append({"episode": ep, "series": series, "video_id": video_id, "champion": champ, "privacy": privacy_status})
    history_path.write_text(json.dumps(history[-100:], indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
