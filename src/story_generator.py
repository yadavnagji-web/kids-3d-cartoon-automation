"""Gemini-powered original 3D kids story, scene prompts, and YouTube SEO generator."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from google import genai
from google.genai import types

from config import Config
from src.trend_finder import ViralVideoIdea


@dataclass
class Scene:
    scene_number: int
    narration: str
    visual_prompt: str
    mood: str


@dataclass
class StoryPackage:
    title: str
    description: str
    tags: list[str]
    moral: str
    character_sheet: str
    thumbnail_prompt: str
    scenes: list[Scene]


def _fallback_story(idea: ViralVideoIdea) -> StoryPackage:
    return StoryPackage(
        title="Pip the Little Fox & The Magic Golden Seed | 3D Kids Moral Story",
        description=(
            "Join Pip, a curious little 3D cartoon fox, as he discovers a glowing golden seed in the "
            "Whispering Woods and learns why sharing kindness brings the biggest magic!\n\n"
            "#3DCartoon #KidsStory #MoralStory #BedtimeStory #KidsAnimation"
        ),
        tags=[
            "3d cartoon",
            "kids story",
            "moral story for kids",
            "bedtime story",
            "3d animation",
            "pixar style story",
            "kids cartoon",
            "story for children",
            "kindness story",
            "animal story",
        ],
        moral="Kindness and sharing make the world brighter for everyone.",
        character_sheet=(
            "Pip: cute 3D Pixar-style baby orange fox with big expressive amber eyes, fluffy white-tipped tail, "
            "wearing a tiny green leaf scarf, soft warm cinematic lighting."
        ),
        thumbnail_prompt=(
            "Cute 3D Pixar-style baby orange fox holding a glowing golden seed in a magical forest, "
            "vibrant colors, joyful expression, ultra detailed 3D render"
        ),
        scenes=[
            Scene(
                scene_number=1,
                narration="Deep inside the sunny Whispering Woods lived Pip, a tiny fox with a big curious heart.",
                visual_prompt="3D Pixar-style baby orange fox with green leaf scarf exploring a sunlit magical forest, colorful flowers, cinematic 3D render.",
                mood="warm",
            ),
            Scene(
                scene_number=2,
                narration="One morning, Pip found a sparkling golden seed beside the crystal river. Wait—his friend Bunny looked sad and hungry!",
                visual_prompt="3D Pixar-style baby fox holding a glowing golden seed next to a cute white 3D bunny looking sad by a sparkling river.",
                mood="curious",
            ),
            Scene(
                scene_number=3,
                narration="Instead of keeping it all, Pip planted the seed together with Bunny so both could share.",
                visual_prompt="3D Pixar-style baby fox and white bunny planting a glowing golden seed in soft soil, smiling warmly, sunlight rays.",
                mood="heartwarming",
            ),
            Scene(
                scene_number=4,
                narration="Suddenly, a giant rainbow berry tree bloomed! Pip smiled, knowing that sharing always multiplies happiness.",
                visual_prompt="Magical glowing rainbow berry tree blooming in 3D Pixar style while baby fox and bunny celebrate joyfully under golden sparkles.",
                mood="joyful",
            ),
        ],
    )


class StoryGenerator:
    """Generates an original kids 3D story inspired by a viral YouTube topic."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def generate_story(self, idea: ViralVideoIdea, dry_run: bool = False) -> StoryPackage:
        if dry_run or not self.config.gemini_api_key or "your_gemini" in self.config.gemini_api_key:
            return _fallback_story(idea)

        client = genai.Client(api_key=self.config.gemini_api_key)
        scene_count = 5 if self.config.video_format == "shorts" else 8

        prompt = f"""
You are an expert 3D Pixar-style children's story writer and YouTube Kids SEO strategist.
Inspired by (but DO NOT copy) this viral video:
- Viral Title: {idea.title}
- Niche: {idea.niche}
- Reference Tags: {", ".join(idea.tags[:10])}

Create a 100% ORIGINAL, heartwarming 3D cartoon moral story for kids (ages 3-8).
Return ONLY valid JSON matching this exact schema:
{{
  "title": "Catchy YouTube title under 90 chars",
  "description": "Engaging YouTube description with 5 relevant hashtags",
  "tags": ["12 to 15 SEO tags for YouTube"],
  "moral": "One sentence moral of the story",
  "character_sheet": "Detailed consistent 3D Pixar-style character appearance description",
  "thumbnail_prompt": "Vibrant 3D Pixar-style thumbnail scene description",
  "scenes": [
    {{
      "scene_number": 1,
      "narration": "1-2 short, expressive sentences for voiceover (kid-friendly)",
      "visual_prompt": "Detailed 3D Pixar-style scene prompt incorporating the exact character_sheet",
      "mood": "warm|curious|exciting|heartwarming|joyful"
    }}
  ]
}}
Generate exactly {scene_count} scenes. Keep total narration around 90-130 words for Shorts or 220 words for landscape.
"""

        response = client.models.generate_content(
            model=self.config.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.85,
            ),
        )
        raw_text = response.text.strip()
        raw_text = re.sub(r"^```json\s*|\s*```$", "", raw_text, flags=re.MULTILINE)
        data = json.loads(raw_text)

        scenes = [
            Scene(
                scene_number=int(s["scene_number"]),
                narration=str(s["narration"]).strip(),
                visual_prompt=str(s["visual_prompt"]).strip(),
                mood=str(s.get("mood", "warm")),
            )
            for s in data["scenes"]
        ]

        return StoryPackage(
            title=str(data["title"])[:100],
            description=str(data["description"]),
            tags=[str(t) for t in data.get("tags", [])][:15],
            moral=str(data.get("moral", "")),
            character_sheet=str(data.get("character_sheet", "")),
            thumbnail_prompt=str(data.get("thumbnail_prompt", "")),
            scenes=scenes,
        )
