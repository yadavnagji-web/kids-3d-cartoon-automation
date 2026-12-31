"""Cross-platform Glittering Colorful 1080p Whiteboard Renderer & High-CTR Thumbnail Builder.

Runs identically on Windows and GitHub Actions Ubuntu Linux (google-chrome + Noto Sans Devanagari).
Produces frame-accurate MP4 segments (zero audio-video drift) with:
- Pearlescent rainbow-aurora whiteboard canvas
- Real marker hand (assets/hand_marker.jpg) tracking exact vectorized stroke tips
- Live 4-point gold & rainbow glitter stars bursting from marker tip + ambient twinkling stars
- Diagonal golden shimmer light-sweep on completed scenes + glittering golden wipe transitions
- Crisp Devanagari Hindi gradient header & gold-bordered synced caption pills
- High-CTR 1280x720 Glittering Colorful YouTube Thumbnail with channel logo
"""

from __future__ import annotations

import base64
import math
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

from config import Config
from src.authentic_story_bank import AuthenticStoryTopic, WhiteboardSceneSpec, get_viral_hook
from src.voice_generator import SceneAudio

W, H = 1920, 1080
FPS = 30
SCENE_GAP_SEC = 0.80


def find_headless_browser() -> str:
    """Locate Chrome/Chromium/Edge on Linux (GitHub Actions) or Windows."""
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    for win_path in (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(win_path).exists():
            return win_path
    raise RuntimeError("No headless Chrome/Chromium/Edge browser found for Devanagari rendering.")


def _screenshot_html(html_content: str, width: int, height: int, html_path: Path, out_png: Path) -> None:
    browser = find_headless_browser()
    html_path.write_text(html_content, encoding="utf-8")
    cmd = [
        browser,
        "--headless=new",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--window-size={width},{height}",
        "--force-device-scale-factor=1",
        f"--screenshot={out_png}",
        html_path.resolve().as_uri(),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _load_hand_marker(hand_path: Path):
    if not hand_path.exists():
        return None, (0, 0)
    img = cv2.imread(str(hand_path), cv2.IMREAD_COLOR)
    if img is None:
        return None, (0, 0)
    target_h = 520
    scale = target_h / img.shape[0]
    img = cv2.resize(img, (int(img.shape[1] * scale), target_h), interpolation=cv2.INTER_AREA)

    b, g, r = img[:, :, 0].astype(np.float32), img[:, :, 1].astype(np.float32), img[:, :, 2].astype(np.float32)
    max_rb = np.maximum(r, b)
    alpha = np.clip(1.0 - ((g - max_rb) - 22.0) / 42.0, 0.0, 1.0)
    alpha_u8 = (alpha * 255).astype(np.uint8)
    alpha_u8 = cv2.erode(alpha_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
    alpha_u8 = cv2.GaussianBlur(alpha_u8, (3, 3), 0)

    despilled = img.copy().astype(np.float32)
    despilled[:, :, 1] = np.minimum(despilled[:, :, 1], max_rb + 12.0)
    despilled = np.clip(despilled, 0, 255).astype(np.uint8)

    ys, xs = np.where(alpha_u8 > 140)
    if len(xs) == 0:
        return None, (0, 0)
    min_x = int(xs.min())
    tip_y = int(np.median(ys[xs <= min_x + 6]))
    return np.dstack([despilled, alpha_u8]), (min_x + 2, tip_y)


def _make_pearlescent_bg() -> np.ndarray:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx, ny = xx / W, yy / H
    bg = np.full((H, W, 3), 252.0, dtype=np.float32)
    bg[:, :, 0], bg[:, :, 1], bg[:, :, 2] = 250.0, 251.0, 255.0
    for cx, cy, bgr, strength in [
        (0.0, 0.0, np.array([150.0, 220.0, 255.0]), 0.16),
        (1.0, 0.0, np.array([215.0, 175.0, 255.0]), 0.15),
        (0.0, 1.0, np.array([245.0, 235.0, 165.0]), 0.14),
        (1.0, 1.0, np.array([250.0, 195.0, 225.0]), 0.15),
    ]:
        w = np.exp(-3.6 * ((nx - cx) ** 2 + (ny - cy) ** 2)) * strength
        bg = bg * (1.0 - w[:, :, None]) + bgr[None, None, :] * w[:, :, None]
    out = np.clip(bg, 0, 255).astype(np.uint8)
    for x in range(68, W - 68):
        p = (x - 68) / (W - 136)
        if p < 0.5:
            t = p * 2.0
            col = (int(140 * t), int(180 - 140 * t), int(255 - 15 * t))
        else:
            t = (p - 0.5) * 2.0
            col = (int(140 + 80 * t), int(40 + 150 * t), int(240 - 160 * t))
        out[95:99, x] = col
    return out


def _build_star_sprites():
    colors_bgr = [
        (40, 225, 255), (145, 75, 255), (255, 230, 50),
        (30, 175, 255), (255, 95, 235), (135, 255, 110),
    ]
    sizes = [25, 39, 57]
    sprites = {}
    white = np.array([255.0, 255.0, 255.0], dtype=np.float32)
    for ci, col in enumerate(colors_bgr):
        col_arr = np.array(col, dtype=np.float32)
        for si, sz in enumerate(sizes):
            half = sz // 2
            yy, xx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float32)
            ax, ay = np.abs(xx), np.abs(yy)
            r = np.sqrt(xx * xx + yy * yy) / max(half, 1.0)
            sh = np.exp(-ay * 1.15) * np.exp(-ax / (half * 0.42))
            sv = np.exp(-ax * 1.15) * np.exp(-ay / (half * 0.42))
            u, v = np.abs(xx + yy) * 0.7071, np.abs(xx - yy) * 0.7071
            dg = 0.42 * (np.exp(-u * 1.3) * np.exp(-v / (half * 0.25)) + np.exp(-v * 1.3) * np.exp(-u / (half * 0.25)))
            core = np.exp(-7.5 * r * r)
            inten = np.clip(np.maximum.reduce([sh, sv, dg, core]) + 0.45 * np.exp(-3.2 * r * r), 0.0, 1.0)
            cw = np.clip(core * 1.2 + np.maximum(sh, sv) * 0.55, 0.0, 1.0)
            rgb = col_arr[None, None, :] * (1.0 - cw[:, :, None]) + white[None, None, :] * cw[:, :, None]
            sprites[(ci, si)] = np.clip(rgb * inten[:, :, None], 0.0, 255.0).astype(np.uint8)
    return sprites, len(colors_bgr)


def _add_star(frame: np.ndarray, sprite: np.ndarray, cx: int, cy: int, brightness: float = 1.0):
    if brightness <= 0.04:
        return
    sh, sw = sprite.shape[:2]
    x, y = cx - sw // 2, cy - sh // 2
    x1, y1, x2, y2 = max(0, x), max(0, y), min(W, x + sw), min(H, y + sh)
    if x1 >= x2 or y1 >= y2:
        return
    roi = frame[y1:y2, x1:x2]
    spr = sprite[y1 - y:y2 - y, x1 - x:x2 - x]
    if brightness < 0.98:
        spr = cv2.convertScaleAbs(spr, alpha=brightness, beta=0)
    cv2.add(roi, spr, dst=roi)
    if brightness > 0.35 and sw >= 25:
        rc = max(2, int(sw * 0.09 * brightness))
        cv2.line(frame, (cx - rc * 2, cy), (cx + rc * 2, cy), (60, 200, 255), 1, cv2.LINE_AA)
        cv2.line(frame, (cx, cy - rc * 2), (cx, cy + rc * 2), (60, 200, 255), 1, cv2.LINE_AA)
        cv2.circle(frame, (cx, cy), max(1, rc // 2), (255, 255, 255), -1, cv2.LINE_AA)


def _alpha_blit(dst: np.ndarray, src_rgba: np.ndarray, x: int, y: int, opacity: float = 1.0):
    sh, sw = src_rgba.shape[:2]
    x1, y1, x2, y2 = max(0, x), max(0, y), min(dst.shape[1], x + sw), min(dst.shape[0], y + sh)
    if x1 >= x2 or y1 >= y2:
        return
    roi_s = src_rgba[y1 - y:y2 - y, x1 - x:x2 - x]
    a = (roi_s[:, :, 3:4].astype(np.float32) / 255.0) * opacity
    dst[y1:y2, x1:x2] = (roi_s[:, :, :3].astype(np.float32) * a + dst[y1:y2, x1:x2].astype(np.float32) * (1.0 - a)).astype(np.uint8)


def _split_captions(narration: str, speech_dur: float) -> list[dict]:
    sents, buf = [], ""
    for ch in narration:
        buf += ch
        if ch in ("।", "!", "?"):
            if buf.strip():
                sents.append(buf.strip())
            buf = ""
    if buf.strip():
        sents.append(buf.strip())
    chunks = []
    for s in sents:
        if len(s) <= 82:
            chunks.append(s)
        else:
            words = s.split()
            m = len(words) // 2
            chunks.extend([" ".join(words[:m]), " ".join(words[m:])])
    tot = sum(max(1, len(c)) for c in chunks)
    timed, cur = [], 0.0
    for idx, c in enumerate(chunks):
        dur = speech_dur * (max(1, len(c)) / tot)
        end = speech_dur if idx == len(chunks) - 1 else cur + dur
        timed.append({"text": c, "start": round(cur, 3), "end": round(end, 3)})
        cur = end
    return timed


def _render_ui_pack(spec: WhiteboardSceneSpec, total_scenes: int, speech_dur: float, ui_dir: Path) -> dict:
    captions = _split_captions(spec.narration, speech_dur)
    cap_h, header_h = 114, 94
    total_h = header_h + cap_h * len(captions)
    out_png = ui_dir / f"ui_{spec.scene_number:02d}.png"
    html_path = ui_dir / f"ui_{spec.scene_number:02d}.html"

    cap_divs = "".join(f'<div class="cap-row"><div class="cap-pill">{c["text"]}</div></div>' for c in captions)
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; width: 1920px; height: {total_h}px; background: #00ff00; overflow: hidden;
  font-family: 'Noto Sans Devanagari', 'Nirmala UI', 'Mangal', sans-serif; }}
.header {{ width: 1920px; height: {header_h}px; display: flex; align-items: center; justify-content: space-between; padding: 0 74px; }}
.left {{ display: flex; align-items: center; gap: 18px; }}
.badge {{ background: linear-gradient(135deg, #FF6D00 0%, #E91E63 55%, #7B1FA2 100%); color: #FFF; font-size: 22px; font-weight: 700;
  padding: 7px 20px; border-radius: 999px; border: 2px solid #FFD54F; }}
.title {{ color: #2A1044; font-size: 36px; font-weight: 700; }}
.sub {{ color: #C2185B; font-size: 24px; font-weight: 700; }}
.cap-row {{ width: 1920px; height: {cap_h}px; display: flex; align-items: center; justify-content: center; padding: 0 80px; }}
.cap-pill {{ background: linear-gradient(135deg, rgba(34,14,62,0.94), rgba(88,16,74,0.94), rgba(128,28,58,0.94)); color: #FFFDF4;
  font-size: 32px; font-weight: 600; line-height: 1.35; padding: 14px 36px; border-radius: 18px; text-align: center; max-width: 1720px; border: 3px solid #FFD54F; }}
</style></head><body>
  <div class="header"><div class="left"><span class="badge">✦ दृश्य {spec.scene_number:02d} / {total_scenes:02d}</span><span class="title">{spec.title_hi}</span></div>
  <div class="sub">✦ {spec.subtitle_hi} ✦</div></div>
  {cap_divs}
</body></html>"""
    _screenshot_html(html, 1920, total_h, html_path, out_png)

    spr = cv2.imread(str(out_png), cv2.IMREAD_COLOR)
    b, g, r = spr[:, :, 0].astype(np.float32), spr[:, :, 1].astype(np.float32), spr[:, :, 2].astype(np.float32)
    alpha = np.clip(1.0 - ((g - np.maximum(r, b)) - 35.0) / 55.0, 0.0, 1.0)
    spr_f = spr.astype(np.float32)
    spr_f[:, :, 1] = np.minimum(spr_f[:, :, 1], np.maximum(r, b) + 10.0)
    rgba = np.dstack([np.clip(spr_f, 0, 255).astype(np.uint8), (alpha * 255).astype(np.uint8)])

    return {
        "header": rgba[0:header_h],
        "captions": [
            {"start": c["start"], "end": c["end"], "rgba": rgba[header_h + i * cap_h:header_h + (i + 1) * cap_h]}
            for i, c in enumerate(captions)
        ],
    }


def _build_prog_strip() -> np.ndarray:
    bw = W - 140
    strip = np.zeros((5, bw, 3), dtype=np.uint8)
    stops = [(0.0, (0, 120, 255)), (0.33, (120, 35, 240)), (0.66, (220, 195, 20)), (1.0, (45, 215, 255))]
    for x in range(bw):
        p = x / max(bw - 1, 1)
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= p <= p1:
                t = (p - p0) / (p1 - p0)
                strip[:, x] = tuple(int(c0[k] + (c1[k] - c0[k]) * t) for k in range(3))
                break
    return strip


class GlitterWhiteboardRenderer:
    """Renders glittering colorful 1080p whiteboard episodes & thumbnails."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def render_episode(
        self,
        specs: list[WhiteboardSceneSpec],
        art_list: list[tuple[Path, list[dict]]],
        audios: list[SceneAudio],
        work_dir: Path,
    ) -> list[Path]:
        ui_dir = work_dir / "ui_cache"
        ui_dir.mkdir(parents=True, exist_ok=True)
        bg = _make_pearlescent_bg()
        hand_rgba, hand_tip = _load_hand_marker(self.config.assets_dir / "hand_marker.jpg")
        star_sprites, n_colors = _build_star_sprites()
        prog_strip = _build_prog_strip()
        audio_map = {a.scene_number: a for a in audios}

        segment_paths: list[Path] = []
        total_scenes = len(specs)

        for spec, (col_png, strokes) in zip(specs, art_list):
            sa = audio_map[spec.scene_number]
            speech_dur = sa.duration_seconds
            scene_dur = round(speech_dur + SCENE_GAP_SEC, 3)

            # Build padded audio segment for zero-drift per-scene muxing
            padded_audio = work_dir / f"scene_{spec.scene_number:02d}_padded.mp3"
            subprocess.run([
                "ffmpeg", "-y", "-v", "error", "-i", str(sa.audio_path),
                "-af", f"apad=pad_dur={SCENE_GAP_SEC}", "-t", f"{scene_dur:.3f}",
                "-ar", "44100", "-ac", "2", "-b:a", "192k", str(padded_audio),
            ], check=True)

            ui_pack = _render_ui_pack(spec, total_scenes, speech_dur, ui_dir)
            seg_mp4 = work_dir / f"seg_{spec.scene_number:02d}.mp4"
            self._render_one_scene(
                spec.scene_number, total_scenes, col_png, strokes, padded_audio,
                speech_dur, scene_dur, bg, hand_rgba, hand_tip, ui_pack, star_sprites, n_colors, prog_strip, seg_mp4
            )
            segment_paths.append(seg_mp4)
        return segment_paths

    def _render_one_scene(
        self, sid: int, total_scenes: int, col_png: Path, strokes: list[dict], padded_audio: Path,
        speech_dur: float, scene_dur: float, bg: np.ndarray, hand_rgba, hand_tip, ui_pack: dict,
        star_sprites, n_colors: int, prog_strip: np.ndarray, out_mp4: Path,
    ) -> None:
        col_rgba = cv2.imread(str(col_png), cv2.IMREAD_UNCHANGED)
        col_alpha = col_rgba[:, :, 3].astype(np.float32) / 255.0
        col_bgr = col_rgba[:, :, :3].astype(np.float32)

        segs, cum = [], 0.0
        for s in strokes:
            pts, sw = s["points"], float(s["width"])
            for i in range(len(pts) - 1):
                x0, y0, x1, y1 = pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]
                sl = math.hypot(x1 - x0, y1 - y0)
                if sl >= 0.2:
                    segs.append((x0, y0, x1, y1, sw, cum, cum + sl))
                    cum += sl
        total_len = max(cum, 1.0)

        base_frame = bg.copy()
        _alpha_blit(base_frame, ui_pack["header"], 0, 0)
        full_colored = (col_bgr * col_alpha[:, :, None] + base_frame.astype(np.float32) * (1.0 - col_alpha[:, :, None])).astype(np.uint8)

        rng = np.random.default_rng(5000 + sid)
        art_ys, art_xs = np.where(col_alpha > 0.45)
        ambient_stars = []
        if len(art_xs) > 80:
            for k, idx in enumerate(rng.choice(len(art_xs), size=min(48, len(art_xs)), replace=False)):
                sx, sy = int(art_xs[idx]), int(art_ys[idx])
                if 115 <= sy <= H - 155 and 95 <= sx <= W - 95:
                    ambient_stars.append({
                        "x": sx, "y": sy, "col": k % n_colors,
                        "size": int(rng.choice([0, 0, 1, 1, 2])),
                        "phase": float(rng.uniform(0, 2 * math.pi)), "freq": float(rng.uniform(2.6, 5.2)),
                    })

        n_frames = max(1, int(round(scene_dur * FPS)))
        draw_start, draw_end = 0.15, max(1.5, speech_dur * 0.90)
        sweep_end = draw_end + 1.0
        wipe_start = max(sweep_end + 0.1, scene_dur - 0.35)

        proc = subprocess.Popen([
            "ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(padded_audio),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2", "-shortest", str(out_mp4),
        ], stdin=subprocess.PIPE)

        canvas = base_frame.copy()
        reveal_mask = np.zeros((H, W), dtype=np.uint8)
        seg_idx, finished = 0, False
        smooth_hx, smooth_hy = W * 0.35, H * 0.35
        tip_ox, tip_oy = hand_tip
        particles = []

        def reveal_line(x0, y0, x1, y1, brush):
            ix0, iy0, ix1, iy1 = int(x0), int(y0), int(x1), int(y1)
            pad = brush + 4
            rx1, ry1 = max(0, min(ix0, ix1) - pad), max(0, min(iy0, iy1) - pad)
            rx2, ry2 = min(W, max(ix0, ix1) + pad), min(H, max(iy0, iy1) + pad)
            if rx1 >= rx2 or ry1 >= ry2:
                return
            roi_m = reveal_mask[ry1:ry2, rx1:rx2]
            cv2.line(roi_m, (ix0 - rx1, iy0 - ry1), (ix1 - rx1, iy1 - ry1), 255, brush, cv2.LINE_AA)
            m = roi_m > 0
            canvas[ry1:ry2, rx1:rx2][m] = full_colored[ry1:ry2, rx1:rx2][m]

        for f in range(n_frames):
            t = f / FPS
            drawing = draw_start <= t <= draw_end
            prog = 0.0 if t < draw_start else (1.0 if t > draw_end else (t - draw_start) / (draw_end - draw_start))
            tlen = prog * total_len
            active_pt = None

            while seg_idx < len(segs) and segs[seg_idx][6] <= tlen:
                x0, y0, x1, y1, sw, c0, c1 = segs[seg_idx]
                reveal_line(x0, y0, x1, y1, max(28, int(sw * 6.0)))
                active_pt = (x1, y1)
                seg_idx += 1
            if seg_idx < len(segs) and drawing:
                x0, y0, x1, y1, sw, c0, c1 = segs[seg_idx]
                frac = max(0.0, min(1.0, (tlen - c0) / max(c1 - c0, 1e-4)))
                px, py = x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac
                reveal_line(x0, y0, px, py, max(28, int(sw * 6.0)))
                active_pt = (px, py)

            if prog >= 1.0 and not finished:
                bt = min(1.0, (t - draw_end) / 0.35)
                if bt >= 0.99:
                    canvas[:] = full_colored
                    reveal_mask[:] = 255
                    finished = True
                else:
                    cv2.addWeighted(full_colored, bt, canvas, 1.0 - bt, 0, dst=canvas)

            frame = canvas.copy()

            # Diagonal golden shimmer light-sweep
            if draw_end <= t <= sweep_end:
                sp = (t - draw_end) / (sweep_end - draw_end)
                bcx = int(-260 + (W + 520) * sp)
                pts = np.array([[bcx - 90, 102], [bcx + 90, 102], [bcx - 210, H - 140], [bcx - 390, H - 140]], dtype=np.int32)
                sheen = np.zeros_like(frame)
                cv2.fillConvexPoly(sheen, pts, (28, 48, 62))
                cv2.add(frame, sheen, dst=frame)
                for _ in range(3):
                    gy = int(rng.uniform(160, H - 200))
                    gx = int(bcx - (gy - 102) * 0.32 + rng.uniform(-55, 55))
                    if 80 < gx < W - 80:
                        particles.append({"x": float(gx), "y": float(gy), "vx": float(rng.uniform(-1.5, 2.5)), "vy": float(rng.uniform(-2.2, 1.2)), "age": 0, "life": int(rng.integers(14, 24)), "col": int(rng.integers(0, n_colors)), "size": int(rng.choice([0, 1, 2]))})

            # Ambient twinkling stars on revealed regions
            for st in ambient_stars:
                if finished or reveal_mask[st["y"], st["x"]] > 0:
                    pulse = (0.5 + 0.5 * math.sin(t * st["freq"] + st["phase"])) ** 3
                    if pulse > 0.12:
                        _add_star(frame, star_sprites[(st["col"], st["size"])], st["x"], st["y"], pulse)

            # Live glitter dust from pen tip
            if drawing and active_pt is not None:
                for _ in range(2):
                    particles.append({"x": float(active_pt[0] + rng.uniform(-12, 12)), "y": float(active_pt[1] + rng.uniform(-12, 12)), "vx": float(rng.uniform(-2.4, 2.4)), "vy": float(rng.uniform(-2.8, 1.2)), "age": 0, "life": int(rng.integers(12, 22)), "col": int(rng.integers(0, n_colors)), "size": int(rng.choice([0, 0, 1]))})
            alive = []
            for p in particles:
                p["x"] += p["vx"]; p["y"] += p["vy"]; p["vy"] += 0.08; p["age"] += 1
                if p["age"] < p["life"]:
                    _add_star(frame, star_sprites[(p["col"], p["size"])], int(p["x"]), int(p["y"]), (1.0 - p["age"] / p["life"]) * (0.65 + 0.35 * math.sin(p["age"] * 1.4)))
                    alive.append(p)
            particles = alive

            # Rainbow-gold progress bar
            pw = int((W - 140) * min(1.0, t / max(scene_dur, 0.1)))
            cv2.line(frame, (70, H - 14), (W - 70, H - 14), (235, 228, 240), 5)
            if pw > 0:
                frame[H - 16:H - 11, 70:70 + pw] = prog_strip[:, :pw]
                _add_star(frame, star_sprites[(0, 0)], 70 + pw, H - 14, 0.85)

            # Whiteboard Marker Hand
            if hand_rgba is not None:
                if drawing and active_pt is not None:
                    smooth_hx = smooth_hx * 0.38 + (active_pt[0] + 2.5 * math.sin(f * 0.9)) * 0.62
                    smooth_hy = smooth_hy * 0.38 + (active_pt[1] + 2.0 * math.cos(f * 1.1)) * 0.62
                    _alpha_blit(frame, hand_rgba, int(smooth_hx - tip_ox), int(smooth_hy - tip_oy))
                elif draw_end < t < draw_end + 0.45:
                    ep = (t - draw_end) / 0.45
                    _alpha_blit(frame, hand_rgba, int(smooth_hx + (W + 200 - smooth_hx) * ep * ep - tip_ox), int(smooth_hy + (H + 200 - smooth_hy) * ep * ep - tip_oy), max(0.0, 1.0 - ep))

            # Synced Hindi captions
            for cap in ui_pack["captions"]:
                if cap["start"] <= t <= cap["end"] + 0.15:
                    _alpha_blit(frame, cap["rgba"], 0, H - 134)
                    break

            # Glittering golden curtain wipe between scenes
            if sid < total_scenes and t >= wipe_start:
                wp = min(1.0, (t - wipe_start) / max(scene_dur - wipe_start, 0.05))
                wx = int(W * (wp * wp * (3 - 2 * wp)))
                if wx > 0:
                    frame[99:H - 20, :wx] = bg[99:H - 20, :wx]
                    if wx < W - 8:
                        cv2.line(frame, (wx, 99), (wx, H - 20), (70, 215, 255), 5)
                        for gy in range(140, H - 150, 95):
                            _add_star(frame, star_sprites[(gy // 95 % n_colors, 1)], wx + int(12 * math.sin(gy + f)), gy, 0.95)

            assert proc.stdin is not None
            proc.stdin.write(frame.tobytes())

        assert proc.stdin is not None
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg failed while rendering whiteboard scene {sid:02d}")
        print(f"  Rendered Glitter Scene {sid:02d}/{total_scenes:02d} ({scene_dur:.2f}s)", flush=True)

    def render_thumbnail(self, topic: AuthenticStoryTopic, hero_color_png: Path, out_thumb: Path, work_dir: Path) -> Path:
        """Render a high-CTR Viral 1280x720 Glittering Colorful Hindi YouTube Thumbnail with channel logo."""
        # Auto-crop hero artwork tightly to its visible subject so the character fills the thumbnail BIG on mobile!
        hero_img = cv2.imread(str(hero_color_png), cv2.IMREAD_UNCHANGED)
        if hero_img is not None and hero_img.ndim == 3 and hero_img.shape[2] == 4:
            ys, xs = np.where(hero_img[:, :, 3] > 60)
            if len(xs) > 50:
                pad_x = max(16, int((xs.max() - xs.min()) * 0.06))
                pad_y = max(16, int((ys.max() - ys.min()) * 0.06))
                x1, y1 = max(0, int(xs.min()) - pad_x), max(0, int(ys.min()) - pad_y)
                x2, y2 = min(hero_img.shape[1], int(xs.max()) + pad_x), min(hero_img.shape[0], int(ys.max()) + pad_y)
                cropped = hero_img[y1:y2, x1:x2]
                ok, buf = cv2.imencode(".png", cropped)
                hero_bytes = buf.tobytes() if ok else hero_color_png.read_bytes()
            else:
                hero_bytes = hero_color_png.read_bytes()
        else:
            hero_bytes = hero_color_png.read_bytes()
        hero_b64 = "data:image/png;base64," + base64.b64encode(hero_bytes).decode("ascii")
        viral_hook = get_viral_hook(topic)
        logo_tag = ""
        if self.config.logo_path.exists():
            lb64 = "data:image/png;base64," + base64.b64encode(self.config.logo_path.read_bytes()).decode("ascii")
            logo_tag = f'<img class="logo" src="{lb64}" />'

        html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; width: 1280px; height: 720px; overflow: hidden;
  font-family: 'Noto Sans Devanagari', 'Nirmala UI', 'Mangal', sans-serif;
  background: radial-gradient(circle at 72% 48%, #FFF59D 0%, #FF6D00 32%, #AD1457 68%, #1A0538 100%); }}
.frame {{ position: relative; width: 1280px; height: 720px; border: 12px solid #FFD740; }}
.burst {{ position: absolute; right: -40px; top: -40px; width: 820px; height: 800px;
  background: repeating-conic-gradient(from 0deg, rgba(255,255,255,0.22) 0deg 10deg, transparent 10deg 20deg);
  border-radius: 50%; }}
.hero-card {{ position: absolute; right: 24px; top: 34px; width: 675px; height: 628px;
  background: radial-gradient(circle, #FFFFFF 58%, #FFF8E1 100%); border-radius: 34px;
  border: 7px solid #FFD740; box-shadow: 0 0 42px rgba(255,215,64,0.85), 0 18px 45px rgba(0,0,0,0.55); overflow: hidden;
  display: flex; align-items: center; justify-content: center; }}
.hero-card img {{ width: 108%; height: 108%; object-fit: contain; }}
.left-box {{ position: absolute; left: 32px; top: 34px; width: 540px; display: flex; flex-direction: column; gap: 18px; }}
.tag {{ display: inline-block; width: fit-content; background: linear-gradient(135deg, #FF1744, #FF9100);
  color: #FFF; font-size: 27px; font-weight: 900; padding: 10px 24px; border-radius: 999px;
  border: 3px solid #FFF59D; box-shadow: 0 6px 20px rgba(0,0,0,0.45); }}
.hook {{ font-size: 70px; font-weight: 900; line-height: 1.12; color: #FFEE58;
  -webkit-text-stroke: 2.5px #1A0538;
  text-shadow: 0 6px 0 #1A0538, 0 0 28px rgba(255,215,0,0.7), 0 12px 26px rgba(0,0,0,0.85); }}
.title-bar {{ background: linear-gradient(135deg, rgba(22,6,48,0.95), rgba(74,10,64,0.95)); color: #FFFFFF;
  font-size: 32px; font-weight: 800; padding: 14px 22px; border-radius: 18px; border: 3.5px solid #FFD740;
  box-shadow: 0 8px 24px rgba(0,0,0,0.5); }}
.bottom-strip {{ position: absolute; left: 32px; bottom: 26px; display: flex; align-items: center; gap: 16px; }}
.logo {{ width: 106px; height: 106px; border-radius: 22px; border: 4px solid #FFD740; background: #FFF; object-fit: contain;
  box-shadow: 0 8px 22px rgba(0,0,0,0.5); }}
.pill {{ background: linear-gradient(135deg, #00E5FF, #00B0FF); color: #0A0E24; font-size: 22px; font-weight: 900;
  padding: 10px 20px; border-radius: 14px; border: 3px solid #FFFFFF; box-shadow: 0 6px 18px rgba(0,0,0,0.45); }}
.star {{ position: absolute; color: #FFF59D; font-size: 52px; text-shadow: 0 0 18px #FFF, 0 0 32px #FFD600; }}
</style></head><body><div class="frame">
  <div class="burst"></div>
  <div class="hero-card"><img src="{hero_b64}" /></div>
  <div class="left-box">
    <div class="tag">🔥 सच्ची कहानी • ज़रूर देखें</div>
    <div class="hook">{viral_hook}</div>
    <div class="title-bar">✦ {topic.title_hi}</div>
  </div>
  <div class="bottom-strip">{logo_tag}<div class="pill">✨ COLORFUL WHITEBOARD</div></div>
  <div class="star" style="top:14px; left:545px;">✦</div>
  <div class="star" style="bottom:26px; right:34px; font-size:66px;">✦</div>
  <div class="star" style="top:36px; right:38px; color:#00E5FF;">✦</div>
  <div class="star" style="bottom:155px; left:495px; color:#FF80AB; font-size:44px;">✦</div>
  <div class="star" style="top:280px; right:670px; color:#FFD740; font-size:42px;">✦</div>
</div></body></html>"""
        out_thumb.parent.mkdir(parents=True, exist_ok=True)
        _screenshot_html(html, 1280, 720, work_dir / "thumb.html", out_thumb)
        return out_thumb
