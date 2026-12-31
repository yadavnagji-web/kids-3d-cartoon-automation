"""Cross-platform Doodly Line-Art Generator, Stroke Vectorizer & Rajasthani Watercolor Colorizer.

Works identically on Windows and GitHub Actions Ubuntu Linux:
1. Generates crisp black-ink whiteboard sketches (Gemini Imagen -> Pollinations -> local SVG fallback)
2. Extracts natural artist-ordered single-stroke centerlines (Zhang-Suen thinning)
3. Colorizes with auto warm Indian skin-tone face detection + festive jewel-tone watercolor fills
"""

from __future__ import annotations

import hashlib
import math
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import cv2
import numpy as np
import requests
from google import genai
from google.genai import types
from PIL import Image

from config import Config
from src.authentic_story_bank import WhiteboardSceneSpec

W, H = 1920, 1080
WORK_W, WORK_H = 1280, 720
SCALE_X = W / WORK_W
SCALE_Y = H / WORK_H

SKIN_WARM = np.array([248.0, 202.0, 165.0], dtype=np.float32)

# Harmonious festive jewel-tone watercolor palettes cycling cleanly across scenes
SCENE_PALETTES = [
    {
        "glow_colors": [(255, 224, 120), (255, 167, 196), (144, 228, 255)],
        "palette": [(233, 30, 99), (255, 152, 0), (0, 188, 212), (255, 202, 40), (156, 39, 176), (255, 112, 67)],
    },
    {
        "glow_colors": [(255, 213, 79), (255, 171, 145), (165, 235, 245)],
        "palette": [(255, 167, 38), (233, 30, 99), (76, 175, 80), (0, 188, 212), (255, 202, 40), (171, 71, 188)],
    },
    {
        "glow_colors": [(255, 236, 179), (179, 229, 252), (248, 187, 208)],
        "palette": [(255, 152, 0), (233, 30, 99), (38, 166, 154), (255, 202, 40), (126, 87, 194), (66, 165, 245)],
    },
    {
        "glow_colors": [(255, 215, 75), (244, 143, 177), (206, 147, 216)],
        "palette": [(255, 179, 0), (236, 64, 122), (255, 112, 67), (126, 87, 194), (38, 198, 218), (102, 187, 106)],
    },
    {
        "glow_colors": [(255, 218, 68), (128, 228, 245), (248, 187, 208)],
        "palette": [(255, 196, 0), (0, 188, 212), (233, 30, 99), (255, 112, 67), (66, 165, 245), (171, 71, 188)],
    },
]


def _draw_local_doodly_fallback(scene_num: int, out_png: Path) -> Path:
    """Clean procedural Doodly black-ink line-art scene for offline/dry-run tests."""
    canvas = np.full((720, 1280, 3), 255, dtype=np.uint8)
    ink = (18, 18, 18)
    # Hills & rising sun
    pts = np.array([[60, 480], [280, 360], [560, 450], [880, 340], [1220, 470]], dtype=np.int32)
    cv2.polylines(canvas, [pts], False, ink, 4, cv2.LINE_AA)
    cv2.ellipse(canvas, (640, 360), (110, 110), 0, 180, 360, ink, 4, cv2.LINE_AA)
    for deg in range(-165, -10, 22):
        rad = math.radians(deg)
        cv2.line(
            canvas,
            (int(640 + 130 * math.cos(rad)), int(360 + 130 * math.sin(rad))),
            (int(640 + 185 * math.cos(rad)), int(360 + 185 * math.sin(rad))),
            ink, 3, cv2.LINE_AA,
        )
    # Simple iconic storybook open book + smiling hero silhouette + diya
    cv2.rectangle(canvas, (490, 470), (790, 590), ink, 4, cv2.LINE_AA)
    cv2.line(canvas, (640, 470), (640, 590), ink, 4, cv2.LINE_AA)
    cv2.circle(canvas, (640, 280), 48, ink, 4, cv2.LINE_AA)
    cv2.circle(canvas, (624, 274), 5, ink, -1)
    cv2.circle(canvas, (656, 274), 5, ink, -1)
    cv2.ellipse(canvas, (640, 294), (16, 10), 0, 10, 170, ink, 3, cv2.LINE_AA)
    cv2.rectangle(canvas, (585, 330), (695, 455), ink, 4, cv2.LINE_AA)
    # Small trees left & right
    for tx in (230, 1040):
        cv2.rectangle(canvas, (tx - 16, 480), (tx + 16, 580), ink, 4, cv2.LINE_AA)
        cv2.circle(canvas, (tx, 435), 62, ink, 4, cv2.LINE_AA)
    cv2.line(canvas, (70, 595), (1210, 595), ink, 4, cv2.LINE_AA)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_png), canvas)
    return out_png


