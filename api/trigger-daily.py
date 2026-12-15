"""Vercel Python serverless handler for /api/trigger-daily."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler

from src.github_trigger import trigger_daily_workflow


class handler(BaseHTTPRequestHandler):
    """Vercel Python serverless handler for /api/trigger-daily."""

    def _send_json(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        cron_secret = os.environ.get("CRON_SECRET", "").strip()
        if cron_secret and self.headers.get("Authorization", "") != f"Bearer {cron_secret}":
            self._send_json(401, {"status": "unauthorized"})
            return

        code, result = trigger_daily_workflow()
        self._send_json(code, result)
