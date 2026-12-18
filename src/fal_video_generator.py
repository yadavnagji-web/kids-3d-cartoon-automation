"""Low-cost fal.ai 3D cartoon video generator (Wan / Hailuo / Kling via fal.run Queue API)."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

import requests

from config import Config
from src.story_generator import Scene
from src.voice_generator import SceneAudio

DEFAULT_FAL_VIDEO_MODEL = "fal-ai/wan/v2.2-5b/text-to-video"


class FalVideoGenerator:
    """Generates moving 3D cartoon clips per scene using low-cost fal.ai video models."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def is_configured(self) -> bool:
        key = (self.config.fal_key or "").strip()
        return bool(key) and "your_" not in key.lower()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Key {self.config.fal_key.strip()}",
            "Content-Type": "application/json",
        }

    def _extract_video_url(self, payload: dict[str, Any]) -> str:
        video_obj = payload.get("video")
        if isinstance(video_obj, dict) and video_obj.get("url"):
            return str(video_obj["url"])
        videos = payload.get("videos")
        if isinstance(videos, list) and videos and isinstance(videos[0], dict) and videos[0].get("url"):
            return str(videos[0]["url"])
        raise RuntimeError(f"fal.ai response did not include a video URL: {payload}")

    def generate_scene_segment(
        self,
        scene: Scene,
        audio: SceneAudio,
        work_dir: Path,
    ) -> Path:
        if not self.is_configured():
            raise RuntimeError("FAL_KEY is not configured. Set FAL_KEY in .env or GitHub Secrets.")

        work_dir.mkdir(parents=True, exist_ok=True)
        model = (self.config.fal_video_model or DEFAULT_FAL_VIDEO_MODEL).strip("/")
        aspect_ratio = "9:16" if self.config.video_format == "shorts" else "16:9"
        raw_mp4 = work_dir / f"fal_raw_{scene.scene_number:02d}.mp4"
        seg_path = work_dir / f"seg_{scene.scene_number:02d}.mp4"

        print(f"Generating fal.ai ({model}) 3D video clip for Scene {scene.scene_number}...", flush=True)
        submit_resp = requests.post(
            f"https://queue.fal.run/{model}",
            headers=self._headers(),
            json={
                "prompt": scene.visual_prompt,
                "aspect_ratio": aspect_ratio,
            },
            timeout=60,
        )
        submit_resp.raise_for_status()
        queued = submit_resp.json()

        status_url = queued.get("status_url")
        response_url = queued.get("response_url")
        if not status_url or not response_url:
            video_url = self._extract_video_url(queued)
        else:
            deadline = time.time() + 300
            while time.time() < deadline:
                st_resp = requests.get(status_url, headers=self._headers(), timeout=30)
                st_resp.raise_for_status()
                st = st_resp.json()
                status_val = str(st.get("status", "")).upper()
                if status_val == "COMPLETED":
                    break
                if status_val in {"FAILED", "ERROR", "CANCELLED"}:
                    raise RuntimeError(f"fal.ai generation failed for Scene {scene.scene_number}: {st}")
                time.sleep(5)
            else:
                raise TimeoutError(f"fal.ai generation timed out for Scene {scene.scene_number}.")

            res_resp = requests.get(response_url, headers=self._headers(), timeout=60)
            res_resp.raise_for_status()
            video_url = self._extract_video_url(res_resp.json())

        dl = requests.get(video_url, timeout=120)
        dl.raise_for_status()
        raw_mp4.write_bytes(dl.content)

        w, h = self.config.video_resolution
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(raw_mp4),
                "-i",
                str(audio.audio_path),
                "-t",
                f"{audio.duration_seconds:.2f}",
                "-vf",
                f"scale={w}:{h}:flags=lanczos,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(seg_path),
            ],
            check=True,
            capture_output=True,
        )
        return seg_path
