#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

video_path = Path(sys.argv[1] if len(sys.argv) > 1 else "out/short.mp4")
meta_path = Path(sys.argv[2] if len(sys.argv) > 2 else "out/short.json")
privacy = sys.argv[3] if len(sys.argv) > 3 else "unlisted"
if not video_path.exists():
    sys.exit(f"Missing video: {video_path}")
meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
creds = Credentials(
    token=None,
    refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
    token_uri="https://oauth2.googleapis.com/token",
    client_id=os.environ["YOUTUBE_CLIENT_ID"],
    client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
    scopes=["https://www.googleapis.com/auth/youtube.upload"],
)
yt = build("youtube", "v3", credentials=creds)
body = {
    "snippet": {
        "title": str(meta.get("title", video_path.stem))[:100],
        "description": str(meta.get("description", "#shorts")),
        "tags": list(meta.get("tags", ["shorts"]))[:15],
        "categoryId": "24",
    },
    "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
}
media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=1024 * 1024, resumable=True)
req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
resp = None
while resp is None:
    _, resp = req.next_chunk()
print("UPLOADED_VIDEO_ID:", resp.get("id"))
