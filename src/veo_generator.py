"""Google Cloud Vertex AI Veo video generator for real 3D animated scene clips."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from google import genai
from google.genai import types

from config import Config
from src.story_generator import Scene
from src.voice_generator import SceneAudio


class VeoVideoGenerator:
    """Generates real moving 3D video clips per scene using Vertex AI Veo."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def is_configured(self) -> bool:
        return bool(self.config.vertex_project) and self.config.vertex_credentials_file.exists()

    def _get_client(self) -> genai.Client:
        if not self.is_configured():
            raise RuntimeError(
                f"Vertex AI Veo is not configured. Missing project ({self.config.vertex_project}) "
                f"or service account JSON ({self.config.vertex_credentials_file})."
            )
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(self.config.vertex_credentials_file)
        return genai.Client(
            vertexai=True,
            project=self.config.vertex_project,
            location=self.config.vertex_location,
        )

    def generate_scene_segment(
        self,
        scene: Scene,
        audio: SceneAudio,
        work_dir: Path,
    ) -> Path:
        client = self._get_client()
        aspect_ratio = "9:16" if self.config.video_format == "shorts" else "16:9"
        raw_mp4 = work_dir / f"veo_raw_{scene.scene_number:02d}.mp4"
        seg_path = work_dir / f"seg_{scene.scene_number:02d}.mp4"

        print(f"Generating Vertex Veo 3D video clip for Scene {scene.scene_number}...")
        operation = client.models.generate_videos(
            model=self.config.veo_model,
            prompt=scene.visual_prompt,
            config=types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio,
                duration_seconds=8,
                number_of_videos=1,
            ),
        )

        while not operation.done:
            time.sleep(10)
            operation = client.operations.get(operation)

        if operation.error:
            raise RuntimeError(f"Veo generation failed for Scene {scene.scene_number}: {operation.error}")

        generated = operation.response.generated_videos[0]
        raw_mp4.write_bytes(generated.video.video_bytes)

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
