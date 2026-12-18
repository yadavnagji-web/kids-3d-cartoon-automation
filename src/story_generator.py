"""Original 3D kids story, scene prompts, and YouTube SEO generator (works with or without Gemini)."""

from __future__ import annotations

import hashlib
import json
import random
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
    setting: str = "home"


@dataclass
class StoryPackage:
    title: str
    description: str
    tags: list[str]
    moral: str
    character_sheet: str
    thumbnail_prompt: str
    scenes: list[Scene]


_CHARACTERS = [
    ("Pip", "baby orange fox with a tiny green leaf scarf and bright amber eyes"),
    ("Bobo", "chubby baby blue elephant with floppy ears and a red polka-dot bowtie"),
    ("Mimi", "fluffy white bunny wearing a yellow daisy crown and blue overalls"),
    ("Toby", "cheerful baby panda holding a small bamboo flute"),
    ("Lulu", "tiny golden puppy with a starry blue bandana and wagging tail"),
    ("Coco", "cute little brown squirrel wearing round glasses and a cozy vest"),
    ("Zuzu", "colorful baby parrot with rainbow feathers and a tiny explorer hat"),
    ("Milo", "friendly little green turtle with a shiny patterned shell"),
]

_SETTINGS = [
    ("Whispering Woods", "sunlit magical forest with glowing flowers and tall oak trees"),
    ("Crystal Valley", "sparkling river valley with rainbow pebbles and gentle waterfalls"),
    ("Starlight Meadow", "soft green meadow under warm golden-hour clouds"),
    ("Sunny Village", "cozy cartoon animal village with mushroom houses and cobblestone paths"),
    ("Rainbow Hill", "colorful hillside dotted with berry bushes and fluttering butterflies"),
]

_THEMES = [
    {
        "lesson": "sharing brings double the happiness",
        "object": "glowing golden seed",
        "problem": "found a rare {obj} and wondered whether to keep it hidden",
        "action": "decided to share the {obj} with a hungry little friend",
        "reward": "a magical rainbow tree bloomed with sweet treats for everyone in {setting}",
        "title_hook": "The Magic {obj_title}",
    },
    {
        "lesson": "patience always brings the sweetest rewards",
        "object": "tiny starlight sprout",
        "problem": "wanted the {obj} to grow overnight and felt impatient",
        "action": "watered it gently every morning with kindness and care",
        "reward": "the {obj} blossomed into a giant glowing lantern flower that lit up {setting}",
        "title_hook": "Learns Patience",
    },
    {
        "lesson": "helping others makes you a true hero",
        "object": "lost silver bell",
        "problem": "heard someone crying near the stream in {setting} and saw a {obj}",
        "action": "followed the gentle chime and helped a tiny bird find its nest",
        "reward": "all the forest friends cheered and sang a happy song together",
        "title_hook": "And The Lost Bell",
    },
    {
        "lesson": "honesty is the brightest treasure of all",
        "object": "sparkling crystal pebble",
        "problem": "accidentally bumped a flower pot while chasing a {obj}",
        "action": "bravely told the truth and helped fix the garden right away",
        "reward": "everyone praised the honesty and gifted a crown of golden leaves",
        "title_hook": "Tells The Truth",
    },
    {
        "lesson": "teamwork can solve even the biggest problem",
        "object": "giant honeyberry",
        "problem": "tried to carry a {obj} up the hill all alone and got stuck",
        "action": "asked animal friends for help and pushed together with a smile",
        "reward": "they reached the top in no time and shared a joyful picnic",
        "title_hook": "And The Big Teamwork",
    },
]


def _merge_story_viral_tags(base_tags: list[str], idea: ViralVideoIdea, is_short: bool) -> list[str]:
    """Merge story SEO tags, Shorts viral tags, and top-performing reference video tags."""
    extra_pool = (
        ["shorts", "youtube shorts", "viral shorts", "3d kids shorts", "cartoon shorts", "hindi kids shorts"]
        if is_short
        else ["hindi kahaniya", "3d animated story", "moral stories for kids", "bedtime stories"]
    )
    merged: list[str] = []
    seen: set[str] = set()
    for tag in base_tags + extra_pool + list(idea.tags):
        clean = re.sub(r"[<>#]", "", str(tag)).strip()
        if not clean or len(clean) > 45:
            continue
        low = clean.lower()
        if low in seen:
            continue
        seen.add(low)
        merged.append(clean)
        if len(merged) >= 22:
            break
    return merged


