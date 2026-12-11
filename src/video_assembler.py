"""FFmpeg-based video assembler: varied 3D camera motion, music bed, subtitles, and concatenation."""

from __future__ import annotations

import math
import struct
import subprocess
import wave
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


def _camera_motion_filter(scene_idx: int, frames: int, w: int, h: int, fps: int) -> str:
    """Alternate dynamic camera motions across scenes for lively 3D storytelling."""
    mode = scene_idx % 4
    if mode == 0:
        # Smooth zoom-in toward center
        zp = f"zoompan=z='min(zoom+0.0012,1.18)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
    elif mode == 1:
        # Smooth pan left-to-right with slight zoom
        zp = f"zoompan=z='1.12':d={frames}:x='(iw-iw/zoom)*on/{frames}':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
    elif mode == 2:
        # Smooth zoom-out from close-up
        zp = f"zoompan=z='if(lte(on,1),1.18,max(1.0,zoom-0.0012))':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
    else:
        # Smooth pan right-to-left with slight zoom
        zp = f"zoompan=z='1.12':d={frames}:x='(iw-iw/zoom)*(1-on/{frames})':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
    return f"scale={w * 2}:{h * 2},{zp},format=yuv420p"


class VideoAssembler:
    """Assembles scene visuals, narration, background music, and subtitles into MP4."""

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

    def _generate_soft_music(self, duration: float, out_wav: Path) -> Path:
        """Synthesize a gentle, cheerful kids music-box melody bed in pure Python."""
        sample_rate = 22050
        n_samples = int(duration * sample_rate)
        notes = [523.25, 659.25, 783.99, 659.25, 587.33, 659.25, 523.25, 392.00]
        step_sec = 0.45
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            frames = bytearray()
            for i in range(n_samples):
                t = i / sample_rate
                note_idx = int(t / step_sec) % len(notes)
                local_t = t % step_sec
                freq = notes[note_idx]
                env = math.exp(-4.0 * local_t)
                val = 0.06 * math.sin(2.0 * math.pi * freq * t) * env
                sample = max(-32767, min(32767, int(val * 32767)))
                frames.extend(struct.pack("<h", sample))
            wf.writeframes(bytes(frames))
        return out_wav

    def assemble(
        self,
        visuals: list[SceneVisual],
        audios: list[SceneAudio],
        work_dir: Path,
        output_video: Path,
        prebuilt_segments: list[Path] | None = None,
        extra_sfx_wav: Path | None = None,
    ) -> Path:
        work_dir.mkdir(parents=True, exist_ok=True)
        w, h = self.config.video_resolution
        fps = 30
        segment_paths: list[Path] = list(prebuilt_segments) if prebuilt_segments else []
        total_duration = sum(a.duration_seconds for a in audios)

        if not segment_paths:
            audio_map = {a.scene_number: a for a in audios}
            for idx, vis in enumerate(visuals):
                sa = audio_map[vis.scene_number]
                seg_path = work_dir / f"seg_{vis.scene_number:02d}.mp4"
                frames = max(30, int(round(sa.duration_seconds * fps)))
                vf = _camera_motion_filter(idx, frames, w, h, fps)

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

        # Mix gentle background music + optional subtitles + persistent corner logo
        bgm_wav = self._generate_soft_music(total_duration + 1.0, work_dir / "bgm.wav")
        output_video.parent.mkdir(parents=True, exist_ok=True)

        has_sfx = extra_sfx_wav is not None and extra_sfx_wav.exists()
        has_logo = self.config.logo_path.exists()
        inputs = ["-i", str(merged_raw), "-i", str(bgm_wav)]
        next_idx = 2
        sfx_idx = -1
        logo_idx = -1
        if has_sfx:
            inputs.extend(["-i", str(extra_sfx_wav)])
            sfx_idx = next_idx
            next_idx += 1
        if has_logo:
            inputs.extend(["-i", str(self.config.logo_path)])
            logo_idx = next_idx

        v_chain = "[0:v]"
        if has_sfx:
            filter_parts = [
                f"[0:a][1:a][{sfx_idx}:a]amix=inputs=3:duration=first:dropout_transition=2:normalize=0[aout]"
            ]
        else:
            filter_parts = [f"[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=2,volume=1.3[aout]"]

        if self.config.burn_subtitles:
            srt_path = self._write_srt(audios, work_dir / "subtitles.srt")
            srt_escaped = srt_path.as_posix().replace(":", "\\:")
            filter_parts.append(
                f"{v_chain}subtitles='{srt_escaped}':force_style='FontName=Nirmala UI,FontSize=20,Bold=1,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BackColour=&H80000000,Outline=2,Shadow=1,Alignment=2,MarginV=45'[vsub]"
            )
            v_chain = "[vsub]"

        if has_logo:
            logo_size = max(110, w // 12)
            filter_parts.append(f"[{logo_idx}:v]scale={logo_size}:{logo_size}[logo]")
            filter_parts.append(f"{v_chain}[logo]overlay=W-w-28:28[vout]")
        else:
            filter_parts.append(f"{v_chain}copy[vout]")

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                *inputs,
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output_video),
            ],
            check=True,
            capture_output=True,
        )
        return output_video
