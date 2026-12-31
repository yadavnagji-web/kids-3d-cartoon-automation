"""SQLite-backed YouTube Data API v3 quota manager and history tracker."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from config import QUOTA_COSTS

# YouTube Data API resets daily at midnight Pacific Time
PT_TZ = ZoneInfo("America/Los_Angeles")
COST_PER_UPLOAD = QUOTA_COSTS["videos.insert"] + QUOTA_COSTS["thumbnails.set"]  # 1650 units
COST_PER_VIDEO_CYCLE = (
    QUOTA_COSTS["videos.insert"]
    + QUOTA_COSTS["thumbnails.set"]
    + QUOTA_COSTS["search.list"]
    + QUOTA_COSTS["videos.list"]
)  # 1600 + 50 + 100 + 1 = 1751 units


def current_quota_day() -> str:
    """Return today's date string in YouTube's quota timezone (Pacific Time)."""
    return datetime.now(PT_TZ).strftime("%Y-%m-%d")


class QuotaManager:
    """Tracks daily YouTube API quota usage and processed/uploaded videos."""

    def __init__(
        self,
        db_path: Path,
        daily_limit: int = 10000,
        max_videos_per_day: int = 5,
        video_format: str = "",
    ) -> None:
        self.db_path = db_path
        self.daily_limit = daily_limit
        self.max_videos_per_day = max_videos_per_day
        self.video_format = video_format.strip().lower()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quota_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quota_day TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    units INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_video_id TEXT UNIQUE,
                    source_title TEXT,
                    niche TEXT,
                    generated_title TEXT,
                    uploaded_video_id TEXT,
                    status TEXT NOT NULL,
                    video_format TEXT DEFAULT 'landscape',
                    quota_day TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(video_history)").fetchall()}
            if "video_format" not in cols:
                conn.execute("ALTER TABLE video_history ADD COLUMN video_format TEXT DEFAULT 'landscape'")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS drawing_history (
                    topic_id TEXT PRIMARY KEY,
                    use_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS whiteboard_history (
                    topic_id TEXT PRIMARY KEY,
                    use_count INTEGER NOT NULL DEFAULT 1,
                    last_used_at TEXT NOT NULL
                )
                """
            )

    def record_usage(self, operation: str, units: int | None = None) -> int:
        """Record YouTube API quota units consumed for an operation."""
        cost = units if units is not None else QUOTA_COSTS.get(operation, 0)
        day = current_quota_day()
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO quota_log (quota_day, operation, units, created_at) VALUES (?, ?, ?, ?)",
                (day, operation, cost, now),
            )
        return cost

    def get_used_today(self, day: str | None = None) -> int:
        day = day or current_quota_day()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(units), 0) FROM quota_log WHERE quota_day = ?",
                (day,),
            ).fetchone()
        return int(row[0]) if row else 0

    def get_remaining_today(self, day: str | None = None) -> int:
        return max(0, self.daily_limit - self.get_used_today(day))

    def get_uploaded_count_today(self, day: str | None = None, video_format: str | None = None) -> int:
        day = day or current_quota_day()
        fmt = (self.video_format if video_format is None else video_format).strip().lower()
        with self._connect() as conn:
            if fmt:
                row = conn.execute(
                    "SELECT COUNT(*) FROM video_history WHERE quota_day = ? AND status = 'uploaded' AND COALESCE(video_format, 'landscape') = ?",
                    (day, fmt),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT COUNT(*) FROM video_history WHERE quota_day = ? AND status = 'uploaded'",
                    (day,),
                ).fetchone()
        return int(row[0]) if row else 0

    def can_afford(self, units: int) -> bool:
        return self.get_remaining_today() >= units

    def max_videos_possible_today(self) -> int:
        """Calculate how many full search+upload video cycles can run today."""
        remaining_quota = self.get_remaining_today()
        by_quota = remaining_quota // COST_PER_VIDEO_CYCLE
        remaining_cap = max(0, self.max_videos_per_day - self.get_uploaded_count_today())
        return min(by_quota, remaining_cap)

    def max_uploads_after_search_today(self) -> int:
        """Calculate how many video+thumbnail uploads fit in remaining quota after search."""
        remaining_quota = self.get_remaining_today()
        by_quota = remaining_quota // COST_PER_UPLOAD
        remaining_cap = max(0, self.max_videos_per_day - self.get_uploaded_count_today())
        return min(by_quota, remaining_cap)

    def is_source_processed(self, source_video_id: str, include_dry_run: bool = True) -> bool:
        query = (
            "SELECT 1 FROM video_history WHERE source_video_id = ?"
            if include_dry_run
            else "SELECT 1 FROM video_history WHERE source_video_id = ? AND status = 'uploaded'"
        )
        with self._connect() as conn:
            row = conn.execute(query, (source_video_id,)).fetchone()
        return row is not None

    def record_video_run(
        self,
        source_video_id: str,
        source_title: str,
        niche: str,
        generated_title: str,
        status: str,
        uploaded_video_id: str = "",
        video_format: str | None = None,
    ) -> None:
        day = current_quota_day()
        now = datetime.now(timezone.utc).isoformat()
        fmt = (self.video_format if video_format is None else video_format).strip().lower() or "landscape"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_history (
                    source_video_id, source_title, niche, generated_title,
                    uploaded_video_id, status, video_format, quota_day, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_video_id) DO UPDATE SET
                    generated_title = excluded.generated_title,
                    uploaded_video_id = excluded.uploaded_video_id,
                    status = excluded.status,
                    video_format = excluded.video_format
                """,
                (source_video_id, source_title, niche, generated_title, uploaded_video_id, status, fmt, day, now),
            )

    def record_drawing_topics(self, topic_ids: list[str]) -> None:
        """Record which drawing topic_ids were used so future videos avoid repeating them."""
        now = datetime.now(timezone.utc).isoformat()
        clean_ids = [t.strip() for t in topic_ids if t and t.strip()]
        if not clean_ids:
            return
        with self._connect() as conn:
            for tid in clean_ids:
                conn.execute(
                    """
                    INSERT INTO drawing_history (topic_id, use_count, last_used_at)
                    VALUES (?, 1, ?)
                    ON CONFLICT(topic_id) DO UPDATE SET
                        use_count = drawing_history.use_count + 1,
                        last_used_at = excluded.last_used_at
                    """,
                    (tid, now),
                )

    def get_drawing_usage_counts(self) -> dict[str, int]:
        """Return {topic_id: use_count} for all previously rendered drawing topics."""
        with self._connect() as conn:
            rows = conn.execute("SELECT topic_id, use_count FROM drawing_history").fetchall()
        return {str(r[0]): int(r[1]) for r in rows}

    def record_whiteboard_topic(self, topic_id: str) -> None:
        """Record an authentic whiteboard story topic_id so future days do not repeat it."""
        tid = topic_id.strip()
        if not tid:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO whiteboard_history (topic_id, use_count, last_used_at)
                VALUES (?, 1, ?)
                ON CONFLICT(topic_id) DO UPDATE SET
                    use_count = whiteboard_history.use_count + 1,
                    last_used_at = excluded.last_used_at
                """,
                (tid, now),
            )

    def get_used_whiteboard_topics(self) -> set[str]:
        """Return set of previously uploaded authentic whiteboard topic_ids."""
        with self._connect() as conn:
            rows = conn.execute("SELECT topic_id FROM whiteboard_history").fetchall()
        return {str(r[0]) for r in rows}
