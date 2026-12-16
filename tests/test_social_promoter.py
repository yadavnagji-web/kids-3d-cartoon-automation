from unittest.mock import patch

from config import Config
from src.social_promoter import promote_uploaded_video


def test_promote_skips_on_dry_run():
    cfg = Config(telegram_bot_token="tok", telegram_chat_id="123", social_webhook_url="https://example.com/hook")
    assert promote_uploaded_video(cfg, "abc123", "Test Video", dry_run=True) == {}


def test_promote_posts_to_telegram_and_webhook():
    cfg = Config(telegram_bot_token="tok", telegram_chat_id="123", social_webhook_url="https://example.com/hook")
    with patch("src.social_promoter._post_json", return_value=True) as mock_post:
        res = promote_uploaded_video(cfg, "vid999", "Cute Mango Drawing", "Desc", ["kids"], dry_run=False)
    assert res == {"telegram": True, "webhook": True}
    assert mock_post.call_count == 2
