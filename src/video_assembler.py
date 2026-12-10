"""FFmpeg-based video assembler: Ken Burns motion, subtitles, audio mix, and concatenation."""

from __future__ import annotations

import subprocess
from pathlib import Path

from config import Config
from src.voice_generator import SceneAudio
from src.visual_generator import SceneVisual


def _format_srt_time(seconds: float) -> str:
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    ms = int(round((seconds - int(seconds)) * 1000))
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


class VideoAssembler:
    """Assembles scene visuals and narration audio into a final MP4 video."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def _write_srt(self, scene_audios: list[SceneAudio], srt_path: Path) -> Path:
        lines: list[str] = []
        cursor = 0.0
        for idx, sa in enumerate(scene_audios, start=1):
            start = _format_srt_time(cursor)
            end = _format_srt_time(cursor + sa.duration_seconds)
            lines.append(f"{idx}\n{start} --> {end}\n{sa.narration}\n")
            cursor += sa.duration_seconds
        srt_path.write_text("\n".join(lines), encoding="utf-8")
        return srt_path

    def assemble(
        self,
        visuals: list[SceneVisual],
        audios: list[SceneAudio],
        work_dir: Path,
        output_video: Path,
    ) -> Path:
        work_dir.mkdir(parents=True, exist_ok=True)
        w, h = self.config.video_resolution
        fps = 30
        segment_paths: list[Path] = []

        audio_map = {a.scene_number: a for a in audios}
        for vis in visuals:
            sa = audio_map[vis.scene_number]
            seg_path = work_dir / f"seg_{vis.scene_number:02d}.mp4"
            frames = max(30, int(round(sa.duration_seconds * fps)))

            # Gentle Ken Burns zoom-in effect scaled to target resolution
            vf = (
                f"scale={w * 2}:{h * 2},"
                f"zoompan=z='min(zoom+0.0008,1.15)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps},"
                "format=yuv420p"
            )
            cmd = [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(vis.image_path),
                "-i",
                str(sa.audio_path),
                "-vf",
                vf,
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
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            segment_paths.append(seg_path)

        concat_file = work_dir / "concat.txt"
        concat_file.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in segment_paths),
            encoding="utf-8",
        )

        merged_raw = work_dir / "merged_raw.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-c",
                "copy",
                str(merged_raw),
            ],
            check=True,
            capture_output=True,
        )

        # Burn in subtitles
        srt_path = self._write_srt(audios, work_dir / "subtitles.srt")
        srt_escaped = srt_path.as_posix().replace(":", "\\:")
        output_video.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(merged_raw),
                "-vf",
                f"subtitles='{srt_escaped}':force_style='FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=40'",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-c:a",
                "copy",
                str(output_video),
            ],
            check=True,
            capture_output=True,
        )
        return output_video
