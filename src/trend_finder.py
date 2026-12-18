"""YouTube Data API v3 viral video finder with quota-safe search and channel upload dedup."""

from __future__ import annotations

import math
import re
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
    like_count: int = 0
    comment_count: int = 0
    is_short: bool = False


def _extract_hashtags(text: str) -> list[str]:
    """Extract clean hashtag keywords (without '#') from a video description."""
    found = re.findall(r"#([A-Za-z0-9_\u0900-\u097F]{2,40})", text or "")
    seen: set[str] = set()
    result: list[str] = []
    for tag in found:
        low = tag.lower()
        if low not in seen:
            seen.add(low)
            result.append(tag)
    return result


def _compute_viral_score(views: int, likes: int, comments: int, age_days: float) -> float:
    """Rank videos by view velocity, engagement rate, and total viral reach."""
    view_velocity = views / max(1.0, age_days)
    engagement_ratio = (likes + comments * 5) / max(1, views)
    engagement_bonus = 1.0 + min(0.75, engagement_ratio * 12.0)
    scale_bonus = 1.0 + min(1.0, math.log10(max(10, views)) / 7.0)
    return round(view_velocity * engagement_bonus * scale_bonus, 2)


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

DRAWING_FALLBACK_IDEAS = [
    ViralVideoIdea("draw_fb_house", "How to Draw a Cute House and Fill Colors for Kids", "Draw house & colors", ["draw house", "kids drawing", "learn colors"], "Kidshome", 320000, "2026-12-01T00:00:00Z", "how to draw and color for kids", 32000.0),
    ViralVideoIdea("draw_fb_car", "How to Draw a Cute Toy Car and Color It for Kids", "Draw car & colors", ["draw car", "vehicle drawing", "learn colors"], "Kidshome", 300000, "2026-12-02T00:00:00Z", "how to draw and color for kids", 30000.0),
    ViralVideoIdea("draw_fb_flower", "How to Draw a Smiling Flower in Pot and Fill Colors", "Draw flower & colors", ["draw flower", "kids art", "learn colors"], "Kidshome", 290000, "2026-12-03T00:00:00Z", "kids drawing and coloring step by step", 29000.0),
    ViralVideoIdea("draw_fb_butterfly", "How to Draw a Rainbow Butterfly & Fill Colors for Kids", "Draw butterfly & colors", ["draw butterfly", "rainbow coloring", "learn colors"], "Kidshome", 280000, "2026-12-04T00:00:00Z", "kids drawing and coloring step by step", 28000.0),
    ViralVideoIdea("draw_fb_rocket", "How to Draw a Space Rocket Ship and Color It for Kids", "Draw rocket & colors", ["draw rocket", "space drawing", "learn colors"], "Kidshome", 270000, "2026-12-05T00:00:00Z", "how to draw and color for kids", 27000.0),
    ViralVideoIdea("draw_fb_apple", "How to Draw and Color a Smiling Red Apple for Kids", "Draw apple & colors", ["draw apple", "fruit coloring", "learn colors"], "Kidshome", 260000, "2026-12-06T00:00:00Z", "how to draw and color for kids", 26000.0),
    ViralVideoIdea("draw_fb_ice_cream", "How to Draw an Ice Cream Cone and Fill Colors for Kids", "Draw ice cream & colors", ["draw ice cream", "coloring book", "learn colors"], "Kidshome", 250000, "2026-12-07T00:00:00Z", "kids drawing and coloring step by step", 25000.0),
    ViralVideoIdea("draw_fb_umbrella", "How to Draw a Rainbow Umbrella and Fill Colors for Kids", "Draw umbrella & colors", ["draw umbrella", "rainy day drawing", "learn colors"], "Kidshome", 240000, "2026-12-08T00:00:00Z", "how to draw and color for kids", 24000.0),
    ViralVideoIdea("draw_fb_rainbow", "How to Draw a Colorful Rainbow & Sun for Kids", "Draw rainbow & colors", ["draw rainbow", "kids drawing", "learn colors"], "Kidshome", 230000, "2026-12-09T00:00:00Z", "how to draw and color for kids", 23000.0),
    ViralVideoIdea("draw_fb_fish", "How to Draw a Cute Little Fish and Fill Colors for Kids", "Draw fish & colors", ["draw fish", "ocean coloring", "learn colors"], "Kidshome", 220000, "2026-12-10T00:00:00Z", "how to draw and color for kids", 22000.0),
    ViralVideoIdea("draw_fb_cupcake", "How to Draw a Smiling Cupcake and Fill Colors for Kids", "Draw cupcake & colors", ["draw cupcake", "sweet coloring", "learn colors"], "Kidshome", 210000, "2026-12-11T00:00:00Z", "kids drawing and coloring step by step", 21000.0),
    ViralVideoIdea("draw_fb_sailboat", "How to Draw a Sailboat on Waves and Color It for Kids", "Draw boat & colors", ["draw boat", "ship drawing", "learn colors"], "Kidshome", 200000, "2026-12-11T00:00:00Z", "how to draw and color for kids", 20000.0),
    ViralVideoIdea("draw_fb_mango", "How to Draw a Juicy Mango and Fill Yellow Color for Kids", "Draw mango & colors", ["draw mango", "fruit drawing", "learn colors"], "Kidshome", 190000, "2026-12-11T00:00:00Z", "how to draw and color for kids", 19000.0),
    ViralVideoIdea("draw_fb_moon", "How to Draw a Smiling Moon & Star and Color It", "Draw moon & star", ["draw moon", "draw star", "learn colors"], "Kidshome", 180000, "2026-12-11T00:00:00Z", "how to draw and color for kids", 18000.0),
    ViralVideoIdea("draw_fb_tree", "How to Draw an Apple Tree and Fill Green Color for Kids", "Draw tree & apples", ["draw tree", "nature drawing", "learn colors"], "Kidshome", 170000, "2026-12-11T00:00:00Z", "how to draw and color for kids", 17000.0),
]


