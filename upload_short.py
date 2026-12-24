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
        "[https://oauth2.googleapis.com/token](https://oauth2.googleapis.com/token)",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    token_resp.raise_for_status()
    access_token = token_resp.json()["access_token"]

    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="[https://oauth2.googleapis.com/token](https://oauth2.googleapis.com/token)",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["[https://www.googleapis.com/auth/youtube.upload](https://www.googleapis.com/auth/youtube.upload)"],
    )
    return build("youtube", "v3", credentials=creds)


def main():
    video_path = Path(os.environ.get("VIDEO_PATH", "out/video.mp4"))
    state_path = Path(os.environ.get("STATE_PATH", "memory/state.json"))
    privacy_status = (os.environ.get("PRIVACY_STATUS") or "public").strip().lower()
    if privacy_status not in {"public", "unlisted", "private"}:
        privacy_status = "public"

    if not video_path.exists():
        print(f"[error] missing {video_path}")
        sys.exit(1)

    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    ep = state.get("episode", 1)
    champ = state.get("champion", "Champion")
    power = state.get("power", "arena")
    comments_used = state.get("comments_used", 0)

    title = f"Ep #{ep}: {champ} [{power.upper()}] Wins Comment Arena! #Shorts"[:100]
    description = (
        f"Episode #{ep} comment-powered ball battle.\n"
        f"Winner: {champ} ({power}) | Comments mapped: {comments_used}\n"
        "Drop a comment to enter the next arena battle!\n"
        "#Shorts #ArenaBattle #CommentBattle"
    )

    youtube = get_youtube_client()
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": ["Shorts", "ArenaBattle", "CommentBattle", power],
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
    print(f"Uploaded Video ID: {video_id} Privacy: {privacy_status}")

    history_path = Path("history.json")
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    if not isinstance(history, list):
        history = []
    history.append({"episode": ep, "video_id": video_id, "champion": champ, "privacy": privacy_status})
    history_path.write_text(json.dumps(history[-100:], indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