def _local_dynamic_story(idea: ViralVideoIdea, is_short: bool = False) -> StoryPackage:
    """Generate a unique, varied 3D kids moral story locally without needing Gemini API."""
    seed_val = int(hashlib.sha256(f"{idea.video_id}:{idea.title}".encode("utf-8")).hexdigest()[:8], 16)
    rng = random.Random(seed_val)

    char_name, char_desc = rng.choice(_CHARACTERS)
    friend_name, friend_desc = rng.choice([c for c in _CHARACTERS if c[0] != char_name])
    setting_name, setting_desc = rng.choice(_SETTINGS)
    theme = rng.choice(_THEMES)

    obj = theme["object"]
    obj_title = obj.title()
    title_hook = theme["title_hook"].format(obj_title=obj_title)
    if is_short:
        title = f"✨ {char_name} {title_hook}! 🦊 3D Kids Story #Shorts"[:100]
    else:
        title = f"✨ {char_name} {title_hook} | 3D Cartoon Moral Story for Kids"[:100]

    character_sheet = f"{char_name}: 3D Pixar-style {char_desc}; {friend_name}: 3D Pixar-style {friend_desc}."
    moral = f"Remember, {theme['lesson']}!"

    problem_text = theme["problem"].format(obj=obj, setting=setting_name)
    action_text = theme["action"].format(obj=obj, setting=setting_name)
    reward_text = theme["reward"].format(obj=obj, setting=setting_name)

    scenes = [
        Scene(
            scene_number=1,
            narration=f"Once upon a time in {setting_name}, there lived {char_name}, a cheerful little friend with a big heart.",
            visual_prompt=f"3D Pixar Disney animation style, wide establishing shot of {char_desc} smiling happily in {setting_desc}, warm golden sunlight, vibrant colors, ultra detailed 3D render, no text",
            mood="warm",
        ),
        Scene(
            scene_number=2,
            narration=f"One sunny morning, {char_name} {problem_text}.",
            visual_prompt=f"3D Pixar Disney animation style, close-up of {char_desc} looking amazed with wide sparkling eyes at a {obj} in {setting_desc}, shallow depth of field, cinematic lighting, no text",
            mood="curious",
        ),
        Scene(
            scene_number=3,
            narration=f"Wait! {friend_name} walked by looking worried. What should I do? thought {char_name}.",
            visual_prompt=f"3D Pixar Disney animation style, {char_desc} noticing {friend_desc} looking sad in {setting_desc}, expressive cartoon faces, soft emotional lighting, 3D render, no text",
            mood="exciting",
        ),
        Scene(
            scene_number=4,
            narration=f"With a warm smile, {char_name} {action_text}.",
            visual_prompt=f"3D Pixar Disney animation style, heartwarming medium shot of {char_desc} and {friend_desc} helping each other in {setting_desc}, glowing warm sunbeams, no text",
            mood="heartwarming",
        ),
        Scene(
            scene_number=5,
            narration=f"Suddenly, {reward_text}!",
            visual_prompt=f"3D Pixar Disney animation style, magical glowing sparkles swirling around {char_desc} and {friend_desc} in {setting_desc}, colorful fireworks of light, joyful wonder, no text",
            mood="joyful",
        ),
        Scene(
            scene_number=6,
            narration=f"{char_name} and {friend_name} cheered together, knowing that {theme['lesson']}!",
            visual_prompt=f"3D Pixar Disney animation style, {char_desc} and {friend_desc} hugging and laughing together in {setting_desc}, golden sunset glow, Disney movie ending, no text",
            mood="joyful",
        ),
    ]

    base_tags = [
        "3d cartoon",
        "kids story",
        "moral story for kids",
        "bedtime story",
        "3d animation",
        "pixar style story",
        "kids moral stories",
        f"{char_name.lower()} story",
        "children cartoon",
        "storytime for kids",
    ]
    tags = _merge_story_viral_tags(base_tags, idea, is_short=is_short)

    hashtags = (
        "#Shorts #3DCartoon #KidsStory #ViralShorts #MoralStory #KidsAnimation"
        if is_short
        else "#3DCartoon #KidsStory #MoralStory #BedtimeStory #KidsAnimation"
    )
    description = (
        f"Join {char_name} and {friend_name} in {setting_name} for a heartwarming 3D cartoon moral story!\n"
        f"Moral of the story: {moral}\n\n"
        f"{hashtags}"
    )
    thumbnail_prompt = (
        f"Vibrant 3D Pixar-style {char_desc} and {friend_desc} in {setting_desc} with a glowing {obj}, joyful expression"
    )

    return StoryPackage(
        title=title,
        description=description,
        tags=tags,
        moral=moral,
        character_sheet=character_sheet,
        thumbnail_prompt=thumbnail_prompt,
        scenes=scenes,
    )


