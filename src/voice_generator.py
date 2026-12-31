"""Voiceover generator supporting Edge-TTS (free), ElevenLabs, and OpenAI TTS."""

from __future__ import annotations

import asyncio
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import edge_tts
import requests

from config import Config
from src.story_generator import Scene


@dataclass
class SceneAudio:
    scene_number: int
    audio_path: Path
    duration_seconds: float
    narration: str


def get_audio_duration(audio_path: Path) -> float:
    """Use ffprobe to measure exact audio duration in seconds."""
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


class VoiceGenerator:
    """Generates scene-by-scene narration audio files."""

    def __init__(self, config: Config) -> None:
        self.config = config

    async def _edge_tts_save(self, text: str, out_path: Path) -> None:
        clean_text = text.replace("—", ",").replace("–", ",").strip()
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                communicate = edge_tts.Communicate(
                    clean_text,
                    self.config.edge_tts_voice,
                    rate="-5%",
                    boundary="WordBoundary",
                )
                await communicate.save(str(out_path))
                return
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.5 * (attempt + 1))
        if last_err is not None:
            raise last_err

    def _elevenlabs_save(self, text: str, out_path: Path) -> None:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.config.elevenlabs_voice_id}"
        headers = {
            "xi-api-key": self.config.elevenlabs_api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.55,
                "similarity_boost": 0.78,
                "style": 0.30,
                "use_speaker_boost": True,
            },
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=90)
        resp.raise_for_status()
        out_path.write_bytes(resp.content)

    def _openai_tts_save(self, text: str, out_path: Path) -> None:
        url = "https://api.openai.com/v1/audio/speech"
        headers = {
            "Authorization": f"Bearer {self.config.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {"model": "tts-1", "input": text, "voice": "nova"}
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        out_path.write_bytes(resp.content)

    def generate_scene_audio(self, scenes: list[Scene], work_dir: Path) -> list[SceneAudio]:
        work_dir.mkdir(parents=True, exist_ok=True)
        provider = self.config.tts_provider.lower()
        results: list[SceneAudio] = []
        elevenlabs_exhausted = False

        for scene in scenes:
            out_path = work_dir / f"scene_{scene.scene_number:02d}.mp3"
            used_edge = False
            if provider in ("elevenlabs", "elevenlabs_auto") and self.config.elevenlabs_api_key and not elevenlabs_exhausted:
                try:
                    self._elevenlabs_save(scene.narration, out_path)
                except Exception as exc:
                    print(
                        f"ElevenLabs unavailable/quota reached on scene {scene.scene_number} ({exc}); "
                        f"auto-falling back to free Edge-TTS ({self.config.edge_tts_voice}).",
                        flush=True,
                    )
                    elevenlabs_exhausted = True
                    used_edge = True
            elif provider == "openai" and self.config.openai_api_key:
                try:
                    self._openai_tts_save(scene.narration, out_path)
                except Exception as exc:
                    print(f"OpenAI TTS fallback on scene {scene.scene_number}: {exc}", flush=True)
                    used_edge = True
            else:
                used_edge = True

            if used_edge:
                asyncio.run(self._edge_tts_save(scene.narration, out_path))

            duration = get_audio_duration(out_path)
            results.append(
                SceneAudio(
                    scene_number=scene.scene_number,
                    audio_path=out_path,
                    duration_seconds=duration,
                    narration=scene.narration,
                )
            )
        return results
