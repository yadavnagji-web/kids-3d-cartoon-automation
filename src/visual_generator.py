"""3D-style scene visual and thumbnail generator (Pollinations 3D AI, Imagen, and local fallback)."""

from __future__ import annotations

import hashlib
import textwrap
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import requests
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import Config
from src.story_generator import StoryPackage


@dataclass
class SceneVisual:
    scene_number: int
    image_path: Path


MOOD_PALETTES = {
    "warm": ((255, 195, 113), (255, 95, 109)),
    "curious": ((102, 126, 234), (118, 75, 162)),
    "exciting": ((248, 87, 166), (255, 88, 88)),
    "heartwarming": ((67, 206, 162), (24, 90, 157)),
    "joyful": ((247, 151, 30), (255, 210, 0)),
}


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        "NirmalaB.ttf",
        "Nirmala.ttf",
        "mangal.ttf",
        "NotoSansDevanagari-Bold.ttf",
        "arialbd.ttf",
        "arial.ttf",
        "seguisb.ttf",
        "DejaVuSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _render_local_3d_card(
    width: int,
    height: int,
    title: str,
    subtitle: str,
    mood: str,
    out_path: Path,
    badge: str = "",
) -> Path:
    """Emergency fallback storyboard card if online image generation fails."""
    c1, c2 = MOOD_PALETTES.get(mood, MOOD_PALETTES["warm"])
    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    title_font = _load_font(max(34, width // 18))
    body_font = _load_font(max(26, width // 26))
    y_cursor = int(height * 0.35)
    for line in textwrap.wrap(title, width=22)[:3]:
        draw.text((int(width * 0.1), y_cursor), line, fill=(255, 240, 160), font=title_font)
        y_cursor += 56
    for line in textwrap.wrap(subtitle, width=30)[:4]:
        draw.text((int(width * 0.1), y_cursor + 20), line, fill=(255, 255, 255), font=body_font)
        y_cursor += 42
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


class VisualGenerator:
    """Generates real 3D Pixar-style cartoon images and thumbnails."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def _pollinations_generate(self, prompt: str, width: int, height: int, seed: int, out_path: Path) -> Path:
        encoded = quote(prompt[:450])
        urls = [
            f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true&seed={seed}",
            f"https://image.pollinations.ai/prompt/{encoded}?width={width}&height={height}&nologo=true&seed={seed}&model=turbo",
        ]
        last_err: Exception | None = None
        for attempt in range(4):
            url = urls[attempt % len(urls)]
            try:
                resp = requests.get(url, timeout=60)
                resp.raise_for_status()
                img = Image.open(BytesIO(resp.content)).convert("RGB")
                target_w, target_h = self.config.video_resolution if height > width or width == 1920 else (1280, 720)
                if img.size != (target_w, target_h):
                    img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                img.save(out_path, format="PNG")
                time.sleep(1.5)
                return out_path
            except Exception as exc:
                last_err = exc
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"Pollinations generation failed: {last_err}")

    def _imagen_generate(self, prompt: str, aspect_ratio: str, out_path: Path) -> Path:
        client = genai.Client(api_key=self.config.gemini_api_key)
        result = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=aspect_ratio,
                person_generation="allow_adult",
            ),
        )
        img_bytes = result.generated_images[0].image.image_bytes
        img = Image.open(BytesIO(img_bytes)).convert("RGB")
        w, h = self.config.video_resolution
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path, format="PNG")
        return out_path

    def generate_scene_visuals(
        self,
        story: StoryPackage,
        work_dir: Path,
        dry_run: bool = False,
    ) -> list[SceneVisual]:
        work_dir.mkdir(parents=True, exist_ok=True)
        w, h = self.config.video_resolution
        gen_w, gen_h = (720, 1280) if self.config.video_format == "shorts" else (1280, 720)
        aspect_ratio = "9:16" if self.config.video_format == "shorts" else "16:9"
        base_seed = int(hashlib.md5(story.title.encode("utf-8")).hexdigest()[:6], 16)

        provider = self.config.visual_provider.lower()
        use_imagen = (
            not dry_run
            and provider == "gemini_imagen"
            and bool(self.config.gemini_api_key)
            and "your_gemini" not in self.config.gemini_api_key
        )
        use_pollinations = provider in ("pollinations_3d", "gemini_imagen")

        visuals: list[SceneVisual] = []
        for scene in story.scenes:
            out_path = work_dir / f"scene_{scene.scene_number:02d}.png"
            generated = False

            if use_imagen:
                try:
                    self._imagen_generate(scene.visual_prompt, aspect_ratio, out_path)
                    generated = True
                except Exception as exc:
                    print(f"Imagen fallback for scene {scene.scene_number}: {exc}")

            if not generated and use_pollinations:
                try:
                    print(f"Generating 3D Pixar-style artwork for Scene {scene.scene_number}...")
                    self._pollinations_generate(
                        scene.visual_prompt, gen_w, gen_h, base_seed + scene.scene_number, out_path
                    )
                    generated = True
                except Exception as exc:
                    print(f"Pollinations fallback for scene {scene.scene_number}: {exc}")

            if not generated:
                _render_local_3d_card(
                    w, h, story.title, scene.narration, scene.mood, out_path, badge=f"Scene {scene.scene_number}"
                )
            visuals.append(SceneVisual(scene_number=scene.scene_number, image_path=out_path))
        return visuals

    def _overlay_logo(self, img: Image.Image) -> Image.Image:
        logo_path = self.config.logo_path
        if not logo_path.exists():
            return img
        logo = Image.open(logo_path).convert("RGBA").resize((170, 170), Image.Resampling.LANCZOS)
        base = img.convert("RGBA")
        base.paste(logo, (base.width - 195, 25), logo)
        return base.convert("RGB")

    def generate_thumbnail(self, story: StoryPackage, out_path: Path, dry_run: bool = False) -> Path:
        base_seed = int(hashlib.md5(story.title.encode("utf-8")).hexdigest()[:6], 16)
        provider = self.config.visual_provider.lower()
        if provider in ("pollinations_3d", "gemini_imagen", "vertex_veo"):
            try:
                self._pollinations_generate(story.thumbnail_prompt, 1280, 720, base_seed + 99, out_path)
                img = Image.open(out_path).convert("RGBA")
                overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                odraw = ImageDraw.Draw(overlay)
                odraw.rectangle([0, 540, 1280, 720], fill=(15, 15, 35, 190))
                img = Image.alpha_composite(img, overlay).convert("RGB")
                draw = ImageDraw.Draw(img)
                font = _load_font(54)
                short_title = story.title.split("|")[0].strip()
                draw.text((48, 595), short_title[:36], fill=(255, 225, 65), font=font)
                img = self._overlay_logo(img)
                img.save(out_path, format="PNG")
                return out_path
            except Exception as exc:
                print(f"Thumbnail fallback: {exc}")
        fallback_path = _render_local_3d_card(1280, 720, story.title, story.moral, "joyful", out_path, badge="3D KIDS STORY")
        img = self._overlay_logo(Image.open(fallback_path))
        img.save(fallback_path, format="PNG")
        return fallback_path