def generate_lineart_image(cfg: Config, spec: WhiteboardSceneSpec, seed: int, out_png: Path, dry_run: bool = False) -> Path:
    """Generate crisp black-ink Doodly line-art on solid white using Gemini Imagen -> Pollinations -> fallback."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    if dry_run:
        return _draw_local_doodly_fallback(spec.scene_number, out_png)

    prompt = spec.visual_prompt
    if "white background" not in prompt.lower():
        prompt = (
            "Doodly whiteboard animation style black ink line art on pure solid #FFFFFF white background. "
            f"{prompt} Clean bold black marker outlines, NO shading, NO color, NO text, wide white margins."
        )

    # 1. Primary: Gemini Imagen / Gemini Flash Image via GEMINI_API_KEY
    if cfg.gemini_api_key and "your_gemini" not in cfg.gemini_api_key:
        try:
            client = genai.Client(api_key=cfg.gemini_api_key)
            result = client.models.generate_images(
                model="imagen-3.0-generate-002",
                prompt=prompt,
                config=types.GenerateImagesConfig(
                    number_of_images=1,
                    aspect_ratio="16:9",
                    person_generation="allow_adult",
                ),
            )
            img_bytes = result.generated_images[0].image.image_bytes
            img = Image.open(BytesIO(img_bytes)).convert("RGB")
            img.save(out_png, format="PNG")
            return out_png
        except Exception as exc:
            print(f"Imagen line-art fallback for scene {spec.scene_number}: {exc}", flush=True)

    # 2. Secondary: Pollinations AI (free unlimited Doodly line-art backup)
    encoded = quote(prompt[:440])
    urls = [
        f"https://image.pollinations.ai/prompt/{encoded}?width=1280&height=720&nologo=true&seed={seed}",
        f"https://image.pollinations.ai/prompt/{encoded}?width=1280&height=720&nologo=true&seed={seed}&model=turbo",
    ]
    for attempt in range(3):
        try:
            resp = requests.get(urls[attempt % len(urls)], timeout=60)
            resp.raise_for_status()
            img = Image.open(BytesIO(resp.content)).convert("RGB")
            img.save(out_png, format="PNG")
            time.sleep(1.2)
            return out_png
        except Exception as exc:
            print(f"Pollinations line-art attempt {attempt + 1} failed (scene {spec.scene_number}): {exc}", flush=True)
            time.sleep(2.0)

    # 3. Emergency safe local fallback
    return _draw_local_doodly_fallback(spec.scene_number, out_png)


def zhang_suen_thinning(binary: np.ndarray) -> np.ndarray:
    img = (binary > 0).astype(np.uint8)
    img = np.pad(img, 1, mode="constant", constant_values=0)
    while True:
        changed = False
        for step in (0, 1):
            p2, p3, p4 = img[:-2, 1:-1], img[:-2, 2:], img[1:-1, 2:]
            p5, p6, p7 = img[2:, 2:], img[2:, 1:-1], img[2:, :-2]
            p8, p9, p1 = img[1:-1, :-2], img[:-2, :-2], img[1:-1, 1:-1]
            nbrs = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            trans = (
                ((p2 == 0) & (p3 == 1)).astype(np.uint8)
                + ((p3 == 0) & (p4 == 1)).astype(np.uint8)
                + ((p4 == 0) & (p5 == 1)).astype(np.uint8)
                + ((p5 == 0) & (p6 == 1)).astype(np.uint8)
                + ((p6 == 0) & (p7 == 1)).astype(np.uint8)
                + ((p7 == 0) & (p8 == 1)).astype(np.uint8)
                + ((p8 == 0) & (p9 == 1)).astype(np.uint8)
                + ((p9 == 0) & (p2 == 1)).astype(np.uint8)
            )
            cond = (p1 == 1) & (nbrs >= 2) & (nbrs <= 6) & (trans == 1)
            cond &= (((p2 * p4 * p6) == 0) & ((p4 * p6 * p8) == 0)) if step == 0 else (((p2 * p4 * p8) == 0) & ((p2 * p6 * p8) == 0))
            if np.any(cond):
                img[1:-1, 1:-1][cond] = 0
                changed = True
        if not changed:
            break
    return img[1:-1, 1:-1]


def extract_ordered_strokes(gray_1080: np.ndarray) -> list[dict]:
    """Extract greedy nearest-neighbor artist-ordered single-stroke centerlines."""
    work_gray = cv2.resize(gray_1080, (WORK_W, WORK_H), interpolation=cv2.INTER_AREA)
    binary = (work_gray < 190).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    clean_bin = np.zeros_like(binary)
    for lbl in range(1, n_lbl):
        if stats[lbl, cv2.CC_STAT_AREA] >= 6:
            clean_bin[lbls == lbl] = 1

    dist_map = cv2.distanceTransform(clean_bin, cv2.DIST_L2, 5)
    skel = zhang_suen_thinning(clean_bin)
    ys, xs = np.nonzero(skel)
    if len(ys) == 0:
        return []

    pix_set = set(zip(xs.tolist(), ys.tolist()))
    offsets = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]
    adj = {p: [(p[0] + dx, p[1] + dy) for dx, dy in offsets if (p[0] + dx, p[1] + dy) in pix_set] for p in pix_set}

    visited = set()
    def ekey(a, b): return (a, b) if a < b else (b, a)

    seeds = (
        [p for p, n in adj.items() if len(n) == 1]
        + [p for p, n in adj.items() if len(n) >= 3]
        + [p for p, n in adj.items() if len(n) == 2]
    )
    raw = []
    for seed in seeds:
        for nxt in adj[seed]:
            ek = ekey(seed, nxt)
            if ek in visited:
                continue
            path = [seed, nxt]
            visited.add(ek)
            prev, curr = seed, nxt
            while True:
                nbrs = [n for n in adj[curr] if n != prev and ekey(curr, n) not in visited]
                if not nbrs:
                    break
                chosen = nbrs[0]
                visited.add(ekey(curr, chosen))
                path.append(chosen)
                prev, curr = curr, chosen
                if curr == seed:
                    break
            if len(path) >= 5:
                raw.append(path)

    strokes = []
    for pts in raw:
        arr = np.array(pts, dtype=np.float32).reshape(-1, 1, 2)
        approx = cv2.approxPolyDP(arr, epsilon=1.6, closed=False).reshape(-1, 2)
        if len(approx) < 2:
            continue
        diffs = np.diff(approx, axis=0)
        tlen = float(np.hypot(diffs[:, 0], diffs[:, 1]).sum())
        if tlen < 7.0:
            continue
        med_r = float(np.median([float(dist_map[y, x]) for x, y in pts[::max(1, len(pts) // 16)]]))
        sw = round(max(2.0, min(11.0, med_r * 2.15 * SCALE_X)), 2)
        s_pts = [[round(float(x * SCALE_X), 1), round(float(y * SCALE_Y), 1)] for x, y in approx]
        strokes.append({"points": s_pts, "length": round(tlen * SCALE_X, 1), "width": sw})

    if len(strokes) <= 1:
        return strokes
    # Greedy nearest-neighbor traversal starting top-left
    rem = sorted(strokes, key=lambda s: s["points"][0][0] * 0.6 + s["points"][0][1])
    ordered = [rem.pop(0)]
    while rem:
        last = ordered[-1]["points"][-1]
        best_i, best_d, flip = 0, float("inf"), False
        for i, c in enumerate(rem):
            p0, p1 = c["points"][0], c["points"][-1]
            d0 = (p0[0] - last[0]) ** 2 + (p0[1] - last[1]) ** 2
            d1 = (p1[0] - last[0]) ** 2 + (p1[1] - last[1]) ** 2
            if d0 < best_d:
                best_d, best_i, flip = d0, i, False
            if d1 < best_d:
                best_d, best_i, flip = d1, i, True
        ch = rem.pop(best_i)
        if flip:
            ch["points"] = list(reversed(ch["points"]))
        ordered.append(ch)
    return ordered


def _detect_face_labels(labels: np.ndarray, stats: np.ndarray, ink_barrier: np.ndarray) -> set[int]:
    """Automatically detect cartoon face regions (compact closed shapes enclosing 2+ eye/mouth features)."""
    face_ids: set[int] = set()
    n_ink, _, ink_stats, _ = cv2.connectedComponentsWithStats(ink_barrier, connectivity=8)
    interior_counts: dict[int, int] = {}
    for il in range(1, n_ink):
        ia = int(ink_stats[il, cv2.CC_STAT_AREA])
        if ia < 6 or ia > 2200:
            continue
        ix, iy = int(ink_stats[il, cv2.CC_STAT_LEFT]), int(ink_stats[il, cv2.CC_STAT_TOP])
        iw, ih = int(ink_stats[il, cv2.CC_STAT_WIDTH]), int(ink_stats[il, cv2.CC_STAT_HEIGHT])
        x1, y1 = max(0, ix - 2), max(0, iy - 2)
        x2, y2 = min(W - 1, ix + iw + 2), min(H - 1, iy + ih + 2)
        ring = np.concatenate([labels[y1, x1:x2 + 1], labels[y2, x1:x2 + 1], labels[y1:y2 + 1, x1], labels[y1:y2 + 1, x2]])
        ring = ring[ring > 0]
        if len(ring) == 0:
            continue
        vals, cnts = np.unique(ring, return_counts=True)
        if cnts.max() / len(ring) >= 0.72:
            dom = int(vals[np.argmax(cnts)])
            interior_counts[dom] = interior_counts.get(dom, 0) + 1

    for lbl, cnt in interior_counts.items():
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        rw, rh = int(stats[lbl, cv2.CC_STAT_WIDTH]), int(stats[lbl, cv2.CC_STAT_HEIGHT])
        if cnt >= 2 and 350 <= area <= 38000 and 0.55 <= (rw / max(rh, 1.0)) <= 1.75:
            face_ids.add(lbl)
    return face_ids


def process_scene_art(raw_path: Path, scene_idx: int, out_color_png: Path) -> list[dict]:
    """Fit raw line-art into 1920x1080, vectorize ordered strokes, and colorize with festive jewel palettes."""
    img = cv2.imread(str(raw_path), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Unable to read {raw_path}")

    ih, iw = img.shape[:2]
    box_w, box_h = 1720, 830
    scale = min(box_w / iw, box_h / ih)
    nw, nh = int(iw * scale), int(ih * scale)
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)

    canvas = np.full((H, W, 3), 255, dtype=np.uint8)
    ox, oy = (W - nw) // 2, 112 + (box_h - nh) // 2
    canvas[oy:oy + nh, ox:ox + nw] = resized

    gray = cv2.cvtColor(canvas, cv2.COLOR_BGR2GRAY)
    ink_alpha = np.clip((235.0 - gray.astype(np.float32)) / (235.0 - 95.0), 0.0, 1.0)
    strokes = extract_ordered_strokes(gray)

    # Colorize enclosed regions with natural skin-tone faces + Rajasthani jewel watercolor palette
    theme = SCENE_PALETTES[(scene_idx - 1) % len(SCENE_PALETTES)]
    palette_rgb = theme["palette"]
    barrier = (ink_alpha > 0.32).astype(np.uint8)
    k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    open_space = (1 - cv2.dilate(barrier, k3, iterations=1)).astype(np.uint8)
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(open_space, connectivity=4)

    border_labels = set(np.unique(labels[0, :]).tolist() + np.unique(labels[H - 1, :]).tolist() + np.unique(labels[:, 0]).tolist() + np.unique(labels[:, W - 1]).tolist())
    border_labels.discard(0)

    face_labels = _detect_face_labels(labels, stats, barrier)
    face_centers = [(float(centroids[fl][0]), float(centroids[fl][1]), float(stats[fl, cv2.CC_STAT_WIDTH])) for fl in face_labels]

    # Soft luminous pastel watercolor halo hugging artwork
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    c1, c2, c3 = [np.array(c, dtype=np.float32) for c in theme["glow_colors"]]
    dx, dy = (xx - W / 2.0) / 560.0, (yy - H / 2.0) / 340.0
    aura = np.full((H, W, 3), 255.0, dtype=np.float32)
    for w_map, col, st in [
        (np.exp(-1.5 * (dx * dx + dy * dy)), c1, 0.36),
        (np.exp(-0.9 * ((dx + 0.45) ** 2 + (dy - 0.15) ** 2)), c2, 0.24),
        (np.exp(-0.9 * ((dx - 0.45) ** 2 + (dy + 0.15) ** 2)), c3, 0.24),
    ]:
        a = np.clip(w_map * st, 0.0, 0.45)[:, :, None]
        aura = aura * (1.0 - a) + col[None, None, :] * a

    ink_dil = cv2.dilate(barrier, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)), iterations=1)
    dist_ink = cv2.distanceTransform(1 - ink_dil, cv2.DIST_L2, 5)
    aura_mask = cv2.GaussianBlur(np.clip(1.0 - dist_ink / 165.0, 0.0, 1.0), (41, 41), 0)

    color_rgb = aura.copy()
    color_alpha = np.clip(aura_mask * 0.76, 0.0, 0.76)

    rng = np.random.default_rng(1000 + scene_idx)
    grain = cv2.resize(rng.normal(0.0, 6.5, (H // 8, W // 8)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    max_area = 0.22 * W * H

    for lbl in range(1, num_labels):
        if lbl in border_labels:
            continue
        area = int(stats[lbl, cv2.CC_STAT_AREA])
        if area < 24 or area > max_area:
            continue
        rx, ry = int(stats[lbl, cv2.CC_STAT_LEFT]), int(stats[lbl, cv2.CC_STAT_TOP])
        rw, rh = int(stats[lbl, cv2.CC_STAT_WIDTH]), int(stats[lbl, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[lbl][0]), float(centroids[lbl][1])
        sub_m = labels[ry:ry + rh, rx:rx + rw] == lbl
        sub_m_dil = cv2.dilate(sub_m.astype(np.uint8), k3, iterations=1) > 0

        is_face = lbl in face_labels
        is_skin_limb = (
            not is_face
            and area < 5500
            and any(
                (abs(cx - fx) < fw * 1.15 and 0 < (cy - fy) < fw * 1.15 and area < 2400)
                or (abs(cx - fx) < fw * 1.8 and (cy - fy) > fw * 2.5 and area < 3500)
                for fx, fy, fw in face_centers
            )
        )
        if not is_face and 24 <= area <= 260 and 0.6 <= (rw / max(rh, 1)) <= 1.65:
            color_rgb[ry:ry + rh, rx:rx + rw][sub_m] = np.array([255.0, 250.0, 238.0], dtype=np.float32)
            color_alpha[ry:ry + rh, rx:rx + rw][sub_m] = 0.94
            continue

        if is_face or is_skin_limb:
            pastel_col = SKIN_WARM
        else:
            cidx = int((round(cx / 75.0) * 3 + round(cy / 60.0) * 5 + lbl) % len(palette_rgb))
            base = np.array(palette_rgb[cidx], dtype=np.float32)
            sat = 0.44 if area > 45000 else (0.70 if area > 12000 else 0.84)
            pastel_col = base * sat + 255.0 * (1.0 - sat)

        ly = (yy[ry:ry + rh, rx:rx + rw] - ry) / max(rh, 1.0)
        lx = (xx[ry:ry + rh, rx:rx + rw] - rx) / max(rw, 1.0)
        shade = 1.07 - 0.16 * (0.65 * ly + 0.35 * lx)
        shaded = np.clip(pastel_col[None, None, :] * shade[:, :, None] + grain[ry:ry + rh, rx:rx + rw, None], 0.0, 255.0)
        color_rgb[ry:ry + rh, rx:rx + rw][sub_m_dil] = shaded[sub_m_dil]
        color_alpha[ry:ry + rh, rx:rx + rw][sub_m_dil] = 0.96

    ink_rgb = np.array([24.0, 18.0, 36.0], dtype=np.float32)
    final_rgb = ink_rgb[None, None, :] * ink_alpha[:, :, None] + color_rgb * (1.0 - ink_alpha[:, :, None])
    final_alpha = np.maximum(color_alpha, ink_alpha)
    out_rgba = np.dstack([np.clip(final_rgb[:, :, ::-1], 0, 255).astype(np.uint8), np.clip(final_alpha * 255.0, 0, 255).astype(np.uint8)])
    out_color_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_color_png), out_rgba)
    return strokes


def build_all_scene_art(cfg: Config, specs: list[WhiteboardSceneSpec], story_seed_key: str, work_dir: Path, dry_run: bool = False) -> list[tuple[Path, list[dict]]]:
    """Generate, vectorize, and colorize all scenes for one whiteboard episode."""
    base_seed = int(hashlib.md5(story_seed_key.encode("utf-8")).hexdigest()[:6], 16)
    results: list[tuple[Path, list[dict]]] = []
    for spec in specs:
        raw_png = work_dir / f"raw_scene_{spec.scene_number:02d}.png"
        col_png = work_dir / f"color_scene_{spec.scene_number:02d}.png"
        generate_lineart_image(cfg, spec, base_seed + spec.scene_number * 17, raw_png, dry_run=dry_run)
        strokes = process_scene_art(raw_png, spec.scene_number, col_png)
        results.append((col_png, strokes))
    return results
