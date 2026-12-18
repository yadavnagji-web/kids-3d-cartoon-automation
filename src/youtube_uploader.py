"""YouTube Data API v3 OAuth uploader with full metadata, COPPA, synthetic media, & cloud env support."""

from __future__ import annotations

import json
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
    "https://www.googleapis.com/auth/youtube.force-ssl",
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
            try:
                saved_scopes = set(json.loads(token_path.read_text(encoding="utf-8")).get("scopes") or [])
            except Exception:
                saved_scopes = set()
            if saved_scopes and not set(SCOPES).issubset(saved_scopes) and os.getenv("CI", "").lower() != "true":
                creds = None
            else:
                creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                except Exception:
                    if os.getenv("CI", "").lower() == "true":
                        raise
                    creds = None
            if not creds or not creds.valid:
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

        if self.quota_manager.can_afford(50):
            is_short = (
                self.config.video_format == "shorts"
                or "#shorts" in story.title.lower()
            )
            self._add_video_to_playlist(youtube, video_id, is_short=is_short)

        return video_id

    def _resolve_or_create_playlist(self, youtube: Any, is_short: bool = False) -> str | None:
        """Find an existing Kidshome playlist on the channel or create one automatically."""
        target_title = (
            "Kidshome Kids Drawing & 3D Shorts 🎨"
            if is_short
            else "Kidshome Kids Drawing & 3D Cartoon Videos 🎨"
        )
        fallback_match = "shorts" if is_short else "drawing"

        if self.quota_manager.can_afford(1):
            try:
                pl_resp = youtube.playlists().list(part="snippet", mine=True, maxResults=25).execute()
                self.quota_manager.record_usage("playlists.list")
                items = pl_resp.get("items", [])
                for item in items:
                    title = item.get("snippet", {}).get("title", "")
                    if title.lower() == target_title.lower():
                        return item["id"]
                for item in items:
                    title = item.get("snippet", {}).get("title", "").lower()
                    if fallback_match in title or "kidshome" in title:
                        return item["id"]
            except Exception as exc:
                print(f"Playlist lookup skipped ({exc}).")

        if self.quota_manager.can_afford(50):
            try:
                created = (
                    youtube.playlists()
                    .insert(
                        part="snippet,status",
                        body={
                            "snippet": {
                                "title": target_title,
                                "description": "Auto-curated kids drawing, coloring, and 3D cartoon videos by Kidshome.",
                                "defaultLanguage": self.config.youtube_default_language or "hi",
                            },
                            "status": {"privacyStatus": self.config.youtube_privacy_status or "public"},
                        },
                    )
                    .execute()
                )
                self.quota_manager.record_usage("playlists.insert")
                new_id = created.get("id")
                print(f"Created YouTube playlist '{target_title}' ({new_id}).", flush=True)
                return new_id
            except Exception as exc:
                print(f"Auto playlist creation failed ({exc}).")
        return None

    def _add_video_to_playlist(self, youtube: Any, video_id: str, is_short: bool = False) -> str | None:
        """Add uploaded video to configured playlist, or auto-find/create one if missing/invalid."""
        playlist_id = (self.config.youtube_playlist_id or "").strip()
        tried_configured = False

        if playlist_id:
            tried_configured = True
            try:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": video_id},
                        }
                    },
                ).execute()
                self.quota_manager.record_usage("playlistItems.insert")
                print(f"Added video {video_id} to playlist {playlist_id}.", flush=True)
                return playlist_id
            except Exception as exc:
                err_str = str(exc)
                if "insufficientPermissions" in err_str or "403" in err_str:
                    print(
                        "Playlist add skipped: token lacks youtube.force-ssl scope. "
                        "Re-run `python main.py --auth-only` and update YOUTUBE_TOKEN_JSON secret.",
                        flush=True,
                    )
                    return None
                print(f"Configured playlist '{playlist_id}' failed ({exc}); resolving channel playlist...", flush=True)

        resolved_id = self._resolve_or_create_playlist(youtube, is_short=is_short)
        if not resolved_id or (tried_configured and resolved_id == playlist_id):
            return None

        if self.quota_manager.can_afford(50):
            try:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": resolved_id,
                            "resourceId": {"kind": "youtube#video", "videoId": video_id},
                        }
                    },
                ).execute()
                self.quota_manager.record_usage("playlistItems.insert")
                print(f"Added video {video_id} to playlist {resolved_id}.", flush=True)
                return resolved_id
            except Exception as exc:
                print(f"Playlist insert into {resolved_id} failed ({exc}).", flush=True)
        return None
