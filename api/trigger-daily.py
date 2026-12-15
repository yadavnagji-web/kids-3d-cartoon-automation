"""Vercel Cron endpoint to trigger the daily GitHub Actions YouTube workflow."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler

GITHUB_REPO = os.environ.get("GITHUB_REPO", "yadavnagji-web/kids-3d-cartoon-automation")
WORKFLOW_FILE = os.environ.get("GITHUB_WORKFLOW_FILE", "daily_youtube_automation.yml")
WORKFLOW_REF = os.environ.get("GITHUB_WORKFLOW_REF", "main")


def _github_request(url: str, token: str, method: str = "GET", payload: dict | None = None) -> tuple[int, dict]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "kids-3d-cartoon-vercel-cron",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8").strip()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace").strip()
        try:
            body = json.loads(raw) if raw else {"error": str(exc)}
        except json.JSONDecodeError:
            body = {"error": raw or str(exc)}
        return exc.code, body


def trigger_daily_workflow() -> tuple[int, dict]:
    """Check active runs and dispatch GitHub Actions workflow if none is running."""
    token = (os.environ.get("GITHUB_TRIGGER_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if not token:
        return 500, {
            "status": "error",
            "message": "Missing GITHUB_TRIGGER_TOKEN environment variable in Vercel.",
        }

    runs_url = f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}/runs?per_page=5"
    status_code, runs_data = _github_request(runs_url, token, method="GET")
    if status_code == 200:
        for run in runs_data.get("workflow_runs", []):
            if run.get("status") in {"queued", "in_progress", "waiting"}:
                return 200, {
                    "status": "already_running",
                    "run_id": run.get("id"),
                    "html_url": run.get("html_url"),
                }

    dispatch_url = (
        f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/{WORKFLOW_FILE}/dispatches"
    )
    dispatch_payload = {
        "ref": WORKFLOW_REF,
        "inputs": {
            "mode": "daily-quota",
            "dry_run": "false",
            "chapters": "7",
        },
    }
    d_status, d_body = _github_request(dispatch_url, token, method="POST", payload=dispatch_payload)
    if d_status in {200, 201, 204}:
        return 200, {
            "status": "triggered",
            "repo": GITHUB_REPO,
            "workflow": WORKFLOW_FILE,
            "triggered_at_utc": datetime.now(timezone.utc).isoformat(),
        }

    return 502, {
        "status": "github_dispatch_failed",
        "github_status": d_status,
        "details": d_body,
    }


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
        if cron_secret:
            auth_header = self.headers.get("Authorization", "")
            if auth_header != f"Bearer {cron_secret}":
                self._send_json(401, {"status": "unauthorized"})
                return

        code, result = trigger_daily_workflow()
        self._send_json(code, result)