class TrendFinder:
    """Finds viral kids videos on YouTube, scores them, and prevents channel repeats."""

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

    def _fetch_recent_channel_titles(self) -> set[str]:
        """Fetch recent uploaded titles from the authenticated channel (2 quota units) for cloud dedup."""
        if self.oauth_service is None or not self.quota_manager.can_afford(2):
            return set()
        try:
            ch_resp = self.oauth_service.channels().list(part="contentDetails", mine=True).execute()
            self.quota_manager.record_usage("channels.list")
            items = ch_resp.get("items", [])
            if not items:
                return set()
            uploads_id = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
            if not uploads_id:
                return set()
            pl_resp = (
                self.oauth_service.playlistItems()
                .list(part="snippet", playlistId=uploads_id, maxResults=50)
                .execute()
            )
            self.quota_manager.record_usage("playlistItems.list")
            return {
                it.get("snippet", {}).get("title", "").lower().strip()
                for it in pl_resp.get("items", [])
                if it.get("snippet", {}).get("title")
            }
        except Exception as exc:
            print(f"Channel upload history check skipped ({exc}).")
            return set()

    def find_viral_ideas(
        self,
        niches: list[str] | None = None,
        max_results_per_niche: int = 25,
        days_back: int = 90,
        dry_run: bool = False,
        content_mode: str = "story",
    ) -> list[ViralVideoIdea]:
        """Search YouTube for the most viral recent videos/Shorts in target niches."""
        default_niches = (
            self.config.drawing_niches if content_mode == "draw_color" else self.config.target_niches
        )
        niches = niches or default_niches
        fallback_pool = DRAWING_FALLBACK_IDEAS if content_mode == "draw_color" else FALLBACK_IDEAS
        is_shorts = self.config.video_format == "shorts"

        has_api_key = bool(self.config.youtube_api_key) and "your_youtube" not in self.config.youtube_api_key
        if dry_run or (not has_api_key and self.oauth_service is None):
            fresh = [
                idea
                for idea in fallback_pool
                if not self.quota_manager.is_source_processed(idea.video_id, include_dry_run=False)
            ]
            return fresh or fallback_pool

        recent_titles = self._fetch_recent_channel_titles()
        youtube = self._get_service()
        published_after = (datetime.now(timezone.utc) - timedelta(days=days_back)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ideas: list[ViralVideoIdea] = []

        # Pick 1 rotating niche + 1 viral Hindi/Shorts boost niche if quota allows, else 1 niche
        day_idx = datetime.now(timezone.utc).timetuple().tm_yday
        primary_niche = niches[day_idx % len(niches)]
        active_niches = [primary_niche]
        if len(niches) > 1 and self.quota_manager.can_afford(202):
            secondary_niche = niches[(day_idx + 1) % len(niches)]
            if secondary_niche != primary_niche:
                active_niches.append(secondary_niche)

        for niche in active_niches:
            if not self.quota_manager.can_afford(101):
                break

            query = f"{niche} #shorts" if (is_shorts and "short" not in niche.lower()) else niche
            search_kwargs: dict[str, Any] = {
                "q": query,
                "part": "id,snippet",
                "type": "video",
                "order": "viewCount",
                "publishedAfter": published_after,
                "maxResults": max_results_per_niche,
                "safeSearch": "strict",
            }
            if is_shorts:
                search_kwargs["videoDuration"] = "short"
            if self.config.story_language == "hi":
                search_kwargs["relevanceLanguage"] = "hi"
                search_kwargs["regionCode"] = "IN"

            search_resp = youtube.search().list(**search_kwargs).execute()
            self.quota_manager.record_usage("search.list")

            video_ids = [
                item["id"]["videoId"]
                for item in search_resp.get("items", [])
                if item.get("id", {}).get("videoId")
                and not self.quota_manager.is_source_processed(item["id"]["videoId"], include_dry_run=False)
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
                title_lower = snippet.get("title", "").lower().strip()
                if title_lower and title_lower in recent_titles:
                    continue
                stats = item.get("statistics", {})
                views = int(stats.get("viewCount", 0))
                likes = int(stats.get("likeCount", 0))
                comments = int(stats.get("commentCount", 0))
                pub_str = snippet.get("publishedAt", published_after)
                pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                age_days = max(1.0, (datetime.now(timezone.utc) - pub_dt).total_seconds() / 86400.0)
                score = _compute_viral_score(views, likes, comments, age_days)

                desc = snippet.get("description", "")
                raw_tags = list(snippet.get("tags", [])[:12])
                for ht in _extract_hashtags(desc):
                    if ht.lower() not in {t.lower() for t in raw_tags}:
                        raw_tags.append(ht)

                ideas.append(
                    ViralVideoIdea(
                        video_id=item["id"],
                        title=snippet.get("title", ""),
                        description=desc[:500],
                        tags=raw_tags[:18],
                        channel_title=snippet.get("channelTitle", ""),
                        view_count=views,
                        published_at=pub_str,
                        niche=niche,
                        viral_score=score,
                        like_count=likes,
                        comment_count=comments,
                        is_short=is_shorts,
                    )
                )

        ideas.sort(key=lambda x: x.viral_score, reverse=True)
        if not ideas:
            fresh = [
                idea
                for idea in fallback_pool
                if not self.quota_manager.is_source_processed(idea.video_id, include_dry_run=False)
            ]
            return fresh or fallback_pool
        return ideas
