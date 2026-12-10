"""Blender 3D animation renderer wrapper for generating true 3D cartoon video segments."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config import Config
from src.story_generator import Scene, StoryPackage
from src.voice_generator import SceneAudio


def find_blender_executable() -> Path | None:
    """Locate blender.exe in PATH or standard Windows install directories."""
    which = shutil.which("blender")
    if which:
        return Path(which)

    pf = Path(r"C:\Program Files\Blender Foundation")
    if pf.exists():
        candidates = sorted(pf.glob("Blender */blender.exe"), reverse=True)
        if candidates:
            return candidates[0]
    return None


class BlenderRenderer:
    """Invokes Blender in headless background mode to render 3D animated cartoon scenes."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.blender_exe = find_blender_executable()
        self.script_path = self.config.base_dir / "blender_scripts" / "render_scene.py"

    def is_available(self) -> bool:
        self.blender_exe = find_blender_executable()
        return self.blender_exe is not None and self.script_path.exists()

    def render_scene_segment(
        self,
        scene: Scene,
        audio: SceneAudio,
        work_dir: Path,
        fps: int = 12,
    ) -> Path:
        if not self.is_available() or self.blender_exe is None:
            raise RuntimeError("Blender executable not found on system.")

        w, h = self.config.video_resolution
        # Render a seamless 4-second 3D animated loop per scene, then loop cleanly to match full narration duration
        render_w, render_h = (432, 768) if self.config.video_format == "shorts" else (854, 480)
        loop_duration = min(4.0, max(2.0, audio.duration_seconds))

        frames_dir = work_dir / f"blender_frames_{scene.scene_number:02d}"
        frames_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = work_dir / f"blender_cfg_{scene.scene_number:02d}.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "scene_number": scene.scene_number,
                    "duration": loop_duration,
                    "width": render_w,
                    "height": render_h,
                    "fps": fps,
                    "mood": scene.mood,
                    "setting": getattr(scene, "setting", "home"),
                    "frames_dir": str(frames_dir),
                }
            ),
            encoding="utf-8",
        )

        print(f"Rendering 3D Blender animation for Scene {scene.scene_number}...")
        subprocess.run(
            [str(self.blender_exe), "-b", "-P", str(self.script_path), "--", str(cfg_path)],
            check=True,
            capture_output=True,
        )

        seg_path = work_dir / f"seg_{scene.scene_number:02d}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-framerate",
                str(fps),
                "-i",
                str(frames_dir / "frame_%04d.png"),
                "-i",
                str(audio.audio_path),
                "-t",
                f"{audio.duration_seconds:.2f}",
                "-vf",
                f"fps=24,scale={w}:{h}:flags=lanczos,format=yuv420p",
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

    def create_thumbnail_from_frame(self, story: StoryPackage, frame_path: Path, out_path: Path) -> Path:
        img = Image.open(frame_path).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)
        odraw.rectangle([0, 540, 1280, 720], fill=(15, 15, 35, 195))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arialbd.ttf", 52)
        except OSError:
            font = ImageFont.load_default()
        short_title = story.title.split("|")[0].strip()
        draw.text((48, 595), short_title[:36], fill=(255, 225, 65), font=font)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path, format="PNG")
        return out_path
