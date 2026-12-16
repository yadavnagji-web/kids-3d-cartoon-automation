"""Automatic post-upload link promotion (Telegram Channel + Webhook for Make/Zapier/n8n/Discord)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from config import Config


def _post_json(url: str, payload: dict[str, Any], timeout: int = 15) -> bool:
    """Send a JSON POST request without raising on network errors."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "kidshome-auto-promoter/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        print(f"Social promotion request skipped ({exc}).")
        return False


def promote_uploaded_video(
    cfg: Config,
    video_id: str,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, bool]:
    """Push newly uploaded YouTube video link to configured Telegram / Webhook channels."""
    results: dict[str, bool] = {}
    if dry_run or not video_id or video_id.startswith("dry_run_"):
        return results

    video_url = f"https://youtu.be/{video_id}"

    # 1. Telegram Bot Channel/Group push
    if cfg.telegram_bot_token and cfg.telegram_chat_id:
        tg_url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage"
        text = f"🎨 {title}\n\n▶️ Watch now: {video_url}"
        results["telegram"] = _post_json(
            tg_url,
            {
                "chat_id": cfg.telegram_chat_id,
                "text": text,
                "disable_web_page_preview": False,
            },
        )

    # 2. Generic Webhook push (Make.com / Zapier / n8n / Discord / Facebook Page)
    if cfg.social_webhook_url:
        payload = {
            "event": "youtube_video_uploaded",
            "video_id": video_id,
            "url": video_url,
            "title": title,
            "description": description[:1000],
            "tags": tags or [],
            "content": f"🎨 {title}\n▶️ {video_url}",
        }
        results["webhook"] = _post_json(cfg.social_webhook_url, payload)

    return results
