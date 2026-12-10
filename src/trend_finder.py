"""YouTube Data API v3 viral video finder for kids 3D cartoon niches."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from googleapiclient.discovery import build

from config import Config
from src.quota_manager import QuotaManager


@dataclass
class ViralVideoIdea:
    video_id: str
    title: str
    description: str
    tags: list[str]
    channel_title: str
    view_count: int
    published_at: str
    niche: str
    viral_score: float


FALLBACK_IDEAS = [
    ViralVideoIdea(
        video_id="fallback_001",
        title="The Little Brave Squirrel Who Shared His Acorns - 3D Kids Moral Story",
        description="A heartwarming 3D cartoon story about sharing and kindness in the forest.",
        tags=["3d cartoon", "kids story", "moral story", "bedtime story", "kindness"],
        channel_title="Demo Kids Channel",
        view_count=150000,
        published_at="2026-12-01T00:00:00Z",
        niche="3d kids bedtime story",
        viral_score=15000.0,
    ),
    ViralVideoIdea(
        video_id="fallback_002",
        title="Bobo the Baby Elephant Learns Patience - 3D Animated Story for Kids",
        description="A cute 3D baby elephant learns why patience brings the sweetest rewards.",
        tags=["baby elephant", "3d animation", "kids moral story", "pixar style", "children"],
        channel_title="Demo Kids Channel",
        view_count=220000,
        published_at="2026-12-02T00:00:00Z",
        niche="3d cartoon moral story for kids",
        viral_score=22000.0,
    ),
]


class TrendFinder:
    """Finds viral kids 3D cartoon videos on YouTube and scores them."""

    def __init__(self, config: Config, quota_manager: QuotaManager, oauth_service: Any = None) -> None:
        self.config = config
        self.quota_manager = quota_manager
        self.oauth_service = oauth_service

    def _get_service(self) -> Any:
        if self.config.youtube_api_key and "your_youtube" not in self.config.youtube_api_key:
            return build("youtube", "v3", developerKey=self.config.youtube_api_key)
        if self.oauth_service is not None:
            return self.oauth_service
        raise ValueError("Neither YOUTUBE_API_KEY nor OAuth service is configured.")

    def find_viral_ideas(
        self,
        niches: list[str] | None = None,
        max_results_per_niche: int = 10,
        days_back: int = 30,
        dry_run: bool = False,
    ) -> list[ViralVideoIdea]:
        """Search YouTube for recent high-performing videos in target niches."""
        niches = niches or self.config.target_niches
        has_api_key = bool(self.config.youtube_api_key) and "your_youtube" not in self.config.youtube_api_key
        if dry_run or (not has_api_key and self.oauth_service is None):
            return [
                idea for idea in FALLBACK_IDEAS if not self.quota_manager.is_source_processed(idea.video_id)
            ] or FALLBACK_IDEAS

        youtube = self._get_service()
        published_after = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ideas: list[ViralVideoIdea] = []

        for niche in niches:
            if not self.quota_manager.can_afford(101):
                break

            search_resp = (
                youtube.search()
                .list(
                    q=niche,
                    part="id,snippet",
                    type="video",
                    order="viewCount",
                    publishedAfter=published_after,
                    maxResults=max_results_per_niche,
                    safeSearch="strict",
                )
                .execute()
            )
            self.quota_manager.record_usage("search.list")

            video_ids = [
                item["id"]["videoId"]
                for item in search_resp.get("items", [])
                if item.get("id", {}).get("videoId")
                and not self.quota_manager.is_source_processed(item["id"]["videoId"])
            ]
            if not video_ids:
                continue

            videos_resp = (
                youtube.videos()
                .list(part="snippet,statistics", id=",".join(video_ids))
                .execute()
            )
            self.quota_manager.record_usage("videos.list")

            for item in videos_resp.get("items", []):
                snippet = item.get("snippet", {})
                stats = item.get("statistics", {})
                views = int(stats.get("viewCount", 0))
                pub_str = snippet.get("publishedAt", published_after)
                pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                age_days = max(1.0, (datetime.now(timezone.utc) - pub_dt).total_seconds() / 86400.0)
                score = views / age_days

                ideas.append(
                    ViralVideoIdea(
                        video_id=item["id"],
                        title=snippet.get("title", ""),
                        description=snippet.get("description", "")[:500],
                        tags=snippet.get("tags", [])[:15],
                        channel_title=snippet.get("channelTitle", ""),
                        view_count=views,
                        published_at=pub_str,
                        niche=niche,
                        viral_score=round(score, 2),
                    )
                )

        ideas.sort(key=lambda x: x.viral_score, reverse=True)
        return ideas
