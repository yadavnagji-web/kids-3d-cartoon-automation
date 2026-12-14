"""YouTube Data API v3 OAuth uploader with full metadata, COPPA, synthetic media, & cloud env support."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import Config
from src.quota_manager import COST_PER_UPLOAD, QuotaManager
from src.story_generator import StoryPackage

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def _sanitize_tags(tags: list[str], max_total_chars: int = 470) -> list[str]:
    """Ensure YouTube tags conform to the 500-char limit and have no invalid angle brackets."""
    clean: list[str] = []
    seen: set[str] = set()
    used_chars = 0
    for raw in tags:
        t = re.sub(r"[<>]", "", str(raw)).strip()
        if not t or t.lower() in seen:
            continue
        cost = len(t) + (2 if clean else 0)
        if used_chars + cost > max_total_chars:
            break
        seen.add(t.lower())
        clean.append(t)
        used_chars += cost
    return clean


class YouTubeUploader:
    """Uploads generated videos, thumbnails, & full compliance metadata to YouTube via OAuth 2.0."""

    def __init__(self, config: Config, quota_manager: QuotaManager) -> None:
        self.config = config
        self.quota_manager = quota_manager

    def _hydrate_credentials_from_env(self) -> None:
        """Allow cloud runners (e.g. GitHub Actions) to supply credentials via secret env vars."""
        secrets_env = os.getenv("YOUTUBE_CLIENT_SECRETS_JSON", "").strip()
        if secrets_env and not self.config.youtube_client_secrets.exists():
            self.config.youtube_client_secrets.parent.mkdir(parents=True, exist_ok=True)
            self.config.youtube_client_secrets.write_text(secrets_env, encoding="utf-8")

        token_env = os.getenv("YOUTUBE_TOKEN_JSON", "").strip()
        if token_env and not self.config.youtube_token_file.exists():
            self.config.youtube_token_file.parent.mkdir(parents=True, exist_ok=True)
            self.config.youtube_token_file.write_text(token_env, encoding="utf-8")

    def get_authenticated_service(self) -> Any:
        self._hydrate_credentials_from_env()
        creds: Credentials | None = None
        token_path = self.config.youtube_token_file
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if os.getenv("CI", "").lower() == "true":
                    raise RuntimeError(
                        "YouTube OAuth credentials are missing or expired in CI. "
                        "Add valid YOUTUBE_CLIENT_SECRETS_JSON and YOUTUBE_TOKEN_JSON to GitHub Actions Secrets."
                    )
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
        category_id: str = "",
    ) -> str:
        """Upload video, thumbnail, and full YouTube metadata. Returns YouTube video ID."""
        if dry_run:
            return f"dry_run_{video_path.stem}"

        if not self.quota_manager.can_afford(COST_PER_UPLOAD):
            raise RuntimeError("Insufficient YouTube API quota remaining today for upload.")

        youtube = self.get_authenticated_service()
        resolved_cat = category_id or self.config.youtube_category_id or "1"
        lang = self.config.youtube_default_language or self.config.story_language or "hi"

        body = {
            "snippet": {
                "title": re.sub(r"[<>]", "", story.title)[:100],
                "description": story.description[:5000],
                "tags": _sanitize_tags(story.tags),
                "categoryId": resolved_cat,
                "defaultLanguage": lang,
                "defaultAudioLanguage": lang,
            },
            "status": {
                "privacyStatus": self.config.youtube_privacy_status,
                "selfDeclaredMadeForKids": self.config.youtube_made_for_kids,
                "containsSyntheticMedia": self.config.youtube_contains_synthetic_media,
                "license": "youtube",
                "embeddable": True,
                "publicStatsViewable": True,
            },
        }

        media = MediaFileUpload(str(video_path), chunksize=1024 * 1024 * 4, resumable=True)
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
            notifySubscribers=True,
        )

        response = None
        retries = 0
        while response is None:
            try:
                _, response = request.next_chunk()
            except Exception as exc:
                retries += 1
                if retries > 3:
                    raise
                print(f"Upload chunk retry {retries}/3 after transient error: {exc}")
                time.sleep(3 * retries)

        video_id = response["id"]
        self.quota_manager.record_usage("videos.insert")

        if thumbnail_path.exists() and self.quota_manager.can_afford(50):
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(thumbnail_path)),
            ).execute()
            self.quota_manager.record_usage("thumbnails.set")

        if self.config.youtube_playlist_id and self.quota_manager.can_afford(50):
            try:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": self.config.youtube_playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": video_id},
                        }
                    },
                ).execute()
                self.quota_manager.record_usage("playlistItems.insert")
            except Exception as exc:
                print(f"Optional playlist add skipped ({exc}).")

        return video_id
