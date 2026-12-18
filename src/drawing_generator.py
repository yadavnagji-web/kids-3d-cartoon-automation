"""Drawing & Coloring lesson blueprint generator (15+ curated vectors, 4-part Mega Episodes, & Gemini AI)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from google import genai
from google.genai import types

from config import Config
from src.story_generator import Scene, StoryPackage
from src.trend_finder import ViralVideoIdea


CANVAS_VIEWBOX = (800, 600)


@dataclass
class DrawStroke:
    """Single vector stroke animated with the drawing marker."""

    path_d: str
    stroke_width: float = 8.0
    color: str = "#1E293B"
    fill_on_draw: str | None = None


@dataclass
class ColorRegion:
    """Closed SVG shape filled step-by-step during the coloring phase."""

    region_id: str
    path_d: str
    fill_color: str
    highlight_color: str
    color_name_en: str
    color_name_hi: str
    part_name_en: str
    part_name_hi: str


@dataclass
class DrawingStep:
    """One narrated step (intro, draw outline, fill color, quiz showcase, or outro celebration)."""

    step_number: int
    phase: str  # "intro" | "draw" | "color" | "quiz" | "outro"
    step_label_hi: str
    step_label_en: str
    narration: str
    strokes: list[DrawStroke] = field(default_factory=list)
    regions: list[ColorRegion] = field(default_factory=list)
    pause_ratio: float = 0.14
    chapter_index: int = 1
    chapter_title_hi: str = ""
    chapter_title_en: str = ""
    quiz_highlight_chapter: int = 0


@dataclass
class DrawingPackage:
    """Complete drawing + coloring lesson (single or multi-chapter mega episode)."""

    topic_id: str
    subject_en: str
    subject_hi: str
    title: str
    description: str
    tags: list[str]
    moral: str
    palette: list[dict[str, str]]
    steps: list[DrawingStep]
    chapter_palettes: dict[int, list[dict[str, str]]] = field(default_factory=dict)
    chapter_subjects: dict[int, dict[str, str]] = field(default_factory=dict)
    chapter_topic_ids: list[str] = field(default_factory=list)

    def to_scenes(self) -> list[Scene]:
        return [
            Scene(
                scene_number=s.step_number,
                narration=s.narration,
                visual_prompt=s.step_label_en,
                mood="joyful" if s.phase in ("color", "quiz", "outro") else "warm",
                setting="studio",
            )
            for s in self.steps
        ]

    def to_story_package(self) -> StoryPackage:
        return StoryPackage(
            title=self.title,
            description=self.description,
            tags=self.tags,
            moral=self.moral,
            character_sheet=f"Draw & Color: {self.subject_en}",
            thumbnail_prompt=f"Learn to draw and color {self.subject_en}",
            scenes=self.to_scenes(),
        )


def _circle_path(cx: float, cy: float, r: float) -> str:
    return (
        f"M {cx - r:.1f} {cy:.1f} "
        f"A {r:.1f} {r:.1f} 0 1 0 {cx + r:.1f} {cy:.1f} "
        f"A {r:.1f} {r:.1f} 0 1 0 {cx - r:.1f} {cy:.1f} Z"
    )


def _rounded_rect_path(x: float, y: float, w: float, h: float, r: float = 10.0) -> str:
    r = min(r, w / 2.0, h / 2.0)
    return (
        f"M {x + r:.1f} {y:.1f} "
        f"L {x + w - r:.1f} {y:.1f} Q {x + w:.1f} {y:.1f} {x + w:.1f} {y + r:.1f} "
        f"L {x + w:.1f} {y + h - r:.1f} Q {x + w:.1f} {y + h:.1f} {x + w - r:.1f} {y + h:.1f} "
        f"L {x + r:.1f} {y + h:.1f} Q {x:.1f} {y + h:.1f} {x:.1f} {y + h - r:.1f} "
        f"L {x:.1f} {y + r:.1f} Q {x:.1f} {y:.1f} {x + r:.1f} {y:.1f} Z"
    )


def _star_path(cx: float, cy: float, outer_r: float, inner_r: float, points: int = 5) -> str:
    coords: list[str] = []
    for i in range(points * 2):
        ang = -math.pi / 2 + i * math.pi / points
        rad = outer_r if i % 2 == 0 else inner_r
        px = cx + rad * math.cos(ang)
        py = cy + rad * math.sin(ang)
        coords.append(f"{'M' if i == 0 else 'L'} {px:.1f} {py:.1f}")
    coords.append("Z")
    return " ".join(coords)


def _arch_ring_path(cx: float, cy: float, outer_r: float, inner_r: float) -> str:
    return (
        f"M {cx - outer_r:.1f} {cy:.1f} "
        f"A {outer_r:.1f} {outer_r:.1f} 0 0 1 {cx + outer_r:.1f} {cy:.1f} "
        f"L {cx + inner_r:.1f} {cy:.1f} "
        f"A {inner_r:.1f} {inner_r:.1f} 0 0 0 {cx - inner_r:.1f} {cy:.1f} Z"
    )


def _build_cute_house() -> dict[str, Any]:
    wall_p = "M 215 272 L 505 272 L 505 485 L 215 485 Z"
    roof_p = "M 172 272 L 360 125 L 548 272 Z"
    attic_p = _circle_path(360, 218, 22)
    chimney_p = "M 450 196 L 450 150 L 494 150 L 494 230 Z"
    chimney_cap_p = _rounded_rect_path(442, 134, 60, 16, 5)
    door_p = "M 325 485 L 325 405 C 325 365, 395 365, 395 405 L 395 485 Z"
    knob_p = _circle_path(380, 434, 5.5)
    win_l_p = _rounded_rect_path(240, 308, 62, 58, 8)
    win_r_p = _rounded_rect_path(418, 308, 62, 58, 8)
    trunk_p = "M 616 485 L 622 362 L 650 362 L 656 485 Z"
    crown_p = (
        "M 580 362 C 546 362, 542 314, 576 296 "
        "C 570 250, 616 226, 636 246 "
        "C 660 226, 704 252, 694 296 "
        "C 726 314, 720 362, 686 362 Z"
    )
    bush_p = (
        "M 96 485 C 84 452, 112 430, 136 446 "
        "C 150 420, 184 422, 192 448 "
        "C 210 442, 222 465, 215 485 Z"
    )
    sun_p = _circle_path(125, 112, 42)
    cloud_p = (
        "M 568 134 C 544 134, 540 100, 566 94 "
        "C 572 62, 616 56, 638 76 "
        "C 662 60, 698 76, 694 102 "
        "C 718 106, 714 134, 690 134 Z"
    )
    grass_p = "M 55 485 L 745 485"
    sun_rays = [
        DrawStroke("M 125 56 L 125 38", 6.5),
        DrawStroke("M 125 168 L 125 186", 6.5),
        DrawStroke("M 69 112 L 51 112", 6.5),
        DrawStroke("M 181 112 L 199 112", 6.5),
        DrawStroke("M 86 73 L 72 59", 6.5),
        DrawStroke("M 164 73 L 178 59", 6.5),
        DrawStroke("M 86 151 L 72 165", 6.5),
        DrawStroke("M 164 151 L 178 165", 6.5),
        DrawStroke(_circle_path(112, 105, 4.5), 4.0, fill_on_draw="#1E293B"),
        DrawStroke(_circle_path(138, 105, 4.5), 4.0, fill_on_draw="#1E293B"),
        DrawStroke("M 111 122 Q 125 134 139 122", 5.0),
    ]

    return {
        "topic_id": "cute_house",
        "subject_en": "Cute Happy House",
        "subject_hi": "प्यारा घर",
        "keywords": ["house", "home", "ghar", "cottage"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: प्यारा घर बनाना!",
                "label_en": "Let's Draw & Color a Cute House!",
                "narration_hi": "नमस्ते प्यारे बच्चों! आज हम सब मिलकर एक बहुत ही प्यारा सा घर बनाना और उसमें सुंदर रंग भरना सीखेंगे। अपनी पेंसिल और रंग तैयार रखो!",
                "narration_en": "Hello little artists! Today we will learn how to draw a cute happy house and color it step by step. Grab your pencil and colors!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: घर की दीवार और ज़मीन",
                "label_en": "Step 1: Draw the House Wall",
                "narration_hi": "सबसे पहले नीचे एक सीधी ज़मीन की लाइन खींचते हैं, और फिर घर की दीवार के लिए एक बड़ा चौकोर बनाते हैं।",
                "narration_en": "First, draw a straight ground line at the bottom, and then draw a big square for the walls of our house.",
                "strokes": [DrawStroke(grass_p, 8.0), DrawStroke(wall_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: छत और चिमनी बनाएं",
                "label_en": "Step 2: Draw Roof & Chimney",
                "narration_hi": "बहुत बढ़िया! अब दीवार के ऊपर एक बड़ी तिकोनी छत बनाते हैं, अंदर एक गोल खिड़की और साइड में छोटी चिमनी जोड़ते हैं।",
                "narration_en": "Awesome! Now draw a cozy triangle roof on top, a round attic window in the middle, and a little chimney on the right.",
                "strokes": [
                    DrawStroke(roof_p, 9.0),
                    DrawStroke(attic_p, 7.0),
                    DrawStroke(chimney_p, 8.0),
                    DrawStroke(chimney_cap_p, 7.5),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 3: दरवाज़ा और खिड़कियां",
                "label_en": "Step 3: Draw Door & Windows",
                "narration_hi": "अब बीच में एक गोल ऊपर वाला प्यारा दरवाज़ा और उसके हैंडल के साथ दोनों तरफ दो चौकोर खिड़कियां बना लेते हैं।",
                "narration_en": "Next, let's draw an arched front door with a tiny doorknob in the center, and two cheerful windows on each side.",
                "strokes": [
                    DrawStroke(door_p, 8.5),
                    DrawStroke(knob_p, 4.5, fill_on_draw="#1E293B"),
                    DrawStroke(win_l_p, 7.5),
                    DrawStroke("M 271 308 L 271 366", 5.5),
                    DrawStroke("M 240 337 L 302 337", 5.5),
                    DrawStroke(win_r_p, 7.5),
                    DrawStroke("M 449 308 L 449 366", 5.5),
                    DrawStroke("M 418 337 L 480 337", 5.5),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 4: पेड़, बादल और सूरज",
                "label_en": "Step 4: Draw Tree, Cloud & Sun",
                "narration_hi": "अब घर के पास एक हरा-भरा पेड़, छोटी झाड़ी, आसमान में रुई जैसा बादल और मुस्कुराता हुआ सूरज बनाते हैं। हमारी ड्राइंग तैयार है!",
                "narration_en": "Now add a leafy tree next to the house, a little bush, a fluffy cloud, and a smiling sun in the sky. Our outline is complete!",
                "strokes": [
                    DrawStroke(trunk_p, 8.0),
                    DrawStroke(crown_p, 8.5),
                    DrawStroke(bush_p, 8.0),
                    DrawStroke(cloud_p, 7.5),
                    DrawStroke(sun_p, 8.0),
                    *sun_rays,
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल छत (Red)",
                "label_en": "Color Time: Red Roof!",
                "narration_hi": "अब रंग भरने की बारी! सबसे पहले घर की छत और चिमनी में चमकदार लाल रंग, यानी रेड कलर भरते हैं!",
                "narration_en": "Now it's coloring time! First, let's fill the roof and chimney cap with bright Red color!",
                "strokes": [],
                "regions": [
                    ColorRegion("roof", roof_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Roof", "छत"),
                    ColorRegion("chimney_cap", chimney_cap_p, "#DC2626", "#FCA5A5", "Red", "लाल", "Chimney Cap", "चिमनी कैप"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीली दीवार (Yellow)",
                "label_en": "Color Time: Sunny Yellow Wall!",
                "narration_hi": "वाह, लाल छत बहुत सुंदर लग रही है! अब घर की दीवार में प्यारा पीला रंग, यानी येलो कलर भरते हैं।",
                "narration_en": "The red roof looks lovely! Now let's paint the house walls with cheerful sunny Yellow color.",
                "strokes": [],
                "regions": [
                    ColorRegion("wall", wall_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Wall", "दीवार"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: भूरा दरवाज़ा (Brown)",
                "label_en": "Color Time: Brown Door & Trunk!",
                "narration_hi": "अब लकड़ी के दरवाज़े और पेड़ के तने में भूरा रंग, यानी ब्राउन कलर भरते हैं, और चिमनी में थोड़ा नारंगी रंग!",
                "narration_en": "Next, let's color the wooden door and the tree trunk in warm Brown color, and add a touch of Orange to the chimney.",
                "strokes": [],
                "regions": [
                    ColorRegion("door", door_p, "#92400E", "#D97706", "Brown", "भूरा", "Door", "दरवाज़ा"),
                    ColorRegion("trunk", trunk_p, "#A16207", "#CA8A04", "Brown", "भूरा", "Tree Trunk", "तना"),
                    ColorRegion("chimney", chimney_p, "#FB923C", "#FDBA74", "Orange", "नारंगी", "Chimney", "चिमनी"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: नीली खिड़कियां (Blue)",
                "label_en": "Color Time: Sky Blue Windows & Cloud!",
                "narration_hi": "शाबाश! अब घर की खिड़कियों और आसमान के बादल में ठंडा-ठंडा आसमानी नीला रंग, यानी स्काई ब्लू भरते हैं!",
                "narration_en": "Great job! Now let's fill the windows and the fluffy cloud with cool Sky Blue color!",
                "strokes": [],
                "regions": [
                    ColorRegion("win_l", win_l_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Left Window", "खिड़की"),
                    ColorRegion("win_r", win_r_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Right Window", "खिड़की"),
                    ColorRegion("attic", attic_p, "#7DD3FC", "#E0F2FE", "Sky Blue", "आसमानी", "Attic Window", "गोल खिड़की"),
                    ColorRegion("cloud", cloud_p, "#BAE6FD", "#F0F9FF", "Sky Blue", "आसमानी", "Cloud", "बादल"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: हरा पेड़ और सुनहरा सूरज!",
                "label_en": "Color Time: Green Tree & Golden Sun!",
                "narration_hi": "आखिर में पेड़ और झाड़ी में ताज़ा हरा रंग, यानी ग्रीन कलर, और हमारे मुस्कुराते सूरज में सुनहरा नारंगी रंग भरते हैं!",
                "narration_en": "Finally, let's paint the tree and bush with fresh Green color, and fill our happy sun with bright Golden Orange!",
                "strokes": [],
                "regions": [
                    ColorRegion("crown", crown_p, "#22C55E", "#86EFAC", "Green", "हरा", "Tree", "पेड़"),
                    ColorRegion("bush", bush_p, "#4ADE80", "#BBF7D0", "Green", "हरा", "Bush", "झाड़ी"),
                    ColorRegion("sun", sun_p, "#FB923C", "#FDE047", "Orange", "नारंगी", "Sun", "सूरज"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! हमारा प्यारा घर तैयार है! 🌟",
                "label_en": "Hooray! Our Colorful House is Ready! 🌟",
                "narration_hi": "ताली बजाओ बच्चों! हमारा सुंदर रंग-बिरंगा घर बनकर तैयार हो गया है। अगर आपको ड्राइंग करने में मज़ा आया, तो किड्सहोम को लाइक और सब्सक्राइब ज़रूर करें!",
                "narration_en": "Hooray! Look at our bright and colorful house! If you had fun drawing and coloring today, hit like and subscribe to Kidshome!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_cute_apple() -> dict[str, Any]:
    apple_p = (
        "M 400 220 C 350 185, 235 205, 240 330 "
        "C 245 450, 330 505, 385 485 "
        "C 395 481, 405 481, 415 485 "
        "C 470 505, 555 450, 560 330 "
        "C 565 205, 450 185, 400 220 Z"
    )
    stem_p = "M 392 222 C 390 175, 402 140, 422 128 L 434 138 C 416 154, 410 182, 410 222 Z"
    leaf_p = "M 412 180 C 440 125, 520 128, 530 175 C 495 210, 438 205, 412 180 Z"
    shine_p = "M 285 268 C 272 292, 270 325, 282 350"
    eye_l_p = _circle_path(345, 335, 16)
    eye_r_p = _circle_path(455, 335, 16)
    cheek_l_p = _circle_path(312, 372, 16)
    cheek_r_p = _circle_path(488, 372, 16)
    smile_p = "M 368 370 Q 400 404 432 370"

    return {
        "topic_id": "cute_apple",
        "subject_en": "Smiling Red Apple",
        "subject_hi": "मुस्कुराता सेब",
        "keywords": ["apple", "seb", "fruit", "phal"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
            {"hex": "#FDA4AF", "name_en": "Pink", "name_hi": "गुलाबी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: मुस्कुराता सेब!",
                "label_en": "Let's Draw & Color a Smiling Apple!",
                "narration_hi": "नमस्ते बच्चों! आज हम एक रसीला, मुस्कुराता हुआ सेब बनाना और उसमें रंग भरना सीखेंगे।",
                "narration_en": "Hi friends! Today we are going to draw and color a cute smiling apple!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: सेब का गोल आकार",
                "label_en": "Step 1: Draw Apple Outline",
                "narration_hi": "सबसे पहले दो प्यारे घुमावदार कर्व जोड़कर सेब का बड़ा आकार बनाते हैं।",
                "narration_en": "First, draw two smooth round curves to form the plump shape of our apple.",
                "strokes": [DrawStroke(apple_p, 10.0), DrawStroke(shine_p, 6.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: डंठल और हरी पत्ती",
                "label_en": "Step 2: Draw Stem & Leaf",
                "narration_hi": "अब सेब के ऊपर एक छोटी डंडी और उसके पास एक सुंदर पत्ती बना देते हैं।",
                "narration_en": "Now draw a cute little stem on top and a fresh leaf beside it.",
                "strokes": [DrawStroke(stem_p, 8.0), DrawStroke(leaf_p, 8.5), DrawStroke("M 418 178 Q 470 164 510 172", 5.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 3: प्यारी आंखें और मुस्कान",
                "label_en": "Step 3: Draw Cute Eyes & Smile",
                "narration_hi": "अब सेब पर दो गोल-गोल आंखें, प्यारी मुस्कान और गोल गाल बना देते हैं!",
                "narration_en": "Let's give our apple two bright eyes, rosy cheeks, and a happy little smile!",
                "strokes": [
                    DrawStroke(eye_l_p, 5.0, fill_on_draw="#1E293B"),
                    DrawStroke(eye_r_p, 5.0, fill_on_draw="#1E293B"),
                    DrawStroke(smile_p, 7.0),
                    DrawStroke(cheek_l_p, 4.5),
                    DrawStroke(cheek_r_p, 4.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल सेब (Red)",
                "label_en": "Color Time: Bright Red Apple!",
                "narration_hi": "अब रंग भरते हैं! सेब के अंदर भरेंगे ताज़ा लाल रंग, यानी रेड कलर, और गालों में गुलाबी!",
                "narration_en": "Let's color our apple juicy Red, and make the cheeks sweet Pink!",
                "strokes": [],
                "regions": [
                    ColorRegion("apple", apple_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Apple", "सेब"),
                    ColorRegion("cheek_l", cheek_l_p, "#FDA4AF", "#FFE4E6", "Pink", "गुलाबी", "Cheek", "गाल"),
                    ColorRegion("cheek_r", cheek_r_p, "#FDA4AF", "#FFE4E6", "Pink", "गुलाबी", "Cheek", "गाल"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: भूरी डंडी और हरी पत्ती!",
                "label_en": "Color Time: Brown Stem & Green Leaf!",
                "narration_hi": "अब डंडी में भरते हैं भूरा रंग, यानी ब्राउन कलर, और पत्ती में ताज़ा हरा रंग, यानी ग्रीन कलर!",
                "narration_en": "Now color the stem warm Brown and fill the leaf with fresh Green!",
                "strokes": [],
                "regions": [
                    ColorRegion("stem", stem_p, "#92400E", "#D97706", "Brown", "भूरा", "Stem", "डंडी"),
                    ColorRegion("leaf", leaf_p, "#22C55E", "#86EFAC", "Green", "हरा", "Leaf", "पत्ती"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! रसीला लाल सेब तैयार! 🍎",
                "label_en": "Yay! Yummy Red Apple is Ready! 🍎",
                "narration_hi": "वाह! हमारा मुस्कुराता हुआ लाल सेब तैयार है। वीडियो पसंद आया तो लाइक और सब्सक्राइब ज़रूर करें!",
                "narration_en": "Hooray! Our smiling red apple looks awesome! Subscribe to Kidshome for more drawing fun!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_rainbow_butterfly() -> dict[str, Any]:
    body_p = "M 384 220 C 384 195, 416 195, 416 220 L 414 420 C 414 452, 386 452, 386 420 Z"
    head_p = _circle_path(400, 190, 30)
    wing_tl = "M 384 245 C 280 140, 145 190, 185 310 C 210 360, 310 350, 384 315 Z"
    wing_tr = "M 416 245 C 520 140, 655 190, 615 310 C 590 360, 490 350, 416 315 Z"
    wing_bl = "M 384 325 C 295 345, 200 410, 248 475 C 288 518, 360 455, 384 395 Z"
    wing_br = "M 416 325 C 505 345, 600 410, 552 475 C 512 518, 440 455, 416 395 Z"
    spot_tl = _circle_path(255, 255, 34)
    spot_tr = _circle_path(545, 255, 34)
    spot_bl = _circle_path(295, 418, 24)
    spot_br = _circle_path(505, 418, 24)

    return {
        "topic_id": "rainbow_butterfly",
        "subject_en": "Rainbow Butterfly",
        "subject_hi": "रंग-बिरंगी तितली",
        "keywords": ["butterfly", "titli", "insect", "rainbow"],
        "palette": [
            {"hex": "#EC4899", "name_en": "Pink", "name_hi": "गुलाबी"},
            {"hex": "#A855F7", "name_en": "Purple", "name_hi": "बैंगनी"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: रंग-बिरंगी तितली!",
                "label_en": "Let's Draw a Rainbow Butterfly!",
                "narration_hi": "नमस्ते बच्चों! आज हम एक सुंदर सी उड़ती हुई तितली बनाना और उसे इंद्रधनुष के रंगों से सजाना सीखेंगे!",
                "narration_en": "Hello kids! Today let's draw a beautiful butterfly and color its wings with bright rainbow colors!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: तितली का सिर और शरीर",
                "label_en": "Step 1: Draw Head & Body",
                "narration_hi": "सबसे पहले बीच में एक गोल सिर, प्यारा शरीर और ऊपर दो मुड़ी हुई एंटीना बनाते हैं।",
                "narration_en": "First, draw a cute round head, an oval body in the center, and two curly antennae on top.",
                "strokes": [
                    DrawStroke(head_p, 8.5),
                    DrawStroke(body_p, 8.5),
                    DrawStroke("M 386 164 Q 355 110 330 125", 6.0),
                    DrawStroke("M 414 164 Q 445 110 470 125", 6.0),
                    DrawStroke(_circle_path(388, 184, 5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(412, 184, 5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 390 198 Q 400 208 410 198", 4.5),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: ऊपर के बड़े पंख",
                "label_en": "Step 2: Draw Upper Wings",
                "narration_hi": "अब दोनों तरफ दो बड़े और सुंदर ऊपर वाले पंख बनाते हैं।",
                "narration_en": "Now draw two big, graceful upper wings on the left and right sides.",
                "strokes": [DrawStroke(wing_tl, 9.0), DrawStroke(wing_tr, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 3: नीचे के पंख और डिज़ाइन",
                "label_en": "Step 3: Draw Lower Wings & Spots",
                "narration_hi": "अब नीचे के छोटे पंख जोड़ते हैं और चारों पंखों पर गोल-गोल सुंदर बिंदु बनाते हैं!",
                "narration_en": "Now let's add the lower wings and draw cheerful circular spots on every wing!",
                "strokes": [
                    DrawStroke(wing_bl, 9.0),
                    DrawStroke(wing_br, 9.0),
                    DrawStroke(spot_tl, 7.0),
                    DrawStroke(spot_tr, 7.0),
                    DrawStroke(spot_bl, 6.5),
                    DrawStroke(spot_br, 6.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: गुलाबी पंख (Pink)",
                "label_en": "Color Time: Bright Pink Wings!",
                "narration_hi": "चलो रंग भरते हैं! ऊपर के बड़े पंखों में भरते हैं चमकदार गुलाबी रंग, यानी पिंक कलर!",
                "narration_en": "Let's start coloring! Fill the big upper wings with vibrant Pink color!",
                "strokes": [],
                "regions": [
                    ColorRegion("wing_tl", wing_tl, "#EC4899", "#F9A8D4", "Pink", "गुलाबी", "Top Left Wing", "पंख"),
                    ColorRegion("wing_tr", wing_tr, "#EC4899", "#F9A8D4", "Pink", "गुलाबी", "Top Right Wing", "पंख"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: बैंगनी और नीले पंख!",
                "label_en": "Color Time: Purple & Sky Blue!",
                "narration_hi": "अब नीचे के पंखों में बैंगनी रंग, यानी पर्पल, और बीच के शरीर में आसमानी नीला रंग भरते हैं!",
                "narration_en": "Now fill the lower wings with Purple and the body with Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("wing_bl", wing_bl, "#A855F7", "#D8B4FE", "Purple", "बैंगनी", "Lower Wing", "निचला पंख"),
                    ColorRegion("wing_br", wing_br, "#A855F7", "#D8B4FE", "Purple", "बैंगनी", "Lower Wing", "निचला पंख"),
                    ColorRegion("body", body_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Body", "शरीर"),
                    ColorRegion("head", head_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Head", "सिर"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीले और हरे बिंदु!",
                "label_en": "Color Time: Yellow & Green Spots!",
                "narration_hi": "आखिर में पंखों के गोल बिंदुओं में पीला और हरा रंग भरकर तितली को चमका देते हैं!",
                "narration_en": "Finally, fill the wing spots with sunny Yellow and fresh Green!",
                "strokes": [],
                "regions": [
                    ColorRegion("spot_tl", spot_tl, "#FACC15", "#FEF08A", "Yellow", "पीला", "Wing Spot", "बिंदु"),
                    ColorRegion("spot_tr", spot_tr, "#FACC15", "#FEF08A", "Yellow", "पीला", "Wing Spot", "बिंदु"),
                    ColorRegion("spot_bl", spot_bl, "#22C55E", "#86EFAC", "Green", "हरा", "Wing Spot", "बिंदु"),
                    ColorRegion("spot_br", spot_br, "#22C55E", "#86EFAC", "Green", "हरा", "Wing Spot", "बिंदु"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! सुंदर तितली उड़ने को तैयार! 🦋",
                "label_en": "Hooray! Rainbow Butterfly Ready! 🦋",
                "narration_hi": "वाह! हमारी रंग-बिरंगी तितली उड़ने के लिए तैयार है! लाइक और सब्सक्राइब करना न भूलें!",
                "narration_en": "Hooray! Our rainbow butterfly is ready to fly! Like and subscribe to Kidshome!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_space_rocket() -> dict[str, Any]:
    nose_p = "M 400 85 C 350 135, 336 185, 336 210 L 464 210 C 464 185, 450 135, 400 85 Z"
    body_p = "M 336 210 L 464 210 L 464 405 L 336 405 Z"
    fin_l_p = "M 336 305 C 282 325, 272 395, 286 435 L 336 405 Z"
    fin_r_p = "M 464 305 C 518 325, 528 395, 514 435 L 464 405 Z"
    win_outer_p = _circle_path(400, 290, 42)
    win_inner_p = _circle_path(400, 290, 26)
    flame_p = "M 358 405 C 345 460, 378 510, 400 535 C 422 510, 455 460, 442 405 Z"
    star1_p = _star_path(160, 185, 44, 19)
    planet_p = _circle_path(635, 190, 45)

    return {
        "topic_id": "space_rocket",
        "subject_en": "Space Rocket Ship",
        "subject_hi": "अंतरिक्ष रॉकेट",
        "keywords": ["rocket", "space", "astronaut", "spaceship"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
            {"hex": "#A855F7", "name_en": "Purple", "name_hi": "बैंगनी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: स्पेस रॉकेट!",
                "label_en": "Let's Draw a Space Rocket!",
                "narration_hi": "थ्री, टू, वन... ब्लास्ट ऑफ! आज हम चांद-तारों की सैर करने वाला एक सुपर कूल रॉकेट बनाएंगे और रंग भरेंगे!",
                "narration_en": "Three, two, one... blast off! Today let's draw and color a super cool space rocket ship!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: रॉकेट का नोक और शरीर",
                "label_en": "Step 1: Draw Rocket Body & Nose",
                "narration_hi": "सबसे पहले रॉकेट का बीच वाला शरीर और ऊपर तिकोना नोक बनाते हैं।",
                "narration_en": "First, draw the rectangular rocket body and a pointy nose cone on top.",
                "strokes": [DrawStroke(body_p, 9.0), DrawStroke(nose_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: पंख, खिड़की और आग",
                "label_en": "Step 2: Draw Fins, Window & Flame",
                "narration_hi": "अब दोनों तरफ उड़ने वाले पंख, बीच में गोल खिड़की और नीचे रॉकेट की तेज़ आग बनाते हैं!",
                "narration_en": "Now add two side fins, a round space window in the middle, and rocket flames at the bottom!",
                "strokes": [
                    DrawStroke(fin_l_p, 8.5),
                    DrawStroke(fin_r_p, 8.5),
                    DrawStroke(win_outer_p, 8.0),
                    DrawStroke(win_inner_p, 6.5),
                    DrawStroke(flame_p, 8.0),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 3: तारे और ग्रह बनाएं",
                "label_en": "Step 3: Draw Star & Planet",
                "narration_hi": "अंतरिक्ष में चमकता हुआ तारा और एक प्यारा ग्रह भी बना लेते हैं!",
                "narration_en": "Let's also draw a shining star and a ringed planet in space!",
                "strokes": [
                    DrawStroke(star1_p, 7.5),
                    DrawStroke(planet_p, 8.0),
                    DrawStroke("M 575 215 Q 635 180 695 165", 6.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल और नीला रॉकेट!",
                "label_en": "Color Time: Red & Blue Rocket!",
                "narration_hi": "अब नोक और पंखों में चमकदार लाल रंग और खिड़की में आसमानी नीला रंग भरते हैं!",
                "narration_en": "Let's color the nose cone and fins bright Red, and the window cool Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("nose", nose_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Nose", "नोक"),
                    ColorRegion("fin_l", fin_l_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Fin", "पंख"),
                    ColorRegion("fin_r", fin_r_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Fin", "पंख"),
                    ColorRegion("win_inner", win_inner_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Window", "खिड़की"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीला, नारंगी और बैंगनी!",
                "label_en": "Color Time: Yellow, Orange & Purple!",
                "narration_hi": "अब आग में नारंगी, तारे और शरीर में पीला, और ग्रह में बैंगनी रंग भर देते हैं!",
                "narration_en": "Now fill the flame with Orange, the star and body with Yellow, and the planet with Purple!",
                "strokes": [],
                "regions": [
                    ColorRegion("flame", flame_p, "#FB923C", "#FDE047", "Orange", "नारंगी", "Flame", "आग"),
                    ColorRegion("body", body_p, "#E2E8F0", "#FFFFFF", "Silver", "चांदी", "Body", "शरीर"),
                    ColorRegion("star", star1_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Star", "तारा"),
                    ColorRegion("planet", planet_p, "#A855F7", "#D8B4FE", "Purple", "बैंगनी", "Planet", "ग्रह"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "रॉकेट अंतरिक्ष के लिए तैयार! 🚀",
                "label_en": "Rocket Ready for Launch! 🚀",
                "narration_hi": "शाबाश! हमारा सुपर रॉकेट अंतरिक्ष में जाने के लिए तैयार है! किड्सहोम को सब्सक्राइब ज़रूर करें!",
                "narration_en": "Great job! Our space rocket is ready for launch! Subscribe to Kidshome for more fun!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_ice_cream_cone() -> dict[str, Any]:
    cone_p = "M 315 315 L 485 315 L 400 520 Z"
    scoop_b = "M 295 315 C 290 245, 360 220, 400 235 C 440 220, 510 245, 505 315 Z"
    scoop_t = "M 325 245 C 320 170, 480 170, 475 245 Z"
    cherry_p = _circle_path(400, 152, 24)
    return {
        "topic_id": "ice_cream",
        "subject_en": "Yummy Ice Cream Cone",
        "subject_hi": "प्यारी आइसक्रीम",
        "keywords": ["ice cream", "cone", "dessert", "icecream"],
        "palette": [
            {"hex": "#F59E0B", "name_en": "Golden", "name_hi": "सुनहरा"},
            {"hex": "#F472B6", "name_en": "Pink", "name_hi": "गुलाबी"},
            {"hex": "#4ADE80", "name_en": "Mint Green", "name_hi": "हरा"},
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: यमी आइसक्रीम!",
                "label_en": "Let's Draw a Yummy Ice Cream!",
                "narration_hi": "नमस्ते बच्चों! आज हम दो स्कूप और लाल चेरी वाली एक स्वादिष्ट आइसक्रीम बनाना और रंग भरना सीखेंगे!",
                "narration_en": "Hi kids! Today let's draw and color a delicious double-scoop ice cream cone with a cherry on top!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: तिकोना कोन बनाएं",
                "label_en": "Step 1: Draw Waffle Cone",
                "narration_hi": "सबसे पहले एक लंबा तिकोना कोन और उस पर क्रिस-क्रॉस लाइनें बनाते हैं।",
                "narration_en": "First, draw a tall triangle for the cone and add crisscross waffle lines.",
                "strokes": [
                    DrawStroke(cone_p, 9.0),
                    DrawStroke("M 340 365 L 445 315", 5.0),
                    DrawStroke("M 365 425 L 465 360", 5.0),
                    DrawStroke("M 355 315 L 445 415", 5.0),
                    DrawStroke("M 405 315 L 460 375", 5.0),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: आइसक्रीम स्कूप और चेरी",
                "label_en": "Step 2: Draw Scoops & Cherry",
                "narration_hi": "अब कोन के ऊपर दो गोल-मटोल स्कूप, ऊपर प्यारी लाल चेरी और एक खुश मुस्कान बना देते हैं!",
                "narration_en": "Now draw two fluffy ice cream scoops, a shiny cherry on top, and a happy kawaii face!",
                "strokes": [
                    DrawStroke(scoop_b, 9.0),
                    DrawStroke(scoop_t, 9.0),
                    DrawStroke(cherry_p, 7.5),
                    DrawStroke("M 400 128 Q 415 100 432 104", 5.5),
                    DrawStroke(_circle_path(372, 212, 6), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(428, 212, 6), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 384 226 Q 400 240 416 226", 5.0),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: सुनहरा कोन और हरा स्कूप!",
                "label_en": "Color Time: Golden Cone & Mint Scoop!",
                "narration_hi": "अब कोन में सुनहरा भूरा रंग और नीचे वाले स्कूप में ठंडा मिंट हरा रंग भरते हैं!",
                "narration_en": "Let's color the waffle cone Golden Brown and the lower scoop fresh Mint Green!",
                "strokes": [],
                "regions": [
                    ColorRegion("cone", cone_p, "#F59E0B", "#FDE68A", "Golden", "सुनहरा", "Cone", "कोन"),
                    ColorRegion("scoop_b", scoop_b, "#4ADE80", "#BBF7D0", "Mint Green", "हरा", "Mint Scoop", "स्कूप"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: गुलाबी स्कूप और लाल चेरी!",
                "label_en": "Color Time: Pink Scoop & Red Cherry!",
                "narration_hi": "अब ऊपर के स्कूप में स्ट्रॉबेरी गुलाबी रंग और चेरी में चमकदार लाल रंग भरते हैं!",
                "narration_en": "Now fill the top scoop with sweet Strawberry Pink and the cherry with bright Red!",
                "strokes": [],
                "regions": [
                    ColorRegion("scoop_t", scoop_t, "#F472B6", "#FBCFE8", "Pink", "गुलाबी", "Pink Scoop", "स्कूप"),
                    ColorRegion("cherry", cherry_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Cherry", "चेरी"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! स्वादिष्ट आइसक्रीम तैयार! 🍦",
                "label_en": "Yum! Ice Cream Cone is Ready! 🍦",
                "narration_hi": "मज़ा आ गया! हमारी रंग-बिरंगी आइसक्रीम तैयार है! किड्सहोम को लाइक और सब्सक्राइब करें!",
                "narration_en": "Yummy! Look how colorful our ice cream is! Like and subscribe to Kidshome!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_cute_fish() -> dict[str, Any]:
    body_p = "M 220 315 C 275 205, 480 205, 550 315 C 480 425, 275 425, 220 315 Z"
    tail_p = "M 545 315 L 650 230 C 635 290, 635 340, 650 400 Z"
    fin_top_p = "M 340 232 C 365 170, 445 170, 455 234 Z"
    fin_bot_p = "M 365 398 C 380 450, 435 450, 445 398 Z"
    eye_p = _circle_path(295, 290, 22)
    bubble1 = _circle_path(165, 250, 18)
    bubble2 = _circle_path(135, 195, 13)
    bubble3 = _circle_path(175, 145, 10)
    return {
        "topic_id": "cute_fish",
        "subject_en": "Happy Little Fish",
        "subject_hi": "प्यारी मछली",
        "keywords": ["fish", "machli", "ocean", "sea"],
        "palette": [
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#EC4899", "name_en": "Pink", "name_hi": "गुलाबी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: प्यारी मछली!",
                "label_en": "Let's Draw a Happy Fish!",
                "narration_hi": "नमस्ते बच्चों! आज हम पानी में तैरती हुई एक प्यारी मछली बनाना और उसमें रंग भरना सीखेंगे!",
                "narration_en": "Hello kids! Today let's draw and color a happy little fish swimming in the water!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: मछली का शरीर और पूंछ",
                "label_en": "Step 1: Draw Body & Tail",
                "narration_hi": "सबसे पहले मछली का गोल-मटोल शरीर और पीछे एक सुंदर पूंछ बनाते हैं।",
                "narration_en": "First, draw a smooth oval fish body and add a cute fan tail at the back.",
                "strokes": [DrawStroke(body_p, 9.0), DrawStroke(tail_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: पंख, आंख और बुलबुले",
                "label_en": "Step 2: Draw Fins, Face & Bubbles",
                "narration_hi": "अब ऊपर और नीचे के पंख, बड़ी सी आंख, मुस्कान और पानी के छोटे-छोटे बुलबुले बना देते हैं!",
                "narration_en": "Now draw the top and bottom fins, a big bright eye, a sweet smile, and floating water bubbles!",
                "strokes": [
                    DrawStroke(fin_top_p, 8.0),
                    DrawStroke(fin_bot_p, 8.0),
                    DrawStroke("M 355 242 Q 375 315 355 388", 6.5),
                    DrawStroke(eye_p, 6.5),
                    DrawStroke(_circle_path(292, 290, 10), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 248 332 Q 272 350 296 334", 5.5),
                    DrawStroke(bubble1, 5.5),
                    DrawStroke(bubble2, 5.0),
                    DrawStroke(bubble3, 4.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: नारंगी मछली (Orange)",
                "label_en": "Color Time: Bright Orange Fish!",
                "narration_hi": "अब मछली के शरीर में भरते हैं चमकदार नारंगी रंग, यानी ऑरेंज कलर!",
                "narration_en": "Let's color our little fish bright cheerful Orange!",
                "strokes": [],
                "regions": [
                    ColorRegion("body", body_p, "#FB923C", "#FDBA74", "Orange", "नारंगी", "Body", "शरीर"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीली पूंछ और नीले बुलबुले!",
                "label_en": "Color Time: Yellow Fins & Blue Bubbles!",
                "narration_hi": "अब पूंछ में गुलाबी, पंखों में पीला और बुलबुलों में आसमानी नीला रंग भरते हैं!",
                "narration_en": "Now color the tail Pink, the fins sunny Yellow, and the bubbles Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("tail", tail_p, "#EC4899", "#F9A8D4", "Pink", "गुलाबी", "Tail", "पूंछ"),
                    ColorRegion("fin_top", fin_top_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Top Fin", "पंख"),
                    ColorRegion("fin_bot", fin_bot_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Bottom Fin", "पंख"),
                    ColorRegion("b1", bubble1, "#38BDF8", "#E0F2FE", "Sky Blue", "आसमानी", "Bubble", "बुलबुला"),
                    ColorRegion("b2", bubble2, "#38BDF8", "#E0F2FE", "Sky Blue", "आसमानी", "Bubble", "बुलबुला"),
                    ColorRegion("b3", bubble3, "#38BDF8", "#E0F2FE", "Sky Blue", "आसमानी", "Bubble", "बुलबुला"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! जल की रानी मछली तैयार! 🐟",
                "label_en": "Splash! Happy Little Fish Ready! 🐟",
                "narration_hi": "वाह! हमारी प्यारी मछली तैरने को तैयार है! वीडियो को लाइक और सब्सक्राइब ज़रूर करें!",
                "narration_en": "Splash! Look at our colorful little fish! Subscribe to Kidshome for more drawing videos!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_happy_car() -> dict[str, Any]:
    road_p = "M 75 458 L 725 458"
    body_p = (
        "M 155 400 L 155 320 C 155 292, 180 282, 215 282 L 590 282 "
        "C 625 282, 645 305, 645 342 L 645 400 L 590 400 "
        "A 58 58 0 0 0 474 400 L 328 400 A 58 58 0 0 0 212 400 Z"
    )
    cabin_p = "M 252 282 L 302 194 C 316 172, 338 168, 370 168 L 492 168 C 524 168, 545 182, 565 215 L 600 282 Z"
    win_l_p = "M 282 268 L 318 202 C 326 190, 340 186, 362 186 L 412 186 L 412 268 Z"
    win_r_p = "M 432 186 L 490 186 C 512 186, 526 196, 540 220 L 566 268 L 432 268 Z"
    wheel_l_p = _circle_path(270, 404, 54)
    wheel_r_p = _circle_path(532, 404, 54)
    hub_l_p = _circle_path(270, 404, 24)
    hub_r_p = _circle_path(532, 404, 24)
    light_p = _rounded_rect_path(612, 308, 30, 34, 10)
    return {
        "topic_id": "happy_car",
        "subject_en": "Cute Toy Car",
        "subject_hi": "प्यारी कार",
        "keywords": ["car", "vehicle", "gadi", "truck", "toy"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#334155", "name_en": "Black", "name_hi": "काला"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: प्यारी कार!",
                "label_en": "Let's Draw a Cute Car!",
                "narration_hi": "पीप-पीप! आज हम एक तेज़ दौड़ने वाली प्यारी कार बनाना और उसमें चमकदार रंग भरना सीखेंगे!",
                "narration_en": "Beep-beep! Today let's learn how to draw and color a super cute toy car!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: सड़क, बॉडी और छत",
                "label_en": "Step 1: Draw Body & Roof",
                "narration_hi": "सबसे पहले सड़क की लाइन, कार का निचला हिस्सा और ऊपर छत का केबिन बना लेते हैं।",
                "narration_en": "First, draw the road line, the main lower body of the car, and the cabin roof on top.",
                "strokes": [DrawStroke(road_p, 8.0), DrawStroke(body_p, 9.0), DrawStroke(cabin_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: खिड़कियां, पहिये और लाइट",
                "label_en": "Step 2: Draw Windows, Wheels & Light",
                "narration_hi": "अब दोनों खिड़कियां, दो गोल पहिये, आगे हेडलाइट और एक प्यारी मुस्कान बना देते हैं!",
                "narration_en": "Now draw two car windows, two round wheels with rims, a front headlight, and a happy smile!",
                "strokes": [
                    DrawStroke(win_l_p, 7.0),
                    DrawStroke(win_r_p, 7.0),
                    DrawStroke(wheel_l_p, 8.5),
                    DrawStroke(hub_l_p, 6.0),
                    DrawStroke(wheel_r_p, 8.5),
                    DrawStroke(hub_r_p, 6.0),
                    DrawStroke(light_p, 6.5),
                    DrawStroke("M 560 352 Q 584 368 606 352", 5.0),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल कार और नीली खिड़की!",
                "label_en": "Color Time: Red Car & Blue Windows!",
                "narration_hi": "अब कार की बॉडी में चमकदार लाल रंग, यानी रेड कलर, और खिड़कियों में आसमानी नीला रंग भरते हैं!",
                "narration_en": "Let's paint the car body bright Red and fill the windows with cool Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("body", body_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Car Body", "बॉडी"),
                    ColorRegion("cabin", cabin_p, "#DC2626", "#FCA5A5", "Red", "लाल", "Cabin", "छत"),
                    ColorRegion("win_l", win_l_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Window", "खिड़की"),
                    ColorRegion("win_r", win_r_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Window", "खिड़की"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: काले पहिये और पीली लाइट!",
                "label_en": "Color Time: Black Tires & Yellow Headlight!",
                "narration_hi": "अब टायरों में गहरा काला रंग और रिम व हेडलाइट में चमकदार पीला रंग भर देते हैं!",
                "narration_en": "Now fill the tires with Black, and color the wheel rims and headlight bright Yellow!",
                "strokes": [],
                "regions": [
                    ColorRegion("wheel_l", wheel_l_p, "#334155", "#64748B", "Black", "काला", "Tire", "पहिया"),
                    ColorRegion("wheel_r", wheel_r_p, "#334155", "#64748B", "Black", "काला", "Tire", "पहिया"),
                    ColorRegion("hub_l", hub_l_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Rim", "रिम"),
                    ColorRegion("hub_r", hub_r_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Rim", "रिम"),
                    ColorRegion("light", light_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Headlight", "लाइट"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! प्यारी कार चलने को तैयार! 🚗",
                "label_en": "Vroom! Cute Toy Car Ready! 🚗",
                "narration_hi": "ब्रूम-ब्रूम! हमारी चमकदार लाल कार तैयार हो गई है!",
                "narration_en": "Vroom vroom! Our shiny red car is ready to race!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_blooming_flower() -> dict[str, Any]:
    pot_p = "M 310 385 L 490 385 L 460 510 L 340 510 Z"
    rim_p = _rounded_rect_path(295, 355, 210, 32, 10)
    stem_p = "M 392 355 L 392 215 L 408 215 L 408 355 Z"
    leaf_l_p = "M 392 318 C 332 308, 314 260, 356 250 C 384 244, 394 282, 392 318 Z"
    leaf_r_p = "M 408 296 C 468 286, 486 238, 444 228 C 416 222, 406 260, 408 296 Z"
    petals = [
        _circle_path(400 + 62 * math.cos(math.radians(k * 60)), 175 + 62 * math.sin(math.radians(k * 60)), 42)
        for k in range(6)
    ]
    center_p = _circle_path(400, 175, 45)
    return {
        "topic_id": "blooming_flower",
        "subject_en": "Smiling Flower in Pot",
        "subject_hi": "गमले में प्यारा फूल",
        "keywords": ["flower", "phool", "rose", "sunflower", "plant", "garden"],
        "palette": [
            {"hex": "#EC4899", "name_en": "Pink", "name_hi": "गुलाबी"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#EA580C", "name_en": "Orange", "name_hi": "नारंगी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: गमले में प्यारा फूल!",
                "label_en": "Let's Draw a Smiling Flower!",
                "narration_hi": "नमस्ते बच्चों! आज हम एक सुंदर गमले में खिलता हुआ मुस्कुराता फूल बनाना और रंग भरना सीखेंगे!",
                "narration_en": "Hello little artists! Today let's draw and color a cheerful blooming flower in a pot!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: गमला और हरा तना",
                "label_en": "Step 1: Draw Pot, Stem & Leaves",
                "narration_hi": "सबसे पहले नीचे एक सुंदर गमला, उसका ऊपर का किनारा, सीधा तना और दोनों तरफ दो पत्तियां बनाते हैं।",
                "narration_en": "First, draw a cute flowerpot with a rim, a tall straight stem, and two curved leaves.",
                "strokes": [
                    DrawStroke(pot_p, 8.5),
                    DrawStroke(rim_p, 8.0),
                    DrawStroke(stem_p, 8.0),
                    DrawStroke(leaf_l_p, 8.0),
                    DrawStroke(leaf_r_p, 8.0),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: फूल की पंखुड़ियां और चेहरा",
                "label_en": "Step 2: Draw Petals & Happy Face",
                "narration_hi": "अब ऊपर छह गोल-गोल पंखुड़ियां, बीच में बड़ा घेरा और प्यारी आंखें व मुस्कान बनाते हैं!",
                "narration_en": "Now draw six round flower petals around the middle circle, plus two cute eyes and a smile!",
                "strokes": [
                    *[DrawStroke(p, 8.0) for p in petals],
                    DrawStroke(center_p, 8.5),
                    DrawStroke(_circle_path(384, 168, 5.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(416, 168, 5.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 384 186 Q 400 202 416 186", 5.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: गुलाबी पंखुड़ियां और पीला केंद्र!",
                "label_en": "Color Time: Pink Petals & Yellow Center!",
                "narration_hi": "अब पंखुड़ियों में प्यारा गुलाबी रंग, यानी पिंक कलर, और बीच के चेहरे में पीला रंग भरते हैं!",
                "narration_en": "Let's color all six petals bright Pink and fill the flower center sunny Yellow!",
                "strokes": [],
                "regions": [
                    *[
                        ColorRegion(f"petal_{i}", p, "#EC4899", "#F9A8D4", "Pink", "गुलाबी", "Petal", "पंखुड़ी")
                        for i, p in enumerate(petals)
                    ],
                    ColorRegion("center", center_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Center", "केंद्र"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: हरा तना और नारंगी गमला!",
                "label_en": "Color Time: Green Stem & Orange Pot!",
                "narration_hi": "अब तने और पत्तियों में ताज़ा हरा रंग और गमले में सुंदर नारंगी रंग भरते हैं!",
                "narration_en": "Now fill the stem and leaves with fresh Green, and color the flowerpot warm Orange!",
                "strokes": [],
                "regions": [
                    ColorRegion("stem", stem_p, "#22C55E", "#86EFAC", "Green", "हरा", "Stem", "तना"),
                    ColorRegion("leaf_l", leaf_l_p, "#22C55E", "#86EFAC", "Green", "हरा", "Leaf", "पत्ती"),
                    ColorRegion("leaf_r", leaf_r_p, "#22C55E", "#86EFAC", "Green", "हरा", "Leaf", "पत्ती"),
                    ColorRegion("pot", pot_p, "#EA580C", "#FDBA74", "Orange", "नारंगी", "Pot", "गमला"),
                    ColorRegion("rim", rim_p, "#FB923C", "#FED7AA", "Orange", "नारंगी", "Rim", "किनारा"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! प्यारा फूल खिल उठा! 🌸",
                "label_en": "Yay! Blooming Flower Ready! 🌸",
                "narration_hi": "वाह! हमारा प्यारा फूल खिलकर मुस्कुरा रहा है!",
                "narration_en": "Hooray! Our colorful smiling flower is blooming brightly!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_cute_umbrella() -> dict[str, Any]:
    p1 = "M 200 310 C 205 200, 300 145, 400 145 C 350 185, 325 245, 315 310 Q 258 286 200 310 Z"
    p2 = "M 315 310 C 325 245, 350 185, 400 145 L 400 310 Q 358 286 315 310 Z"
    p3 = "M 400 145 C 450 185, 475 245, 485 310 Q 442 286 400 310 Z"
    p4 = "M 400 145 C 500 145, 595 200, 600 310 Q 542 286 485 310 C 475 245, 450 185, 400 145 Z"
    tip_p = "M 392 145 L 400 116 L 408 145 Z"
    handle_p = "M 393 302 L 393 456 C 393 496, 452 496, 452 456 C 452 440, 434 440, 434 456 C 434 475, 411 475, 411 456 L 411 302 Z"
    drop1 = "M 185 155 C 168 182, 168 202, 185 202 C 202 202, 202 182, 185 155 Z"
    drop2 = "M 618 165 C 601 192, 601 212, 618 212 C 635 212, 635 192, 618 165 Z"
    return {
        "topic_id": "cute_umbrella",
        "subject_en": "Rainbow Umbrella",
        "subject_hi": "रंग-बिरंगा छाता",
        "keywords": ["umbrella", "chhata", "rain", "monsoon"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: रंगीन छाता!",
                "label_en": "Let's Draw a Rainbow Umbrella!",
                "narration_hi": "टिप-टिप बरसा पानी! आज हम बारिश से बचाने वाला एक रंग-बिरंगा छाता बनाना और रंग भरना सीखेंगे!",
                "narration_en": "Pitter-patter rain! Today let's draw and color a bright rainbow umbrella!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: छाते का गोल हिस्सा",
                "label_en": "Step 1: Draw Umbrella Canopy",
                "narration_hi": "सबसे पहले छाते के ऊपर के चार सुंदर भाग और सबसे ऊपर नोक बनाते हैं।",
                "narration_en": "First, draw the four curved panels of the umbrella dome and a little point on top.",
                "strokes": [DrawStroke(p1, 8.5), DrawStroke(p2, 8.5), DrawStroke(p3, 8.5), DrawStroke(p4, 8.5), DrawStroke(tip_p, 7.5)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: मुड़ा हैंडल और बारिश की बूंदें",
                "label_en": "Step 2: Draw J-Handle & Raindrops",
                "narration_hi": "अब नीचे जे जैसा मुड़ा हुआ हैंडल और पास में बारिश की दो बूंदें बना देते हैं!",
                "narration_en": "Now draw the curved J-shaped handle below and two cute raindrops in the air!",
                "strokes": [DrawStroke(handle_p, 8.0), DrawStroke(drop1, 6.5), DrawStroke(drop2, 6.5)],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल, पीला, हरा और नीला!",
                "label_en": "Color Time: Red, Yellow, Green & Blue!",
                "narration_hi": "अब छाते के चारों भागों में लाल, पीला, हरा और आसमानी नीला रंग भरते हैं!",
                "narration_en": "Let's color the four panels Red, Yellow, Green, and Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("p1", p1, "#EF4444", "#FCA5A5", "Red", "लाल", "Panel 1", "भाग 1"),
                    ColorRegion("p2", p2, "#FACC15", "#FEF08A", "Yellow", "पीला", "Panel 2", "भाग 2"),
                    ColorRegion("p3", p3, "#22C55E", "#86EFAC", "Green", "हरा", "Panel 3", "भाग 3"),
                    ColorRegion("p4", p4, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Panel 4", "भाग 4"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: भूरा हैंडल और नीली बूंदें!",
                "label_en": "Color Time: Brown Handle & Blue Drops!",
                "narration_hi": "अब हैंडल में लकड़ी जैसा भूरा रंग और बूंदों में नीला रंग भर देते हैं!",
                "narration_en": "Now color the wooden handle Brown and the raindrops Sky Blue!",
                "strokes": [],
                "regions": [
                    ColorRegion("handle", handle_p, "#92400E", "#D97706", "Brown", "भूरा", "Handle", "हैंडल"),
                    ColorRegion("tip", tip_p, "#92400E", "#D97706", "Brown", "भूरा", "Tip", "नोक"),
                    ColorRegion("drop1", drop1, "#38BDF8", "#E0F2FE", "Sky Blue", "आसमानी", "Raindrop", "बूंद"),
                    ColorRegion("drop2", drop2, "#38BDF8", "#E0F2FE", "Sky Blue", "आसमानी", "Raindrop", "बूंद"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! रंगीन छाता तैयार! ☂️",
                "label_en": "Hooray! Rainbow Umbrella Ready! ☂️",
                "narration_hi": "शाबाश! हमारा सुंदर रंग-बिरंगा छाता तैयार है!",
                "narration_en": "Hooray! Our colorful rainbow umbrella is ready for rainy days!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_smiling_cupcake() -> dict[str, Any]:
    wrapper_p = "M 285 320 L 515 320 L 480 485 C 474 500, 326 500, 320 485 Z"
    frosting_p = "M 270 320 C 245 274, 290 245, 320 250 C 315 204, 365 170, 400 175 C 435 170, 485 204, 480 250 C 510 245, 555 274, 530 320 Z"
    cherry_p = _circle_path(400, 145, 25)
    return {
        "topic_id": "smiling_cupcake",
        "subject_en": "Smiling Cupcake",
        "subject_hi": "प्यारा कपकेक",
        "keywords": ["cupcake", "cake", "muffin", "bakery", "sweet"],
        "palette": [
            {"hex": "#F472B6", "name_en": "Pink", "name_hi": "गुलाबी"},
            {"hex": "#A855F7", "name_en": "Purple", "name_hi": "बैंगनी"},
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: प्यारा कपकेक!",
                "label_en": "Let's Draw a Smiling Cupcake!",
                "narration_hi": "यम्मी! आज हम चेरी और क्रीम से सजा एक प्यारा मुस्कुराता कपकेक बनाना सीखेंगे!",
                "narration_en": "Yummy! Today let's draw and color a super sweet smiling cupcake!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: कपकेक कप और क्रीम",
                "label_en": "Step 1: Draw Wrapper & Frosting",
                "narration_hi": "सबसे पहले नीचे कपकेक का कप और ऊपर फूली हुई क्रीम बनाते हैं।",
                "narration_en": "First, draw the cupcake wrapper below and fluffy swirled frosting on top.",
                "strokes": [
                    DrawStroke(wrapper_p, 9.0),
                    DrawStroke("M 340 320 L 355 492", 5.0),
                    DrawStroke("M 400 320 L 400 496", 5.0),
                    DrawStroke("M 460 320 L 445 492", 5.0),
                    DrawStroke(frosting_p, 9.0),
                ],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: चेरी और प्यारी मुस्कान",
                "label_en": "Step 2: Draw Cherry & Cute Face",
                "narration_hi": "अब सबसे ऊपर गोल लाल चेरी और क्रीम पर मुस्कुराती हुई आंखें बनाते हैं!",
                "narration_en": "Now draw a shiny cherry on top and give the frosting cute eyes and a smile!",
                "strokes": [
                    DrawStroke(cherry_p, 7.5),
                    DrawStroke("M 400 120 Q 416 92 432 96", 5.5),
                    DrawStroke(_circle_path(364, 258, 7), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(436, 258, 7), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 382 276 Q 400 294 418 276", 5.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: गुलाबी क्रीम और लाल चेरी!",
                "label_en": "Color Time: Pink Frosting & Red Cherry!",
                "narration_hi": "अब क्रीम में मीठा गुलाबी रंग और चेरी में चमकदार लाल रंग भरते हैं!",
                "narration_en": "Let's color the fluffy frosting Strawberry Pink and the cherry bright Red!",
                "strokes": [],
                "regions": [
                    ColorRegion("frosting", frosting_p, "#F472B6", "#FBCFE8", "Pink", "गुलाबी", "Frosting", "क्रीम"),
                    ColorRegion("cherry", cherry_p, "#EF4444", "#FCA5A5", "Red", "लाल", "Cherry", "चेरी"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: बैंगनी कपकेक कप!",
                "label_en": "Color Time: Purple Cupcake Wrapper!",
                "narration_hi": "अब नीचे के कपकेक कप में सुंदर बैंगनी रंग, यानी पर्पल कलर भर देते हैं!",
                "narration_en": "Now color the cupcake wrapper vibrant Purple!",
                "strokes": [],
                "regions": [
                    ColorRegion("wrapper", wrapper_p, "#A855F7", "#D8B4FE", "Purple", "बैंगनी", "Wrapper", "कप"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! प्यारा कपकेक तैयार! 🧁",
                "label_en": "Yum! Smiling Cupcake Ready! 🧁",
                "narration_hi": "बहुत बढ़िया! हमारा मीठा-मीठा कपकेक तैयार हो गया!",
                "narration_en": "Awesome! Our yummy smiling cupcake is ready!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_sunny_rainbow() -> dict[str, Any]:
    arcs = [_arch_ring_path(400, 420, 260 - i * 28, 232 - i * 28) for i in range(5)]
    cloud_l = "M 105 455 C 80 455, 76 415, 108 408 C 116 370, 168 362, 194 388 C 224 370, 268 388, 262 418 C 288 424, 284 455, 256 455 Z"
    cloud_r = "M 544 455 C 518 455, 514 415, 546 408 C 554 370, 606 362, 632 388 C 662 370, 706 388, 700 418 C 726 424, 722 455, 694 455 Z"
    sun_p = _circle_path(645, 130, 42)
    return {
        "topic_id": "sunny_rainbow",
        "subject_en": "Colorful Rainbow & Sun",
        "subject_hi": "सुंदर इंद्रधनुष",
        "keywords": ["rainbow", "indradhanush", "sun", "clouds", "sky"],
        "palette": [
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: सुंदर इंद्रधनुष!",
                "label_en": "Let's Draw a Colorful Rainbow!",
                "narration_hi": "नमस्ते बच्चों! आज हम आसमान में चमकता हुआ सुंदर इंद्रधनुष, बादल और सूरज बनाना सीखेंगे!",
                "narration_en": "Hello friends! Today let's draw a bright rainbow with fluffy clouds and a smiling sun!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: इंद्रधनुष की पट्टियां",
                "label_en": "Step 1: Draw Rainbow Arches",
                "narration_hi": "सबसे पहले एक के नीचे एक पांच गोल-गोल इंद्रधनुष की पट्टियां खींचते हैं।",
                "narration_en": "First, draw five curved rainbow arches stacked cleanly one under another.",
                "strokes": [DrawStroke(a, 7.5) for a in arcs],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: दोनों बादल और सूरज",
                "label_en": "Step 2: Draw Clouds & Smiling Sun",
                "narration_hi": "अब दोनों सिरों पर रुई जैसे बादल और कोने में मुस्कुराता हुआ सूरज बना देते हैं!",
                "narration_en": "Now draw two fluffy clouds at both ends and a cheerful smiling sun in the corner!",
                "strokes": [
                    DrawStroke(cloud_l, 8.0),
                    DrawStroke(cloud_r, 8.0),
                    DrawStroke(sun_p, 8.0),
                    DrawStroke(_circle_path(632, 124, 4.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(658, 124, 4.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 632 142 Q 645 154 658 142", 5.0),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल, नारंगी और पीला!",
                "label_en": "Color Time: Red, Orange & Yellow!",
                "narration_hi": "अब इंद्रधनुष की ऊपर वाली तीन पट्टियों में लाल, नारंगी और पीला रंग भरते हैं!",
                "narration_en": "Let's color the top three rainbow bands Red, Orange, and sunny Yellow!",
                "strokes": [],
                "regions": [
                    ColorRegion("arc0", arcs[0], "#EF4444", "#FCA5A5", "Red", "लाल", "Band 1", "पट्टी 1"),
                    ColorRegion("arc1", arcs[1], "#FB923C", "#FDBA74", "Orange", "नारंगी", "Band 2", "पट्टी 2"),
                    ColorRegion("arc2", arcs[2], "#FACC15", "#FEF08A", "Yellow", "पीला", "Band 3", "पट्टी 3"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: हरा, नीला और सुनहरा सूरज!",
                "label_en": "Color Time: Green, Blue & Sun!",
                "narration_hi": "अब नीचे की पट्टियों में हरा और नीला रंग, बादलों में हल्का नीला और सूरज में सुनहरा पीला भरते हैं!",
                "narration_en": "Now color the lower bands Green and Blue, shade the clouds soft Sky Blue, and fill the sun Gold!",
                "strokes": [],
                "regions": [
                    ColorRegion("arc3", arcs[3], "#22C55E", "#86EFAC", "Green", "हरा", "Band 4", "पट्टी 4"),
                    ColorRegion("arc4", arcs[4], "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Band 5", "पट्टी 5"),
                    ColorRegion("cl", cloud_l, "#BAE6FD", "#F0F9FF", "Sky Blue", "आसमानी", "Cloud", "बादल"),
                    ColorRegion("cr", cloud_r, "#BAE6FD", "#F0F9FF", "Sky Blue", "आसमानी", "Cloud", "बादल"),
                    ColorRegion("sun", sun_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Sun", "सूरज"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! चमकदार इंद्रधनुष तैयार! 🌈",
                "label_en": "Hooray! Rainbow is Ready! 🌈",
                "narration_hi": "वाह! हमारा सुंदर इंद्रधनुष चमक रहा है!",
                "narration_en": "Hooray! Look at our bright rainbow in the sky!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_cute_sailboat() -> dict[str, Any]:
    hull_p = "M 220 375 L 580 375 L 525 462 L 275 462 Z"
    mast_p = "M 392 375 L 392 145 L 408 145 L 408 375 Z"
    sail_l = "M 392 158 L 245 352 L 392 352 Z"
    sail_r = "M 408 185 L 535 352 L 408 352 Z"
    flag_p = "M 408 145 L 470 164 L 408 182 Z"
    wave_p = "M 75 466 Q 155 446 235 466 T 395 466 T 555 466 T 715 466"
    return {
        "topic_id": "cute_sailboat",
        "subject_en": "Cute Sailboat",
        "subject_hi": "पानी की नाव",
        "keywords": ["boat", "ship", "naav", "sailboat", "water"],
        "palette": [
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: पानी की नाव!",
                "label_en": "Let's Draw a Cute Sailboat!",
                "narration_hi": "छुक-छुक लहरों पर तैरती एक प्यारी पाल वाली नाव बनाना और रंग भरना सीखते हैं!",
                "narration_en": "Ahoy! Today let's draw and color a cute sailboat floating on gentle waves!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: नाव का ढांचा और मस्तूल",
                "label_en": "Step 1: Draw Hull, Mast & Waves",
                "narration_hi": "सबसे पहले पानी की लहरें, नाव का निचला ढांचा और बीच का सीधा खंभा बनाते हैं।",
                "narration_en": "First, draw soft water waves, the boat hull, and the tall mast in the middle.",
                "strokes": [DrawStroke(wave_p, 7.5), DrawStroke(hull_p, 9.0), DrawStroke(mast_p, 8.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: दोनों पाल और झंडा",
                "label_en": "Step 2: Draw Sails & Flag",
                "narration_hi": "अब दोनों तरफ तिकोने पाल, ऊपर लहराता झंडा और नाव पर दो गोल खिड़कियां बनाते हैं!",
                "narration_en": "Now draw two big triangle sails, a little flag on top, and round portholes on the hull!",
                "strokes": [
                    DrawStroke(sail_l, 8.5),
                    DrawStroke(sail_r, 8.5),
                    DrawStroke(flag_p, 7.0),
                    DrawStroke(_circle_path(345, 418, 15), 6.0),
                    DrawStroke(_circle_path(455, 418, 15), 6.0),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: भूरी नाव और लाल पाल!",
                "label_en": "Color Time: Brown Hull & Red Sail!",
                "narration_hi": "अब नाव के नीचे लकड़ी जैसा भूरा रंग और बाईं पाल में चमकदार लाल रंग भरते हैं!",
                "narration_en": "Let's color the wooden boat hull Brown and the big left sail bright Red!",
                "strokes": [],
                "regions": [
                    ColorRegion("hull", hull_p, "#92400E", "#D97706", "Brown", "भूरा", "Hull", "नाव"),
                    ColorRegion("sail_l", sail_l, "#EF4444", "#FCA5A5", "Red", "लाल", "Left Sail", "पाल"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीली और नीली पाल!",
                "label_en": "Color Time: Yellow & Blue Sails!",
                "narration_hi": "अब दूसरी पाल में सुनहरा पीला रंग और झंडे व मस्तूल में आसमानी नीला व भूरा भरते हैं!",
                "narration_en": "Now fill the second sail with Yellow, the flag with Sky Blue, and the mast with Brown!",
                "strokes": [],
                "regions": [
                    ColorRegion("sail_r", sail_r, "#FACC15", "#FEF08A", "Yellow", "पीला", "Right Sail", "पाल"),
                    ColorRegion("flag", flag_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Flag", "झंडा"),
                    ColorRegion("mast", mast_p, "#A16207", "#CA8A04", "Brown", "भूरा", "Mast", "खंभा"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! पानी की नाव तैयार! ⛵",
                "label_en": "Ahoy! Sailboat is Ready! ⛵",
                "narration_hi": "वाह! हमारी नाव लहरों पर तैरने को तैयार है!",
                "narration_en": "Ahoy! Our colorful sailboat is ready to sail!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_juicy_mango() -> dict[str, Any]:
    mango_p = (
        "M 400 155 C 505 150, 550 250, 510 350 "
        "C 472 448, 368 505, 300 472 "
        "C 248 446, 258 386, 294 352 "
        "C 314 332, 292 248, 328 194 "
        "C 350 160, 378 156, 400 155 Z"
    )
    stem_p = "M 392 158 C 390 125, 402 104, 418 96 L 428 106 C 414 118, 410 135, 410 158 Z"
    leaf_p = "M 410 142 C 446 92, 526 98, 535 144 C 498 176, 442 170, 410 142 Z"
    return {
        "topic_id": "juicy_mango",
        "subject_en": "Juicy Smiling Mango",
        "subject_hi": "रसीला आम",
        "keywords": ["mango", "aam", "fruit", "yellow"],
        "palette": [
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: रसीला आम!",
                "label_en": "Let's Draw a Juicy Mango!",
                "narration_hi": "फलों का राजा आम! आज हम एक मीठा मुस्कुराता आम बनाना और उसमें पीला रंग भरना सीखेंगे!",
                "narration_en": "King of fruits! Today let's draw and color a juicy smiling mango!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: आम का आकार और पत्ती",
                "label_en": "Step 1: Draw Mango, Stem & Leaf",
                "narration_hi": "सबसे पहले आम का घुमावदार आकार, ऊपर छोटी डंडी और सुंदर हरी पत्ती बनाते हैं।",
                "narration_en": "First, draw the curvy mango outline, a tiny stem on top, and a fresh leaf.",
                "strokes": [DrawStroke(mango_p, 9.5), DrawStroke(stem_p, 7.5), DrawStroke(leaf_p, 8.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: प्यारी आंखें और मुस्कान",
                "label_en": "Step 2: Draw Cute Eyes & Smile",
                "narration_hi": "अब आम पर दो प्यारी आंखें और एक बड़ी सी मुस्कान बना देते हैं!",
                "narration_en": "Now add two bright eyes and a sweet happy smile on our mango!",
                "strokes": [
                    DrawStroke(_circle_path(368, 285, 11), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(442, 285, 11), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 380 322 Q 405 348 432 322", 6.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: मीठा पीला आम (Yellow)",
                "label_en": "Color Time: Bright Yellow Mango!",
                "narration_hi": "अब पूरे आम में चमकीला पीला रंग, यानी येलो कलर भरते हैं!",
                "narration_en": "Let's fill the juicy mango with bright sunny Yellow color!",
                "strokes": [],
                "regions": [ColorRegion("mango", mango_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Mango", "आम")],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: हरी पत्ती और भूरी डंडी!",
                "label_en": "Color Time: Green Leaf & Brown Stem!",
                "narration_hi": "अब पत्ती में ताज़ा हरा रंग और डंडी में भूरा रंग भर देते हैं!",
                "narration_en": "Now color the leaf fresh Green and the stem warm Brown!",
                "strokes": [],
                "regions": [
                    ColorRegion("leaf", leaf_p, "#22C55E", "#86EFAC", "Green", "हरा", "Leaf", "पत्ती"),
                    ColorRegion("stem", stem_p, "#92400E", "#D97706", "Brown", "भूरा", "Stem", "डंडी"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! मीठा आम तैयार! 🥭",
                "label_en": "Yum! Juicy Mango Ready! 🥭",
                "narration_hi": "बहुत सुंदर! हमारा रसीला पीला आम तैयार है!",
                "narration_en": "Awesome! Our juicy golden mango is ready!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_star_and_moon() -> dict[str, Any]:
    moon_p = "M 340 135 C 205 165, 195 395, 345 450 C 265 385, 265 205, 340 135 Z"
    star_p = _star_path(515, 275, 108, 46)
    cloud_p = "M 455 485 C 430 485, 426 446, 456 440 C 464 405, 514 398, 538 422 C 566 405, 608 422, 604 450 C 628 456, 624 485, 596 485 Z"
    return {
        "topic_id": "star_and_moon",
        "subject_en": "Smiling Moon & Star",
        "subject_hi": "चांद और तारा",
        "keywords": ["moon", "star", "chand", "tara", "night"],
        "palette": [
            {"hex": "#FACC15", "name_en": "Yellow", "name_hi": "पीला"},
            {"hex": "#FB923C", "name_en": "Orange", "name_hi": "नारंगी"},
            {"hex": "#38BDF8", "name_en": "Sky Blue", "name_hi": "आसमानी"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: चांद और तारा!",
                "label_en": "Let's Draw Moon & Star!",
                "narration_hi": "ट्विंकल-ट्विंकल लिटिल स्टार! आज हम चंदा मामा और चमकता तारा बनाना और रंग भरना सीखेंगे!",
                "narration_en": "Twinkle twinkle little star! Today let's draw and color a smiling crescent moon and star!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: आधा चांद और तारा",
                "label_en": "Step 1: Draw Moon & Big Star",
                "narration_hi": "सबसे पहले बाईं तरफ गोल घुमाव वाला आधा चांद और दाईं तरफ पांच कोनों वाला बड़ा तारा बनाते हैं।",
                "narration_en": "First, draw a curved crescent moon on the left and a big five-pointed star on the right.",
                "strokes": [DrawStroke(moon_p, 9.0), DrawStroke(star_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: प्यारी आंखें और बादल",
                "label_en": "Step 2: Draw Cute Faces & Cloud",
                "narration_hi": "अब चांद और तारे पर मुस्कुराता चेहरा और नीचे एक प्यारा बादल बना देते हैं!",
                "narration_en": "Now draw cute smiling faces on the moon and star, and add a soft cloud below!",
                "strokes": [
                    DrawStroke(_circle_path(254, 275, 6), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 248 300 Q 262 314 275 300", 4.5),
                    DrawStroke(_circle_path(494, 264, 6.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(536, 264, 6.5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 500 286 Q 515 302 530 286", 5.0),
                    DrawStroke(cloud_p, 7.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: पीला चांद और नारंगी तारा!",
                "label_en": "Color Time: Yellow Moon & Gold Star!",
                "narration_hi": "अब चांद में चमकदार पीला रंग और तारे में सुनहरा नारंगी रंग भरते हैं!",
                "narration_en": "Let's color the moon bright Yellow and fill the shining star Golden Orange!",
                "strokes": [],
                "regions": [
                    ColorRegion("moon", moon_p, "#FACC15", "#FEF08A", "Yellow", "पीला", "Moon", "चांद"),
                    ColorRegion("star", star_p, "#FB923C", "#FDE047", "Orange", "नारंगी", "Star", "तारा"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: आसमानी नीला बादल!",
                "label_en": "Color Time: Sky Blue Cloud!",
                "narration_hi": "अब नीचे के बादल में हल्का आसमानी नीला रंग भर देते हैं!",
                "narration_en": "Now fill the fluffy night cloud with soft Sky Blue!",
                "strokes": [],
                "regions": [ColorRegion("cloud", cloud_p, "#38BDF8", "#BAE6FD", "Sky Blue", "आसमानी", "Cloud", "बादल")],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! चंदा मामा और तारा तैयार! 🌙",
                "label_en": "Shining! Moon & Star Ready! 🌙",
                "narration_hi": "वाह! हमारे चंदा मामा और तारा कितने सुंदर चमक रहे हैं!",
                "narration_en": "Sparkling! Our smiling moon and star look magical!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


def _build_cute_tree() -> dict[str, Any]:
    trunk_p = "M 346 492 C 362 428, 362 355, 355 315 L 445 315 C 438 355, 438 428, 454 492 Z"
    canopy_p = (
        "M 265 322 C 195 322, 185 225, 250 198 "
        "C 242 125, 338 92, 400 125 "
        "C 462 92, 558 125, 550 198 "
        "C 615 225, 605 322, 535 322 Z"
    )
    a1 = _circle_path(310, 225, 24)
    a2 = _circle_path(475, 212, 24)
    a3 = _circle_path(395, 272, 24)
    grass_p = "M 135 492 L 665 492"
    return {
        "topic_id": "cute_tree",
        "subject_en": "Apple Tree",
        "subject_hi": "फलों का पेड़",
        "keywords": ["tree", "ped", "nature", "forest"],
        "palette": [
            {"hex": "#22C55E", "name_en": "Green", "name_hi": "हरा"},
            {"hex": "#92400E", "name_en": "Brown", "name_hi": "भूरा"},
            {"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"},
        ],
        "steps": [
            {
                "phase": "intro",
                "label_hi": "आओ सीखें: फलों का पेड़!",
                "label_en": "Let's Draw an Apple Tree!",
                "narration_hi": "नमस्ते बच्चों! आज हम रसीले लाल सेबों से लदा एक हरा-भरा पेड़ बनाना और रंग भरना सीखेंगे!",
                "narration_en": "Hello kids! Today let's draw and color a big leafy apple tree!",
                "strokes": [],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 1: पेड़ का तना और पत्तियां",
                "label_en": "Step 1: Draw Trunk & Leafy Canopy",
                "narration_hi": "सबसे पहले ज़मीन की लाइन, मजबूत तना और ऊपर बड़ा गोल पत्तों का घेरा बनाते हैं।",
                "narration_en": "First, draw the ground line, a sturdy tree trunk, and a big fluffy canopy on top.",
                "strokes": [DrawStroke(grass_p, 8.0), DrawStroke(trunk_p, 9.0), DrawStroke(canopy_p, 9.0)],
                "regions": [],
            },
            {
                "phase": "draw",
                "label_hi": "चरण 2: मीठे लाल सेब बनाएं",
                "label_en": "Step 2: Draw Hanging Apples",
                "narration_hi": "अब पेड़ पर लटकते हुए तीन गोल-गोल सेब और तने पर एक प्यारी मुस्कान बना देते हैं!",
                "narration_en": "Now draw three round apples hanging in the leaves and a cute smile on the trunk!",
                "strokes": [
                    DrawStroke(a1, 6.5),
                    DrawStroke(a2, 6.5),
                    DrawStroke(a3, 6.5),
                    DrawStroke(_circle_path(384, 385, 5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke(_circle_path(416, 385, 5), 4.0, fill_on_draw="#1E293B"),
                    DrawStroke("M 386 408 Q 400 422 414 408", 4.5),
                ],
                "regions": [],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: हरा पेड़ और भूरा तना!",
                "label_en": "Color Time: Green Canopy & Brown Trunk!",
                "narration_hi": "अब ऊपर के पत्तों में ताज़ा हरा रंग, यानी ग्रीन कलर, और तने में भूरा रंग भरते हैं!",
                "narration_en": "Let's paint the fluffy leaves fresh Green and fill the trunk warm Brown!",
                "strokes": [],
                "regions": [
                    ColorRegion("canopy", canopy_p, "#22C55E", "#86EFAC", "Green", "हरा", "Canopy", "पत्ते"),
                    ColorRegion("trunk", trunk_p, "#92400E", "#D97706", "Brown", "भूरा", "Trunk", "तना"),
                ],
            },
            {
                "phase": "color",
                "label_hi": "रंग भरें: लाल-लाल सेब!",
                "label_en": "Color Time: Bright Red Apples!",
                "narration_hi": "अब तीनों सेबों में चमकदार लाल रंग भर देते हैं!",
                "narration_en": "Now fill all three apples with bright juicy Red!",
                "strokes": [],
                "regions": [
                    ColorRegion("a1", a1, "#EF4444", "#FCA5A5", "Red", "लाल", "Apple 1", "सेब 1"),
                    ColorRegion("a2", a2, "#EF4444", "#FCA5A5", "Red", "लाल", "Apple 2", "सेब 2"),
                    ColorRegion("a3", a3, "#EF4444", "#FCA5A5", "Red", "लाल", "Apple 3", "सेब 3"),
                ],
            },
            {
                "phase": "outro",
                "label_hi": "वाह! फलों वाला पेड़ तैयार! 🌳",
                "label_en": "Yay! Apple Tree is Ready! 🌳",
                "narration_hi": "बहुत बढ़िया! हमारा सेबों से भरा पेड़ तैयार हो गया!",
                "narration_en": "Hooray! Our colorful apple tree is ready!",
                "strokes": [],
                "regions": [],
            },
        ],
    }


CURATED_BLUEPRINTS = [
    _build_cute_house,
    _build_cute_apple,
    _build_rainbow_butterfly,
    _build_space_rocket,
    _build_ice_cream_cone,
    _build_cute_fish,
    _build_happy_car,
    _build_blooming_flower,
    _build_cute_umbrella,
    _build_smiling_cupcake,
    _build_sunny_rainbow,
    _build_cute_sailboat,
    _build_juicy_mango,
    _build_star_and_moon,
    _build_cute_tree,
]


def _is_valid_svg_path(path_d: str) -> bool:
    s = (path_d or "").strip()
    if len(s) < 6 or s[0].upper() != "M":
        return False
    nums = re.findall(r"-?\d+(?:\.\d+)?", s)
    return len(nums) >= 4


def _merge_viral_tags(
    base_tags: list[str],
    idea: ViralVideoIdea | None,
    is_short: bool,
) -> list[str]:
    """Merge base kids SEO tags, Shorts viral tags, and top-performing reference video tags."""
    viral_short_tags = [
        "shorts",
        "youtube shorts",
        "viral shorts",
        "kids shorts",
        "drawing shorts",
        "satisfying art",
        "3d kids shorts",
    ] if is_short else [
        "kids cartoon",
        "3d kids learning",
        "toddler learning video",
        "satisfying coloring",
    ]
    idea_tags = [str(t).strip() for t in (idea.tags if idea else []) if str(t).strip()]
    merged: list[str] = []
    seen: set[str] = set()
    for tag in base_tags + viral_short_tags + idea_tags:
        clean = re.sub(r"[<>#]", "", tag).strip()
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


class DrawingGenerator:
    """Builds single or multi-chapter Mega DrawingPackage lessons + Gemini AI enrichment."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def _all_blueprints(self) -> list[dict[str, Any]]:
        return [fn() for fn in CURATED_BLUEPRINTS]

    def _select_curated_blueprint(self, idea: ViralVideoIdea, topic_override: str = "") -> dict[str, Any]:
        query = f"{topic_override} {idea.title} {idea.niche}".lower()
        built = self._all_blueprints()
        for bp in built:
            if topic_override and bp["topic_id"] == topic_override.lower().strip():
                return bp
        for bp in built:
            if any(kw in query for kw in bp["keywords"]):
                return bp
        idx = int(hashlib.sha256(query.encode("utf-8")).hexdigest()[:8], 16) % len(built)
        return built[idx]

    def _select_mega_blueprints(
        self,
        idea: ViralVideoIdea,
        chapters: int = 4,
        topic_override: str = "",
        usage_counts: dict[str, int] | None = None,
    ) -> list[dict[str, Any]]:
        """Pick `chapters` distinct drawings, prioritizing unused / least-used topics."""
        built = self._all_blueprints()
        counts = usage_counts or {}

        if topic_override:
            hero = self._select_curated_blueprint(idea, topic_override=topic_override)
        elif counts:
            # Prefer a blueprint that matches the idea if still unused; otherwise pick least-used
            candidate = self._select_curated_blueprint(idea, topic_override="")
            min_use = min(counts.get(bp["topic_id"], 0) for bp in built)
            if counts.get(candidate["topic_id"], 0) <= min_use:
                hero = candidate
            else:
                least_used = [bp for bp in built if counts.get(bp["topic_id"], 0) == min_use]
                seed_h = int(hashlib.sha256(f"{idea.video_id}:{idea.title}".encode("utf-8")).hexdigest()[:8], 16)
                hero = least_used[seed_h % len(least_used)]
        else:
            hero = self._select_curated_blueprint(idea, topic_override="")

        rest = [bp for bp in built if bp["topic_id"] != hero["topic_id"]]
        seed_val = int(hashlib.sha256(f"{idea.video_id}:{idea.title}".encode("utf-8")).hexdigest()[:8], 16)
        ordered: list[dict[str, Any]] = [hero]
        if rest:
            if counts:
                # Deterministic tie-break among equal use counts, always preferring least-used first
                rest_sorted = sorted(
                    rest,
                    key=lambda bp: (
                        counts.get(bp["topic_id"], 0),
                        int(hashlib.sha256(f"{seed_val}:{bp['topic_id']}".encode("utf-8")).hexdigest()[:8], 16),
                    ),
                )
                for bp in rest_sorted:
                    if len(ordered) >= chapters:
                        break
                    if bp["topic_id"] not in [x["topic_id"] for x in ordered]:
                        ordered.append(bp)
            else:
                offset = seed_val % len(rest)
                step = 3 if len(rest) > 4 else 1
                for k in range(chapters - 1):
                    pick = rest[(offset + k * step) % len(rest)]
                    if pick["topic_id"] not in [x["topic_id"] for x in ordered]:
                        ordered.append(pick)
                    else:
                        for alt in rest:
                            if alt["topic_id"] not in [x["topic_id"] for x in ordered]:
                                ordered.append(alt)
                                break
        return ordered[:chapters]

    def _build_local_package(self, bp: dict[str, Any]) -> DrawingPackage:
        is_hi = self.config.story_language == "hi"
        steps: list[DrawingStep] = []
        for idx, raw in enumerate(bp["steps"], start=1):
            steps.append(
                DrawingStep(
                    step_number=idx,
                    phase=raw["phase"],
                    step_label_hi=raw["label_hi"],
                    step_label_en=raw["label_en"],
                    narration=raw["narration_hi"] if is_hi else raw["narration_en"],
                    strokes=list(raw["strokes"]),
                    regions=list(raw["regions"]),
                    chapter_index=1,
                    chapter_title_hi=bp["subject_hi"],
                    chapter_title_en=bp["subject_en"],
                )
            )

        is_short = self.config.video_format == "shorts"
        if is_hi:
            if is_short:
                title = f"🎨 जादुई {bp['subject_hi']} Drawing & Colors! ✨ {bp['subject_en']} #Shorts"[:100]
                description = (
                    f"✨ सिर्फ 60 सेकंड में प्यारा {bp['subject_hi']} ({bp['subject_en']}) बनाना और रंग भरना सीखें! 🎨\n"
                    f"सिखाए गए रंग: {', '.join(c['name_hi'] + ' (' + c['name_en'] + ')' for c in bp['palette'])}\n\n"
                    "रोज़ नए कार्टून और ड्राइंग Shorts के लिए Like & Subscribe करें!\n"
                    "#Shorts #KidsDrawing #ViralShorts #LearnColors #DrawAndColor #HindiKids #Kidshome"
                )
            else:
                title = f"🎨 {bp['subject_hi']} बनाना और रंग भरना सीखें ✨ Easy {bp['subject_en']} Drawing | Kidshome"[:100]
                description = (
                    f"बच्चों के लिए आसान और मज़ेदार ड्राइंग क्लास! आज हम स्टेप-बाय-स्टेप {bp['subject_hi']} ({bp['subject_en']}) "
                    f"बनाना और उसमें सुंदर रंग भरना सीखेंगे।\n\n"
                    f"सिखाए गए रंग: {', '.join(c['name_hi'] + ' (' + c['name_en'] + ')' for c in bp['palette'])}\n"
                    "#KidsDrawing #LearnColors #DrawAndColor #HindiKids #Kidshome #KidsCartoon"
                )
            tags = [
                "learn to draw for kids",
                "drawing and coloring",
                "draw and color hindi",
                "kids drawing tutorial",
                f"how to draw {bp['subject_en'].lower()}",
                f"{bp['subject_en'].lower()} drawing for kids",
                "bachon ki drawing",
                "rang bharna sikhe",
                "learn colors for kids",
                "step by step drawing",
                "coloring book for kids",
                "kidshome",
            ]
            moral = "हर रोज़ थोड़ी-सी ड्राइंग करने से आपकी कल्पना और रचनात्मकता निखरती है!"
        else:
            if is_short:
                title = f"🎨 Easy {bp['subject_en']} Drawing & Colors! ✨ #Shorts #KidsDrawing"[:100]
                description = (
                    f"✨ Watch how easy it is to draw & color a cute {bp['subject_en']}! 🎨\n"
                    f"Colors learned: {', '.join(c['name_en'] for c in bp['palette'])}\n\n"
                    "#Shorts #HowToDraw #DrawAndColor #KidsDrawing #ViralShorts #LearnColors #Kidshome"
                )
            else:
                title = f"🎨 How to Draw & Color a Cute {bp['subject_en']} Step by Step! ✨ Kids Art | Kidshome"[:100]
                description = (
                    f"Fun and easy step-by-step drawing and coloring lesson for kids! Learn how to draw a {bp['subject_en']} "
                    f"and fill bright colors.\n\n"
                    f"Colors learned: {', '.join(c['name_en'] for c in bp['palette'])}\n"
                    "#HowToDraw #DrawAndColor #KidsDrawing #LearnColors #Kidshome"
                )
            tags = [
                "how to draw for kids",
                "draw and color",
                "coloring for kids",
                f"how to draw {bp['subject_en'].lower()}",
                f"{bp['subject_en'].lower()} drawing",
                "learn colors",
                "easy drawing step by step",
                "kids art tutorial",
                "kidshome",
            ]
            moral = "Every great artist starts with one happy line!"

        return DrawingPackage(
            topic_id=bp["topic_id"],
            subject_en=bp["subject_en"],
            subject_hi=bp["subject_hi"],
            title=title,
            description=description,
            tags=tags,
            moral=moral,
            palette=bp["palette"],
            steps=steps,
            chapter_palettes={1: bp["palette"]},
            chapter_subjects={1: {"hi": bp["subject_hi"], "en": bp["subject_en"]}},
            chapter_topic_ids=[bp["topic_id"]],
        )

    def _build_mega_package(self, bps: list[dict[str, Any]]) -> DrawingPackage:
        """Combine `bps` (e.g. 4 subjects) into one long 7-9 minute episode + 2x2 Color Quiz."""
        if len(bps) <= 1:
            return self._build_local_package(bps[0])

        is_hi = self.config.story_language == "hi"
        steps: list[DrawingStep] = []
        chapter_palettes: dict[int, list[dict[str, str]]] = {}
        chapter_subjects: dict[int, dict[str, str]] = {}
        merged_palette: list[dict[str, str]] = []
        seen_hex: set[str] = set()
        step_num = 1

        names_hi = ", ".join(b["subject_hi"] for b in bps)
        names_en = ", ".join(b["subject_en"] for b in bps)

        # Grand Opening Welcome
        steps.append(
            DrawingStep(
                step_number=step_num,
                phase="intro",
                step_label_hi=f"मेगा आर्ट क्लास: {len(bps)} प्यारी ड्राइंग और रंग!",
                step_label_en=f"Mega Art Class: {len(bps)} Cute Drawings & Colors!",
                narration=(
                    f"नमस्ते प्यारे बच्चों! किड्सहोम की मेगा ड्राइंग क्लास में आपका स्वागत है! आज हम एक साथ {len(bps)} मज़ेदार चीज़ें — {names_hi} — बनाना और उनमें सुंदर रंग भरना सीखेंगे। चलिए शुरू करते हैं!"
                    if is_hi
                    else f"Hello little artists! Welcome to Kidshome Mega Art Class! Today we will draw and color {len(bps)} fun pictures together: {names_en}. Let's begin!"
                ),
                chapter_index=1,
                chapter_title_hi=bps[0]["subject_hi"],
                chapter_title_en=bps[0]["subject_en"],
            )
        )
        step_num += 1

        for ch_idx, bp in enumerate(bps, start=1):
            chapter_palettes[ch_idx] = bp["palette"]
            chapter_subjects[ch_idx] = {"hi": bp["subject_hi"], "en": bp["subject_en"]}
            for c in bp["palette"]:
                hx = c["hex"].lower()
                if hx not in seen_hex:
                    seen_hex.add(hx)
                    merged_palette.append(c)

            # Chapter Intro Card
            steps.append(
                DrawingStep(
                    step_number=step_num,
                    phase="intro",
                    step_label_hi=f"भाग {ch_idx}/{len(bps)}: {bp['subject_hi']} बनाएं!",
                    step_label_en=f"Part {ch_idx}/{len(bps)}: Draw {bp['subject_en']}!",
                    narration=(
                        f"भाग {ch_idx}! अब हम नया पन्ना खोलते हैं और सीखते हैं {bp['subject_hi']} बनाना और उसमें रंग भरना!"
                        if is_hi
                        else f"Part {ch_idx}! Let's turn to a fresh page and draw and color {bp['subject_en']}!"
                    ),
                    chapter_index=ch_idx,
                    chapter_title_hi=bp["subject_hi"],
                    chapter_title_en=bp["subject_en"],
                )
            )
            step_num += 1

            # Draw & Color steps from this blueprint (skipping single-item intro/outro)
            for raw in bp["steps"]:
                if raw["phase"] in ("intro", "outro"):
                    continue
                steps.append(
                    DrawingStep(
                        step_number=step_num,
                        phase=raw["phase"],
                        step_label_hi=f"[{ch_idx}/{len(bps)}] {raw['label_hi']}",
                        step_label_en=f"[{ch_idx}/{len(bps)}] {raw['label_en']}",
                        narration=raw["narration_hi"] if is_hi else raw["narration_en"],
                        strokes=list(raw["strokes"]),
                        regions=list(raw["regions"]),
                        chapter_index=ch_idx,
                        chapter_title_hi=bp["subject_hi"],
                        chapter_title_en=bp["subject_en"],
                    )
                )
                step_num += 1

        # 2x2 Gallery Interactive Color Quiz & Recap
        for ch_idx, bp in enumerate(bps, start=1):
            top_colors_hi = " और ".join(c["name_hi"] for c in bp["palette"][:3])
            top_colors_en = " and ".join(c["name_en"] for c in bp["palette"][:3])
            steps.append(
                DrawingStep(
                    step_number=step_num,
                    phase="quiz",
                    step_label_hi=f"रंग पहचानो क्विज़ {ch_idx}: {bp['subject_hi']} = {top_colors_hi}!",
                    step_label_en=f"Color Quiz {ch_idx}: {bp['subject_en']} = {top_colors_en}!",
                    narration=(
                        f"रिवीज़न टाइम! बताओ बच्चों, हमने {bp['subject_hi']} में कौन-कौन से रंग भरे? बिल्कुल सही! {top_colors_hi}! शाबाश!"
                        if is_hi
                        else f"Color quiz time! Which colors did we use for {bp['subject_en']}? That's right: {top_colors_en}! Great job!"
                    ),
                    chapter_index=ch_idx,
                    chapter_title_hi=bp["subject_hi"],
                    chapter_title_en=bp["subject_en"],
                    quiz_highlight_chapter=ch_idx,
                )
            )
            step_num += 1

        # Grand Confetti Outro
        steps.append(
            DrawingStep(
                step_number=step_num,
                phase="outro",
                step_label_hi=f"वाह! आज की सभी {len(bps)} ड्राइंग तैयार हैं! 🌟",
                step_label_en=f"Hooray! All {len(bps)} Drawings Complete! 🌟",
                narration=(
                    f"ताली बजाओ प्यारे बच्चों! आज हमने {names_hi} बनाना और सुंदर रंग भरना सीखा। रोज़ ऐसे ही नए चित्र सीखने के लिए किड्सहोम को लाइक और सब्सक्राइब ज़रूर करें!"
                    if is_hi
                    else f"Hooray little artists! Today we drew and colored {names_en}! Hit like and subscribe to Kidshome for daily drawing fun!"
                ),
                chapter_index=len(bps),
                chapter_title_hi=bps[-1]["subject_hi"],
                chapter_title_en=bps[-1]["subject_en"],
                quiz_highlight_chapter=0,
            )
        )

        if is_hi:
            title = f"🎨 {len(bps)} मज़ेदार ड्राइंग व रंग सीखें: {bps[0]['subject_hi']}, {bps[1]['subject_hi']} ✨ Kids Drawing"[:100]
            description = (
                f"बच्चों के लिए {len(bps)}-इन-1 मेगा ड्राइंग और कलरिंग क्लास!\n"
                f"आज के चित्र: {names_hi}\n\n"
                f"सिखाए गए रंग: {', '.join(c['name_hi'] + ' (' + c['name_en'] + ')' for c in merged_palette)}\n\n"
                "रोज़ाना नए आसान ड्राइंग और रंग सीखने के लिए Kidshome को Subscribe करें!\n"
                "#KidsDrawing #LearnColors #DrawAndColor #HindiKids #KidsCartoon #Kidshome"
            )
            tags = [
                "learn to draw for kids",
                "drawing and coloring for kids",
                "draw and fill color",
                "bachon ki drawing",
                "rang bharna sikhe",
                "learn colors hindi english",
                f"how to draw {bps[0]['subject_en'].lower()}",
                f"how to draw {bps[1]['subject_en'].lower()}",
                "easy step by step drawing",
                "kids art compilation",
                "kidshome",
            ]
            moral = "हर दिन थोड़ा-सा चित्र बनाना और रंग भरना बच्चों की सोच और रचनात्मकता बढ़ाता है!"
        else:
            title = f"🎨 Draw & Color {len(bps)} Cute Pictures: {bps[0]['subject_en']}, {bps[1]['subject_en']} ✨ Kids Art"[:100]
            description = (
                f"Fun {len(bps)}-in-1 mega step-by-step drawing and coloring video for kids!\n"
                f"Drawings included: {names_en}\n\n"
                f"Colors learned: {', '.join(c['name_en'] for c in merged_palette)}\n"
                "#HowToDraw #DrawAndColor #KidsDrawing #LearnColors #Kidshome"
            )
            tags = [
                "how to draw for kids",
                "draw and color compilation",
                "learn colors for toddlers",
                "step by step kids drawing",
                f"how to draw {bps[0]['subject_en'].lower()}",
                "coloring book video",
                "kidshome",
            ]
            moral = "Practice a little drawing every day and watch your imagination shine!"

        return DrawingPackage(
            topic_id="_".join(b["topic_id"] for b in bps),
            subject_en=bps[0]["subject_en"],
            subject_hi=bps[0]["subject_hi"],
            title=title,
            description=description,
            tags=tags,
            moral=moral,
            palette=merged_palette[:8],
            steps=steps,
            chapter_palettes=chapter_palettes,
            chapter_subjects=chapter_subjects,
            chapter_topic_ids=[b["topic_id"] for b in bps],
        )

    def _enhance_with_gemini(
        self, pkg: DrawingPackage, idea: ViralVideoIdea | None = None
    ) -> DrawingPackage:
        """Let Gemini freshen YouTube SEO title, description, tags, and step narrations."""
        is_short = self.config.video_format == "shorts"
        pkg.tags = _merge_viral_tags(pkg.tags, idea, is_short=is_short)

        has_gemini = bool(self.config.gemini_api_key) and "your_gemini" not in self.config.gemini_api_key
        if not has_gemini:
            return pkg

        try:
            client = genai.Client(api_key=self.config.gemini_api_key)
            is_hi = self.config.story_language == "hi"
            lang_hint = (
                "Write title, description, moral, and all step narrations in warm, playful, easy-to-follow HINDI (Devanagari) for kids ages 3-8, naturally naming colors in both Hindi and English (e.g., 'लाल रंग यानी Red')."
                if is_hi
                else "Write everything in warm, playful English for kids ages 3-8."
            )
            viral_ctx = ""
            if idea is not None:
                viral_ctx = (
                    f"\nTop Viral Reference Video in this Category ({idea.view_count:,} views):\n"
                    f"- Viral Title: {idea.title}\n"
                    f"- Niche: {idea.niche}\n"
                    f"- Viral Tags: {', '.join(idea.tags[:12])}\n"
                    "Use the viral hook style and trending search keywords from this top video so our video ranks alongside it (100% original, never copy verbatim).\n"
                )
            shorts_hint = (
                "\nFORMAT: YouTube SHORTS (vertical, fast-paced)! Make Step 1 narration an exciting 2-second hook ('रुको! देखो...' / 'Wait! Watch what we draw!'), keep every narration punchy (8-14 words), and include '#Shorts' in the title and description."
                if is_short
                else "\nFORMAT: Long landscape episode. Keep narration warm and expressive (14-24 words per step)."
            )
            step_outline = [
                {
                    "step": s.step_number,
                    "phase": s.phase,
                    "subject": s.chapter_title_en or pkg.subject_en,
                    "label": s.step_label_en,
                    "colors": [r.color_name_en for r in s.regions],
                }
                for s in pkg.steps
            ]
            prompt = f"""
You are an expert Kids YouTube Drawing & Coloring SEO strategist and writer (Kidshome).
{lang_hint}
{viral_ctx}{shorts_hint}

Title rules:
- MUST be high-CTR, curiosity/joy-driven, with 1-2 kid-friendly emojis (🎨✨🌈) and explicitly name 2-3 specific drawing subjects from the steps below (e.g. आम, कार, तितली, Mango, Butterfly) so every video has a unique, searchable title.
- Do NOT use generic repeated titles like "Mega Art Class: 7 Cute Drawings & Colors for Kids".
- Strictly use 100% kid-safe, family-friendly words only (no ambiguous, adult, or inappropriate words).
- Keep title under 85 characters so #Shorts fits cleanly if needed.

Rewrite fresh, energetic, cheerful narrations and viral YouTube SEO metadata for these exact {len(pkg.steps)} steps:
{json.dumps(step_outline, ensure_ascii=False)}

Return ONLY valid JSON:
{{
  "title": "High-CTR, unique, kid-safe viral YouTube title naming specific drawings (under 85 chars)",
  "description": "Engaging SEO description with viral keywords and 6 hashtags",
  "tags": ["15 high-volume viral SEO tags mixing English & Hindi/Hinglish kids drawing keywords"],
  "moral": "Short encouraging thought",
  "narrations": ["one string per step in exact same order ({len(pkg.steps)} items)"]
}}
"""
            resp = client.models.generate_content(
                model=self.config.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.8,
                    max_output_tokens=4096,
                ),
            )
            raw = re.sub(r"^```json\s*|\s*```$", "", resp.text.strip(), flags=re.MULTILINE)
            data = json.loads(raw)
            narrations = data.get("narrations", [])
            if len(narrations) == len(pkg.steps):
                for step, text in zip(pkg.steps, narrations):
                    clean = str(text).strip()
                    if clean:
                        step.narration = clean
            if data.get("title"):
                pkg.title = str(data["title"]).strip()[:100]
            if data.get("description"):
                pkg.description = str(data["description"]).strip()
            if data.get("tags"):
                gemini_tags = [str(t).strip() for t in data["tags"] if str(t).strip()]
                pkg.tags = _merge_viral_tags(gemini_tags, idea, is_short=is_short)
            if data.get("moral"):
                pkg.moral = str(data["moral"]).strip()
        except Exception as exc:
            print(f"Gemini drawing narration enhancement skipped ({exc}); using curated lesson script.")
        return pkg

    def _try_gemini_custom_blueprint(self, topic: str) -> dict[str, Any] | None:
        """Generate a custom curated-shape-compatible dict via Gemini when an unseen topic is requested."""
        has_gemini = bool(self.config.gemini_api_key) and "your_gemini" not in self.config.gemini_api_key
        if not has_gemini or not topic.strip():
            return None
        try:
            client = genai.Client(api_key=self.config.gemini_api_key)
            prompt = f"""
Create a simple, cute, bold-lined kids coloring book SVG drawing blueprint for topic: "{topic}"
Coordinate space: viewBox 0 0 800 600 (keep main drawing centered inside x:140..660, y:100..500).

Return ONLY valid JSON:
{{
  "subject_en": "Cute ...",
  "subject_hi": "प्यारा ...",
  "palette": [{{"hex": "#EF4444", "name_en": "Red", "name_hi": "लाल"}}],
  "steps": [
    {{
      "phase": "draw|color",
      "label_hi": "short Hindi caption",
      "label_en": "short English caption",
      "narration_hi": "1-2 warm kid-friendly Hindi sentences",
      "narration_en": "1-2 warm kid-friendly English sentences",
      "strokes": [{{"path_d": "M ... L ... Z", "stroke_width": 8.5}}],
      "regions": [{{
        "region_id": "part1",
        "path_d": "M ... Z (closed path matching outline)",
        "fill_color": "#EF4444",
        "highlight_color": "#FCA5A5",
        "color_name_en": "Red",
        "color_name_hi": "लाल",
        "part_name_en": "Body",
        "part_name_hi": "शरीर"
      }}]
    }}
  ]
}}
Ensure at least 2 draw steps and 2 color steps. Every SVG path MUST start with M and stay inside 100..700 x 80..520.
"""
            resp = client.models.generate_content(
                model=self.config.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.6,
                    max_output_tokens=4096,
                ),
            )
            raw = re.sub(r"^```json\s*|\s*```$", "", resp.text.strip(), flags=re.MULTILINE)
            data = json.loads(raw)
            parsed_steps: list[dict[str, Any]] = []
            draw_count = 0
            color_count = 0
            for s in data.get("steps", []):
                strokes = [
                    DrawStroke(path_d=str(st["path_d"]), stroke_width=float(st.get("stroke_width", 8.5)))
                    for st in s.get("strokes", [])
                    if _is_valid_svg_path(str(st.get("path_d", "")))
                ]
                regions = [
                    ColorRegion(
                        region_id=str(rg.get("region_id", "part")),
                        path_d=str(rg["path_d"]),
                        fill_color=str(rg.get("fill_color", "#EF4444")),
                        highlight_color=str(rg.get("highlight_color", "#FCA5A5")),
                        color_name_en=str(rg.get("color_name_en", "Color")),
                        color_name_hi=str(rg.get("color_name_hi", "रंग")),
                        part_name_en=str(rg.get("part_name_en", "Part")),
                        part_name_hi=str(rg.get("part_name_hi", "भाग")),
                    )
                    for rg in s.get("regions", [])
                    if _is_valid_svg_path(str(rg.get("path_d", "")))
                ]
                phase = str(s.get("phase", "draw"))
                if phase == "draw" and strokes:
                    draw_count += 1
                elif phase == "color" and regions:
                    color_count += 1
                else:
                    continue
                parsed_steps.append(
                    {
                        "phase": phase,
                        "label_hi": str(s.get("label_hi", "")),
                        "label_en": str(s.get("label_en", "")),
                        "narration_hi": str(s.get("narration_hi", "")),
                        "narration_en": str(s.get("narration_en", "")),
                        "strokes": strokes,
                        "regions": regions,
                    }
                )
            if draw_count < 2 or color_count < 2:
                return None

            slug = re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_") or "custom_art"
            return {
                "topic_id": f"custom_{slug}",
                "subject_en": str(data.get("subject_en", topic.title())),
                "subject_hi": str(data.get("subject_hi", topic)),
                "keywords": [slug],
                "palette": list(data.get("palette", []))[:8],
                "steps": [
                    {
                        "phase": "intro",
                        "label_hi": f"आओ सीखें: {data.get('subject_hi', topic)}",
                        "label_en": f"Let's Draw {data.get('subject_en', topic.title())}",
                        "narration_hi": f"आज हम {data.get('subject_hi', topic)} बनाना और रंग भरना सीखेंगे!",
                        "narration_en": f"Today we will draw and color {data.get('subject_en', topic.title())}!",
                        "strokes": [],
                        "regions": [],
                    },
                    *parsed_steps,
                    {
                        "phase": "outro",
                        "label_hi": "वाह! सुंदर चित्र तैयार है!",
                        "label_en": "Hooray! Drawing Complete!",
                        "narration_hi": "बहुत सुंदर! हमारा चित्र तैयार हो गया है!",
                        "narration_en": "Awesome job! Our colorful drawing is complete!",
                        "strokes": [],
                        "regions": [],
                    },
                ],
            }
        except Exception as exc:
            print(f"Custom SVG Gemini generation fallback ({exc}).")
            return None

    def generate_lesson(
        self,
        idea: ViralVideoIdea,
        dry_run: bool = False,
        topic_override: str = "",
        chapters: int = 7,
        usage_counts: dict[str, int] | None = None,
    ) -> DrawingPackage:
        """Generate a drawing & coloring lesson (multi-chapter mega episode by default)."""
        chapters = max(1, chapters)
        bps = self._select_mega_blueprints(
            idea,
            chapters=chapters,
            topic_override=topic_override,
            usage_counts=usage_counts,
        )

        # Synthesize Chapter 1 with Gemini SVG when a custom topic is given OR when the top viral idea
        # doesn't match any curated blueprint (so our video is directly related to the #1 viral video).
        synth_topic = topic_override.strip()
        if not synth_topic and not dry_run and not idea.video_id.startswith(("draw_fb_", "fallback_")):
            idea_q = f"{idea.title} {idea.niche}".lower()
            matched_curated = any(
                any(kw in idea_q for kw in bp["keywords"])
                for bp in self._all_blueprints()
            )
            if not matched_curated:
                synth_topic = re.sub(r"#\S+", "", idea.title).strip()[:80]

        if synth_topic and not dry_run:
            query = synth_topic.lower().strip()
            matched_curated = any(
                bp["topic_id"] == query or any(kw in query for kw in bp["keywords"])
                for bp in self._all_blueprints()
            )
            if not matched_curated:
                custom_bp = self._try_gemini_custom_blueprint(synth_topic)
                if custom_bp is not None:
                    bps[0] = custom_bp

        pkg = self._build_mega_package(bps) if len(bps) > 1 else self._build_local_package(bps[0])
        if not dry_run:
            pkg = self._enhance_with_gemini(pkg, idea=idea)
        else:
            pkg.tags = _merge_viral_tags(pkg.tags, idea, is_short=(self.config.video_format == "shorts"))
        return pkg
