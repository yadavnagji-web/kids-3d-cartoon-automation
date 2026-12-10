"""3D-style scene visual and thumbnail generator with AI and local fallback."""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import Config
from src.story_generator import Scene, StoryPackage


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
    for candidate in ("arialbd.ttf", "arial.ttf", "seguisb.ttf", "DejaVuSans-Bold.ttf"):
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
    """Render a vibrant, 3D-shaded cartoon storyboard card using Pillow."""
    c1, c2 = MOOD_PALETTES.get(mood, MOOD_PALETTES["warm"])
    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img)

    # Vertical gradient background
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Soft 3D-like glowing orbs in background
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse(
        [int(width * 0.1), int(height * 0.12), int(width * 0.9), int(height * 0.55)],
        fill=(255, 255, 255, 45),
    )
    odraw.ellipse(
        [int(width * 0.2), int(height * 0.25), int(width * 0.8), int(height * 0.65)],
        fill=(255, 240, 180, 65),
    )
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=24))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    # Central rounded card
    margin_x = int(width * 0.08)
    card_top = int(height * 0.22)
    card_bottom = int(height * 0.78)
    draw.rounded_rectangle(
        [margin_x, card_top, width - margin_x, card_bottom],
        radius=42,
        fill=(25, 25, 45),
        outline=(255, 220, 100),
        width=6,
    )

    title_font = _load_font(max(34, width // 18))
    body_font = _load_font(max(26, width // 26))

    if badge:
        draw.rounded_rectangle(
            [margin_x + 40, card_top - 28, margin_x + 320, card_top + 28],
            radius=24,
            fill=(255, 200, 60),
        )
        draw.text((margin_x + 65, card_top - 16), badge, fill=(25, 25, 45), font=body_font)

    wrapped_title = textwrap.wrap(title, width=22)
    y_cursor = card_top + 70
    for line in wrapped_title[:4]:
        draw.text((margin_x + 50, y_cursor), line, fill=(255, 230, 120), font=title_font)
        y_cursor += int(title_font.size * 1.25) if hasattr(title_font, "size") else 52

    y_cursor += 30
    wrapped_sub = textwrap.wrap(subtitle, width=32)
    for line in wrapped_sub[:6]:
        draw.text((margin_x + 50, y_cursor), line, fill=(240, 244, 255), font=body_font)
        y_cursor += int(body_font.size * 1.3) if hasattr(body_font, "size") else 38

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


class VisualGenerator:
    """Generates scene images and thumbnails via Gemini Imagen or local 3D-card fallback."""

    def __init__(self, config: Config) -> None:
        self.config = config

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
        img = Image.open(BytesIO(img_bytes))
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
        aspect_ratio = "9:16" if self.config.video_format == "shorts" else "16:9"
        use_imagen = (
            not dry_run
            and self.config.visual_provider == "gemini_imagen"
            and bool(self.config.gemini_api_key)
            and "your_gemini" not in self.config.gemini_api_key
        )

        visuals: list[SceneVisual] = []
        for scene in story.scenes:
            out_path = work_dir / f"scene_{scene.scene_number:02d}.png"
            if use_imagen:
                try:
                    self._imagen_generate(scene.visual_prompt, aspect_ratio, out_path)
                except Exception:
                    _render_local_3d_card(
                        w, h, story.title, scene.narration, scene.mood, out_path, badge=f"Scene {scene.scene_number}"
                    )
            else:
                _render_local_3d_card(
                    w, h, story.title, scene.narration, scene.mood, out_path, badge=f"Scene {scene.scene_number}"
                )
            visuals.append(SceneVisual(scene_number=scene.scene_number, image_path=out_path))
        return visuals

    def generate_thumbnail(self, story: StoryPackage, out_path: Path, dry_run: bool = False) -> Path:
        use_imagen = (
            not dry_run
            and self.config.visual_provider == "gemini_imagen"
            and bool(self.config.gemini_api_key)
            and "your_gemini" not in self.config.gemini_api_key
        )
        if use_imagen:
            try:
                return self._imagen_generate(story.thumbnail_prompt, "16:9", out_path)
            except Exception:
                pass
        return _render_local_3d_card(1280, 720, story.title, story.moral, "joyful", out_path, badge="3D KIDS STORY")
