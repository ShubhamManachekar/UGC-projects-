"""Real YouTube Shorts upload via the YouTube Data API v3 (resumable upload, OAuth)."""
from __future__ import annotations

from pathlib import Path

from .. import config
from ..models import ContentItem
from ..registry import register
from .base import Publisher

_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


@register("publisher", "youtube_data")
class YouTubeDataPublisher(Publisher):
    def publish(self, item: ContentItem) -> str:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        creds = _get_credentials()
        yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

        sc = item.script
        title = (sc.youtube_title if sc and sc.youtube_title else (sc.hook if sc else "Short"))[:100]
        desc = (sc.youtube_description if sc and sc.youtube_description else (sc.caption if sc else ""))
        tags = (sc.youtube_tags if sc and sc.youtube_tags else (sc.hashtags if sc else []))
        if "#Shorts" not in desc:
            desc = f"{desc}\n#Shorts"

        body = {
            "snippet": {"title": title, "description": desc, "tags": [t.lstrip('#') for t in tags]},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
        }
        media = MediaFileUpload(str(Path(item.final_video)), chunksize=-1, resumable=True)
        request = yt.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            _, response = request.next_chunk()
        return f"yt:{response['id']}"


def _get_credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    token_path = config.home() / config.require_env("YOUTUBE_TOKEN_CACHE")
    secrets_path = config.home() / config.require_env("YOUTUBE_CLIENT_SECRETS")

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), _SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), _SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json())
    return creds
