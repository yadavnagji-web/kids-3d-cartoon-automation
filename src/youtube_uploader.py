"""YouTube Data API v3 OAuth uploader with COPPA & synthetic media flags."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import Config
from src.quota_manager import QuotaManager
from src.story_generator import StoryPackage

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class YouTubeUploader:
    """Uploads generated videos and thumbnails to YouTube via OAuth 2.0."""

    def __init__(self, config: Config, quota_manager: QuotaManager) -> None:
        self.config = config
        self.quota_manager = quota_manager

    def get_authenticated_service(self) -> Any:
        creds: Credentials | None = None
        token_path = self.config.youtube_token_file
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not self.config.youtube_client_secrets.exists():
                    raise FileNotFoundError(
                        f"OAuth client secrets not found at {self.config.youtube_client_secrets}"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.config.youtube_client_secrets), SCOPES
                )
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json(), encoding="utf-8")

        return build("youtube", "v3", credentials=creds)

    def upload(
        self,
        video_path: Path,
        thumbnail_path: Path,
        story: StoryPackage,
        dry_run: bool = False,
    ) -> str:
        """Upload video and thumbnail. Returns YouTube video ID."""
        if dry_run:
            return f"dry_run_{video_path.stem}"

        if not self.quota_manager.can_afford(1650):
            raise RuntimeError("Insufficient YouTube API quota remaining today for upload.")

        youtube = self.get_authenticated_service()

        body = {
            "snippet": {
                "title": story.title[:100],
                "description": story.description[:5000],
                "tags": story.tags[:15],
                "categoryId": "1",  # Film & Animation
            },
            "status": {
                "privacyStatus": self.config.youtube_privacy_status,
                "selfDeclaredMadeForKids": self.config.youtube_made_for_kids,
                "containsSyntheticMedia": self.config.youtube_contains_synthetic_media,
            },
        }

        media = MediaFileUpload(str(video_path), chunksize=1024 * 1024 * 4, resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

        response = None
        while response is None:
            _, response = request.next_chunk()

        video_id = response["id"]
        self.quota_manager.record_usage("videos.insert")

        if thumbnail_path.exists() and self.quota_manager.can_afford(50):
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(thumbnail_path)),
            ).execute()
            self.quota_manager.record_usage("thumbnails.set")

        return video_id