class StoryGenerator:
    """Generates an original kids 3D story (uses Gemini if configured, else dynamic local engine)."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def generate_story(self, idea: ViralVideoIdea, dry_run: bool = False) -> StoryPackage:
        is_short = self.config.video_format == "shorts"
        has_gemini = bool(self.config.gemini_api_key) and "your_gemini" not in self.config.gemini_api_key
        if not has_gemini:
            return _local_dynamic_story(idea, is_short=is_short)

        try:
            client = genai.Client(api_key=self.config.gemini_api_key)
            is_landscape = self.config.video_format == "landscape"
            scene_count = 18 if is_landscape else 6
            word_target = (
                "750 to 900 Hindi words (so the voiceover is at least 5 minutes long, about 42-50 Hindi words per scene)"
                if is_landscape
                else "85 to 115 words (fast-paced, punchy YouTube Shorts storytelling with a 2-second hook in Scene 1)"
            )
            shorts_instruction = (
                "\nFORMAT: YouTube SHORTS! Start Scene 1 with an attention-grabbing 2-second hook, include '#Shorts' in the title and description, and add viral Shorts tags."
                if is_short
                else ""
            )
            lang_instruction = (
                "Write the title, description, tags, moral, and ALL scene narrations in natural, warm, kid-friendly HINDI (Devanagari script). Keep visual_prompt in English."
                if self.config.story_language == "hi"
                else "Write everything in natural, kid-friendly English."
            )

            prompt = f"""
You are an expert 3D Pixar / Homework Headquarters style children's story writer and viral YouTube Kids SEO strategist.
Inspired by (but DO NOT copy) this top viral video in the category ({idea.view_count:,} views):
- Viral Title: {idea.title}
- Niche: {idea.niche}
- Reference Tags: {", ".join(idea.tags[:12])}

Style Reference: Warm family, school, and friendship 3D animated stories like Homework Headquarters (relatable kid & family characters, cozy warm amber/cream/sky-blue color palette, emotional life lessons on kindness, teamwork, honesty, or helping family).
{lang_instruction}{shorts_instruction}

Create a 100% ORIGINAL, heartwarming, high-retention 3D cartoon moral story for kids (ages 5-11).
Return ONLY valid JSON matching this exact schema:
{{
  "title": "High-CTR, curiosity-driven viral YouTube title with 1-2 emojis under 85 chars",
  "description": "Engaging YouTube description with viral keywords and 6 relevant hashtags",
  "tags": ["15 high-volume viral SEO tags mixing English and Hindi/Hinglish kids story keywords"],
  "moral": "One sentence moral of the story",
  "character_sheet": "Detailed consistent 3D Pixar/Homework Headquarters style human kid & family character descriptions",
  "thumbnail_prompt": "Vibrant warm 3D cartoon thumbnail scene description",
  "scenes": [
    {{
      "scene_number": 1,
      "narration": "Expressive storytelling narration for voiceover (3-4 sentences per scene for 5-minute stories)",
      "visual_prompt": "Detailed 3D animated scene prompt incorporating the exact character_sheet and warm cozy colors",
      "mood": "warm|curious|exciting|heartwarming|joyful",
      "setting": "home|school|garden"
    }}
  ]
}}
Generate exactly {scene_count} scenes. Keep total narration around {word_target}.
"""

            response = client.models.generate_content(
                model=self.config.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.85,
                    max_output_tokens=8192,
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
                    setting=str(s.get("setting", "home")),
                )
                for s in data["scenes"]
            ]

            raw_tags = [str(t) for t in data.get("tags", [])]
            return StoryPackage(
                title=str(data["title"])[:100],
                description=str(data["description"]),
                tags=_merge_story_viral_tags(raw_tags, idea, is_short=is_short),
                moral=str(data.get("moral", "")),
                character_sheet=str(data.get("character_sheet", "")),
                thumbnail_prompt=str(data.get("thumbnail_prompt", "")),
                scenes=scenes,
            )
        except Exception as exc:
            print(f"Gemini unavailable ({exc}); using local dynamic story generator.")
            return _local_dynamic_story(idea, is_short=is_short)
