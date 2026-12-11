"""Animated Learn-to-Draw & Fill-Color video + thumbnail renderer via Headless Chrome Canvas & FFmpeg."""

from __future__ import annotations

import base64
import http.server
import json
import math
import os
import shutil
import socketserver
import struct
import subprocess
import tempfile
import threading
import wave
from dataclasses import asdict
from pathlib import Path
from typing import Any

from config import Config
from src.drawing_generator import DrawingPackage, DrawingStep
from src.voice_generator import SceneAudio


def find_browser_executable() -> Path | None:
    """Locate Chrome or Microsoft Edge (Windows & Linux CI compatible)."""
    candidates = [
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path("/usr/bin/google-chrome"),
        Path("/usr/bin/chromium"),
        Path("/usr/bin/chromium-browser"),
    ]
    for p in candidates:
        if p.exists():
            return p
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def _build_browser_flags(prof_dir: str) -> list[str]:
    flags = [
        "--headless=new",
        "--no-first-run",
        "--disable-gpu-sandbox",
        "--disable-dev-shm-usage",
        f"--user-data-dir={prof_dir}",
    ]
    if os.name != "nt":
        flags.append("--no-sandbox")
    return flags


def _build_step_sfx_wav(
    steps: list[DrawingStep],
    audios: list[SceneAudio],
    out_wav: Path,
) -> Path:
    """Synthesize gentle kid-friendly pop/chime SFX synced to drawing, coloring, quiz & finale."""
    sample_rate = 22050
    total_dur = sum(a.duration_seconds for a in audios) + 1.0
    n_samples = int(total_dur * sample_rate)
    buf = [0.0] * n_samples

    def add_tone(start_t: float, freq: float, dur: float, amp: float = 0.14) -> None:
        s0 = max(0, int(start_t * sample_rate))
        s1 = min(n_samples, int((start_t + dur) * sample_rate))
        for i in range(s0, s1):
            lt = (i - s0) / sample_rate
            env = math.exp(-7.0 * lt)
            buf[i] += amp * math.sin(2.0 * math.pi * freq * lt) * env

    cursor = 0.0
    audio_map = {a.scene_number: a for a in audios}
    for step in steps:
        dur = audio_map[step.step_number].duration_seconds
        if step.phase == "draw" and step.strokes:
            add_tone(cursor + 0.08, 660.0, 0.12, amp=0.06)
            add_tone(cursor + dur * 0.85, 880.0, 0.18, amp=0.08)
        elif step.phase == "color" and step.regions:
            n_reg = len(step.regions)
            active_dur = dur * (1.0 - step.pause_ratio)
            for idx in range(n_reg):
                fin_t = cursor + ((idx + 0.9) / max(1, n_reg)) * active_dur
                add_tone(fin_t, 523.25 + idx * 110.0, 0.22, amp=0.12)
                add_tone(fin_t + 0.06, 783.99 + idx * 110.0, 0.26, amp=0.10)
        elif step.phase == "quiz":
            add_tone(cursor + 0.10, 587.33, 0.16, amp=0.10)
            add_tone(cursor + dur * 0.55, 880.0, 0.22, amp=0.12)
        elif step.phase == "outro":
            for idx, freq in enumerate((523.25, 659.25, 783.99, 1046.50, 1318.51)):
                add_tone(cursor + 0.12 + idx * 0.11, freq, 0.45, amp=0.14)
        cursor += dur

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for val in buf:
            clamped = max(-32767, min(32767, int(max(-0.8, min(0.8, val)) * 32767)))
            frames.extend(struct.pack("<h", clamped))
        wf.writeframes(bytes(frames))
    return out_wav


_RENDER_HTML_TEMPLATE = """<!doctype html>
<html>
<head><meta charset="utf-8"></head>
<body style="margin:0;background:#000;">
<canvas id="c"></canvas>
<svg id="helper" xmlns="http://www.w3.org/2000/svg" style="position:absolute;left:-9999px;top:-9999px;width:800px;height:600px;"></svg>
<script>
const JOB = __JOB_JSON__;
const W = JOB.width;
const H = JOB.height;
const FPS = JOB.fps;
const IS_SHORTS = H > W;
const IS_HI = JOB.lang === 'hi';
const FONT_STACK = '"Nirmala UI", "Noto Sans Devanagari", "Noto Sans", "Segoe UI", sans-serif';

const canvas = document.getElementById('c');
canvas.width = W;
canvas.height = H;
const ctx = canvas.getContext('2d');
const svgHelper = document.getElementById('helper');
const SVG_NS = 'http://www.w3.org/2000/svg';

function createSvgPath(d) {
  const el = document.createElementNS(SVG_NS, 'path');
  el.setAttribute('d', d);
  svgHelper.appendChild(el);
  const totalLen = Math.max(1, el.getTotalLength());
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  const samples = 48;
  for (let i = 0; i <= samples; i++) {
    const pt = el.getPointAtLength((i / samples) * totalLen);
    if (pt.x < minX) minX = pt.x;
    if (pt.y < minY) minY = pt.y;
    if (pt.x > maxX) maxX = pt.x;
    if (pt.y > maxY) maxY = pt.y;
  }
  return {
    el,
    p2d: new Path2D(d),
    totalLen,
    bbox: { minX, minY, maxX, maxY, w: Math.max(1, maxX - minX), h: Math.max(1, maxY - minY) }
  };
}

for (const step of JOB.steps) {
  for (const st of step.strokes) st._geo = createSvgPath(st.path_d);
  for (const rg of step.regions) rg._geo = createSvgPath(rg.path_d);
}

const PAD = IS_SHORTS
  ? { x: 46, y: 165, w: W - 92, h: H - 560 }
  : { x: 84, y: 114, w: W - 168, h: 720 };

const SCALE = Math.min((PAD.w - 60) / 800, (PAD.h - 40) / 600);
const OFF_X = PAD.x + (PAD.w - 800 * SCALE) / 2;
const OFF_Y = PAD.y + (PAD.h - 600 * SCALE) / 2;

function toCanvasXY(vx, vy) {
  return { x: OFF_X + vx * SCALE, y: OFF_Y + vy * SCALE };
}

// Pre-render static desk + spiral sketchbook onto offscreen cache for fast frame rendering
const bgCache = document.createElement('canvas');
bgCache.width = W;
bgCache.height = H;
(function buildStaticBackground() {
  const bctx = bgCache.getContext('2d');
  const bg = bctx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, '#E0F2FE');
  bg.addColorStop(0.65, '#FEF9C3');
  bg.addColorStop(1, '#FDE68A');
  bctx.fillStyle = bg;
  bctx.fillRect(0, 0, W, H);

  bctx.fillStyle = 'rgba(255, 255, 255, 0.45)';
  const gap = 90;
  for (let gx = 40; gx < W; gx += gap) {
    for (let gy = 40; gy < H; gy += gap) {
      bctx.beginPath();
      bctx.arc(gx + ((gy / gap) % 2) * 45, gy, 10, 0, Math.PI * 2);
      bctx.fill();
    }
  }

  bctx.save();
  bctx.shadowColor = 'rgba(15, 23, 42, 0.16)';
  bctx.shadowBlur = 32;
  bctx.shadowOffsetY = 12;
  bctx.fillStyle = '#FFFDF8';
  bctx.beginPath();
  bctx.roundRect(PAD.x, PAD.y, PAD.w, PAD.h, 30);
  bctx.fill();
  bctx.restore();

  bctx.save();
  bctx.beginPath();
  bctx.roundRect(PAD.x, PAD.y, PAD.w, PAD.h, 30);
  bctx.clip();
  bctx.strokeStyle = 'rgba(148, 163, 184, 0.12)';
  bctx.lineWidth = 1.5;
  for (let x = PAD.x + 48; x < PAD.x + PAD.w; x += 48) {
    bctx.beginPath(); bctx.moveTo(x, PAD.y); bctx.lineTo(x, PAD.y + PAD.h); bctx.stroke();
  }
  for (let y = PAD.y + 48; y < PAD.y + PAD.h; y += 48) {
    bctx.beginPath(); bctx.moveTo(PAD.x, y); bctx.lineTo(PAD.x + PAD.w, y); bctx.stroke();
  }
  bctx.restore();

  bctx.strokeStyle = '#E2E8F0';
  bctx.lineWidth = 4;
  bctx.beginPath();
  bctx.roundRect(PAD.x, PAD.y, PAD.w, PAD.h, 30);
  bctx.stroke();

  const ringCount = IS_SHORTS ? 11 : 17;
  for (let i = 0; i < ringCount; i++) {
    const rx = PAD.x + 65 + i * ((PAD.w - 130) / (ringCount - 1));
    bctx.fillStyle = '#CBD5E1';
    bctx.beginPath();
    bctx.arc(rx, PAD.y + 20, 9, 0, Math.PI * 2);
    bctx.fill();
    bctx.strokeStyle = '#475569';
    bctx.lineWidth = 5;
    bctx.lineCap = 'round';
    bctx.beginPath();
    bctx.arc(rx, PAD.y + 2, 18, Math.PI * 1.15, Math.PI * 1.85);
    bctx.stroke();
  }
})();

function drawTopBar(step) {
  const barY = IS_SHORTS ? 34 : 24;
  const maxLeftW = W - 260;

  const chSubj = step.phase === 'quiz' || step.phase === 'outro'
    ? (IS_HI ? 'मेगा कलर क्विज़' : 'Color Quiz Time')
    : (IS_HI ? (step.chapter_title_hi || JOB.subject_hi) : (step.chapter_title_en || JOB.subject_en));
  const titleTxt = (IS_HI ? '✏️ आओ सीखें: ' : '✏️ Draw & Color: ') + chSubj;

  ctx.save();
  ctx.font = `800 ${IS_SHORTS ? 32 : 34}px ${FONT_STACK}`;
  const tw = Math.min(maxLeftW - 40, ctx.measureText(titleTxt).width + 64);
  ctx.shadowColor = 'rgba(0,0,0,0.12)';
  ctx.shadowBlur = 12;
  ctx.shadowOffsetY = 4;
  ctx.fillStyle = '#FFFFFF';
  ctx.beginPath();
  ctx.roundRect(42, barY, tw, 68, 34);
  ctx.fill();
  ctx.restore();

  ctx.strokeStyle = '#F59E0B';
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.roundRect(42, barY, tw, 68, 34);
  ctx.stroke();

  ctx.font = `800 ${IS_SHORTS ? 32 : 34}px ${FONT_STACK}`;
  ctx.fillStyle = '#1E293B';
  ctx.textBaseline = 'middle';
  ctx.fillText(titleTxt, 74, barY + 35, tw - 64);

  const phaseX = 42 + tw + 18;
  if (phaseX + 240 < W - 180) {
    let badgeTxt = step.phase === 'color'
      ? (IS_HI ? '🎨 रंग भरो!' : '🎨 COLOR!')
      : step.phase === 'quiz'
      ? (IS_HI ? '🧠 क्विज़!' : '🧠 QUIZ!')
      : step.phase === 'outro'
      ? (IS_HI ? '🌟 तैयार!' : '🌟 DONE!')
      : (IS_HI ? '✏️ ड्राइंग' : '✏️ DRAW');
    let badgeBg = step.phase === 'color' ? '#EC4899'
      : step.phase === 'quiz' ? '#8B5CF6'
      : step.phase === 'outro' ? '#10B981' : '#3B82F6';
    ctx.save();
    ctx.font = `800 28px ${FONT_STACK}`;
    const bw = ctx.measureText(badgeTxt).width + 52;
    ctx.fillStyle = badgeBg;
    ctx.beginPath();
    ctx.roundRect(phaseX, barY + 6, bw, 56, 28);
    ctx.fill();
    ctx.fillStyle = '#FFFFFF';
    ctx.textBaseline = 'middle';
    ctx.fillText(badgeTxt, phaseX + 26, barY + 35);
    ctx.restore();
  }
}

function drawPaletteAndCaption(step, activeColorHex, usedColorsSet, pulsePhase) {
  const palY = PAD.y + PAD.h + (IS_SHORTS ? 34 : 22);
  const chKey = String(step.chapter_index || 1);
  const pal = (step.phase === 'quiz' || step.phase === 'outro')
    ? (JOB.palette || [])
    : ((JOB.chapter_palettes && JOB.chapter_palettes[chKey]) || JOB.palette || []);
  const maxItemW = IS_SHORTS ? 150 : 175;
  const itemW = pal.length > 0 ? Math.min(maxItemW, (W - 90) / pal.length) : maxItemW;
  const totalPalW = pal.length * itemW;
  const startX = (W - totalPalW) / 2 + itemW / 2;

  for (let i = 0; i < pal.length; i++) {
    const c = pal[i];
    const cx = startX + i * itemW;
    const cy = palY + 34;
    const isActive = activeColorHex && c.hex.toLowerCase() === activeColorHex.toLowerCase();
    const isUsed = usedColorsSet.has(c.hex.toLowerCase());
    const scale = isActive ? 1.24 + 0.06 * Math.sin(pulsePhase * 8) : 1.0;

    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(scale, scale);

    if (isActive) {
      ctx.shadowColor = c.hex;
      ctx.shadowBlur = 22;
    } else {
      ctx.shadowColor = 'rgba(0,0,0,0.14)';
      ctx.shadowBlur = 8;
      ctx.shadowOffsetY = 3;
    }

    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath();
    ctx.arc(0, 0, 30, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = c.hex;
    ctx.beginPath();
    ctx.arc(0, 0, 23, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = 'rgba(255,255,255,0.45)';
    ctx.beginPath();
    ctx.ellipse(-7, -8, 7, 4, -0.5, 0, Math.PI * 2);
    ctx.fill();

    if (isUsed && !isActive) {
      ctx.fillStyle = '#FFFFFF';
      ctx.font = 'bold 20px "Noto Sans", "Segoe UI", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('✓', 0, 1);
    }
    ctx.restore();

    const label = IS_HI ? `${c.name_hi} (${c.name_en})` : c.name_en;
    ctx.save();
    ctx.font = `${isActive ? '800' : '700'} ${IS_SHORTS ? 19 : 21}px ${FONT_STACK}`;
    ctx.fillStyle = isActive ? '#0F172A' : '#334155';
    ctx.textAlign = 'center';
    ctx.fillText(label, cx, cy + 52, itemW - 10);
    ctx.restore();
  }

  const capTxt = IS_HI ? step.step_label_hi : step.step_label_en;
  const capY = H - (IS_SHORTS ? 115 : 54);
  ctx.save();
  ctx.font = `800 ${IS_SHORTS ? 32 : 30}px ${FONT_STACK}`;
  const cw = Math.min(W - 80, ctx.measureText(capTxt).width + 80);
  ctx.shadowColor = 'rgba(15,23,42,0.18)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 4;
  ctx.fillStyle = '#0F172A';
  ctx.beginPath();
  ctx.roundRect((W - cw) / 2, capY - 28, cw, 56, 28);
  ctx.fill();
  ctx.fillStyle = '#FEF08A';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(capTxt, W / 2, capY, cw - 40);
  ctx.restore();
}

function drawToolHand(cx, cy, mode, toolColor, angleRad) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angleRad || -0.35);

  ctx.shadowColor = 'rgba(15, 23, 42, 0.25)';
  ctx.shadowBlur = 14;
  ctx.shadowOffsetY = 8;

  if (mode === 'draw') {
    ctx.rotate(-Math.PI / 4);
    ctx.fillStyle = '#1E293B';
    ctx.beginPath();
    ctx.moveTo(0, 0); ctx.lineTo(22, -9); ctx.lineTo(22, 9); ctx.closePath();
    ctx.fill();

    ctx.fillStyle = '#E2E8F0';
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.roundRect(21, -11, 14, 22, 3); ctx.fill(); ctx.stroke();

    ctx.fillStyle = '#3B82F6';
    ctx.strokeStyle = '#1E293B';
    ctx.lineWidth = 3.5;
    ctx.beginPath(); ctx.roundRect(35, -14, 122, 28, 10); ctx.fill(); ctx.stroke();

    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(54, -8, 62, 7);

    ctx.fillStyle = '#FDBA74';
    ctx.strokeStyle = '#9A3412';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(68, -22, 48, 38, 16); ctx.fill(); ctx.stroke();
  } else {
    ctx.rotate(-Math.PI / 4);
    ctx.fillStyle = toolColor || '#EF4444';
    ctx.strokeStyle = '#1E293B';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.quadraticCurveTo(10, -14, 26, -11);
    ctx.lineTo(26, 11);
    ctx.quadraticCurveTo(10, 14, 0, 0);
    ctx.closePath();
    ctx.fill(); ctx.stroke();

    ctx.fillStyle = '#CBD5E1';
    ctx.strokeStyle = '#334155';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(25, -11, 24, 22, 4); ctx.fill(); ctx.stroke();

    ctx.fillStyle = '#D97706';
    ctx.beginPath(); ctx.roundRect(49, -10, 118, 20, 9); ctx.fill(); ctx.stroke();

    ctx.fillStyle = toolColor || '#EF4444';
    ctx.fillRect(68, -10, 24, 20);

    ctx.fillStyle = '#FDBA74';
    ctx.strokeStyle = '#9A3412';
    ctx.lineWidth = 3;
    ctx.beginPath(); ctx.roundRect(72, -21, 48, 38, 16); ctx.fill(); ctx.stroke();
  }
  ctx.restore();
}

function fillRegionClean(rg, alpha = 1.0) {
  ctx.save();
  ctx.globalAlpha = alpha;
  const b = rg._geo.bbox;
  const grad = ctx.createLinearGradient(b.minX, b.minY, b.maxX, b.maxY);
  grad.addColorStop(0, rg.highlight_color || rg.fill_color);
  grad.addColorStop(0.35, rg.fill_color);
  grad.addColorStop(1, rg.fill_color);
  ctx.fillStyle = grad;
  ctx.fill(rg._geo.p2d);
  ctx.restore();
}

function drawRegionSweep(rg, u) {
  const b = rg._geo.bbox;
  const pad = 18;
  const x0 = b.minX - pad;
  const y0 = b.minY - pad;
  const bw = b.w + pad * 2;
  const bh = b.h + pad * 2;
  const passes = 7;
  const totalPts = [];
  for (let i = 0; i <= passes; i++) {
    const frac = i / passes;
    if (i % 2 === 0) {
      totalPts.push({ x: x0, y: y0 + frac * bh });
      totalPts.push({ x: x0 + bw, y: y0 + Math.min(1, frac + 0.08) * bh });
    } else {
      totalPts.push({ x: x0 + bw, y: y0 + frac * bh });
      totalPts.push({ x: x0, y: y0 + Math.min(1, frac + 0.08) * bh });
    }
  }

  const sweepFrac = Math.min(1.0, u / 0.78);
  const segFloat = sweepFrac * (totalPts.length - 1);
  const segIdx = Math.min(totalPts.length - 2, Math.floor(segFloat));
  const segT = segFloat - segIdx;
  const curPt = {
    x: totalPts[segIdx].x + (totalPts[segIdx + 1].x - totalPts[segIdx].x) * segT,
    y: totalPts[segIdx].y + (totalPts[segIdx + 1].y - totalPts[segIdx].y) * segT,
  };

  ctx.save();
  ctx.clip(rg._geo.p2d);
  if (u > 0.65) fillRegionClean(rg, Math.min(1.0, (u - 0.65) / 0.30));

  ctx.strokeStyle = rg.fill_color;
  ctx.lineWidth = Math.max(24, Math.min(58, Math.max(bw, bh) * 0.24));
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(totalPts[0].x, totalPts[0].y);
  for (let k = 1; k <= segIdx; k++) ctx.lineTo(totalPts[k].x, totalPts[k].y);
  ctx.lineTo(curPt.x, curPt.y);
  ctx.stroke();

  ctx.strokeStyle = rg.highlight_color || rg.fill_color;
  ctx.globalAlpha = 0.32;
  ctx.lineWidth *= 0.45;
  ctx.stroke();
  ctx.restore();
  return curPt;
}

function drawSparkles(cx, cy, t, color) {
  ctx.save();
  for (let i = 0; i < 8; i++) {
    const ang = (i / 8) * Math.PI * 2 + t * 2.5;
    const dist = 20 + t * 85;
    const sx = cx + Math.cos(ang) * dist;
    const sy = cy + Math.sin(ang) * dist;
    const r = Math.max(2, (1 - t) * 11);
    ctx.fillStyle = i % 2 === 0 ? color : '#FACC15';
    ctx.globalAlpha = Math.max(0, 1 - t);
    ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore();
}

function drawConfettiAndStars(t) {
  const colors = ['#EF4444', '#FACC15', '#38BDF8', '#22C55E', '#EC4899', '#A855F7'];
  ctx.save();
  for (let i = 0; i < 28; i++) {
    const x = PAD.x + 50 + ((i * 137) % (PAD.w - 100)) + Math.sin(t * 4 + i) * 24;
    const baseY = PAD.y + 40 + ((i * 97 + t * 180) % (PAD.h - 80));
    const sz = 10 + (i % 4) * 4;
    ctx.fillStyle = colors[i % colors.length];
    ctx.translate(x, baseY);
    ctx.rotate(t * 3 + i);
    if (i % 2 === 0) ctx.fillRect(-sz / 2, -sz / 3, sz, sz * 0.66);
    else { ctx.beginPath(); ctx.arc(0, 0, sz * 0.45, 0, Math.PI * 2); ctx.fill(); }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
  }
  ctx.restore();
}

function renderGalleryShowcase(highlightChapter, globalT) {
  const chIds = Object.keys(JOB.chapter_subjects || {}).map(Number).sort((a, b) => a - b);
  const n = chIds.length;
  const cols = n <= 1 ? 1 : n <= 4 ? 2 : n <= 6 ? 3 : 4;
  const rows = Math.max(1, Math.ceil(n / cols));
  const gapX = 18;
  const gapY = 16;
  const cellW = (PAD.w - 72 - gapX * (cols - 1)) / cols;
  const cellH = (PAD.h - 76 - gapY * (rows - 1)) / rows;

  for (let idx = 0; idx < n; idx++) {
    const ch = chIds[idx];
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    const boxX = PAD.x + 36 + col * (cellW + gapX);
    const boxY = PAD.y + 42 + row * (cellH + gapY);
    const isHi = highlightChapter === ch;
    const pulse = isHi ? 1.03 + 0.02 * Math.sin(globalT * 7) : 1.0;

    ctx.save();
    ctx.translate(boxX + cellW / 2, boxY + cellH / 2);
    ctx.scale(pulse, pulse);
    ctx.translate(-(cellW / 2), -(cellH / 2));

    ctx.shadowColor = isHi ? 'rgba(245, 158, 11, 0.55)' : 'rgba(15, 23, 42, 0.12)';
    ctx.shadowBlur = isHi ? 24 : 10;
    ctx.fillStyle = '#FFFFFF';
    ctx.beginPath(); ctx.roundRect(0, 0, cellW, cellH, 22); ctx.fill();

    ctx.strokeStyle = isHi ? '#F59E0B' : '#CBD5E1';
    ctx.lineWidth = isHi ? 6 : 2.5;
    ctx.stroke();

    const subScale = Math.min((cellW - 30) / 800, (cellH - 52) / 600);
    const sx = (cellW - 800 * subScale) / 2;
    const sy = (cellH - 42 - 600 * subScale) / 2;

    ctx.save();
    ctx.translate(sx, sy);
    ctx.scale(subScale, subScale);
    for (const s of JOB.steps) {
      if ((s.chapter_index || 1) !== ch) continue;
      for (const rg of s.regions) fillRegionClean(rg, 1.0);
    }
    for (const s of JOB.steps) {
      if ((s.chapter_index || 1) !== ch) continue;
      for (const st of s.strokes) {
        ctx.strokeStyle = st.color || '#1E293B';
        ctx.lineWidth = (st.stroke_width || 8) + 2;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        if (st.fill_on_draw) { ctx.fillStyle = st.fill_on_draw; ctx.fill(st._geo.p2d); }
        ctx.stroke(st._geo.p2d);
      }
    }
    ctx.restore();

    const subj = JOB.chapter_subjects[String(ch)] || {};
    const lbl = `${ch}. ${IS_HI ? (subj.hi || '') : (subj.en || '')}`;
    ctx.font = `800 22px ${FONT_STACK}`;
    ctx.fillStyle = isHi ? '#B45309' : '#334155';
    ctx.textAlign = 'center';
    ctx.fillText(lbl, cellW / 2, cellH - 16, cellW - 24);
    ctx.restore();
  }
}

function renderFrame(stepIdx, stepT, globalT) {
  const step = JOB.steps[stepIdx];
  const curChapter = step.chapter_index || 1;
  ctx.drawImage(bgCache, 0, 0);

  const chapterCount = Object.keys(JOB.chapter_subjects || {}).length;
  const isGalleryMode = (step.phase === 'quiz' || (step.phase === 'outro' && chapterCount > 1));

  const doneStrokes = [];
  const doneRegions = [];
  const usedColors = new Set();
  for (let i = 0; i < stepIdx; i++) {
    const prev = JOB.steps[i];
    if ((prev.chapter_index || 1) !== curChapter) continue;
    for (const s of prev.strokes) doneStrokes.push(s);
    for (const r of prev.regions) {
      doneRegions.push(r);
      usedColors.add(r.fill_color.toLowerCase());
    }
  }

  let activeColorHex = null;
  if (step.phase === 'color' && step.regions.length > 0) {
    activeColorHex = step.regions[0].fill_color;
  }

  let toolPos = null;
  let toolMode = null;
  let toolColor = '#EF4444';
  let toolAngle = -0.3;

  if (isGalleryMode) {
    renderGalleryShowcase(step.quiz_highlight_chapter || 0, globalT);
    if (step.phase === 'quiz') {
      const chPal = (JOB.chapter_palettes && JOB.chapter_palettes[String(curChapter)]) || [];
      for (const c of chPal) usedColors.add(c.hex.toLowerCase());
      if (chPal.length > 0) activeColorHex = chPal[0].hex;
    } else {
      for (const c of (JOB.palette || [])) usedColors.add(c.hex.toLowerCase());
    }
  } else {
    ctx.save();
    ctx.translate(OFF_X, OFF_Y);
    ctx.scale(SCALE, SCALE);

    for (const rg of doneRegions) fillRegionClean(rg, 1.0);

    if (step.phase === 'color' && step.regions.length > 0) {
      const activeFrac = Math.min(1.0, stepT / (1.0 - step.pause_ratio));
      const nReg = step.regions.length;
      const fIdx = activeFrac * nReg;
      for (let i = 0; i < nReg; i++) {
        const rg = step.regions[i];
        if (fIdx >= i + 1) {
          fillRegionClean(rg, 1.0);
          usedColors.add(rg.fill_color.toLowerCase());
        } else if (fIdx > i) {
          const u = fIdx - i;
          activeColorHex = rg.fill_color;
          const pt = drawRegionSweep(rg, u);
          toolPos = toCanvasXY(pt.x, pt.y);
          toolMode = 'color';
          toolColor = rg.fill_color;
          toolAngle = -0.25 + Math.sin(u * 25) * 0.14;
          if (u > 0.78) {
            const b = rg._geo.bbox;
            drawSparkles(b.minX + b.w / 2, b.minY + b.h / 2, (u - 0.78) / 0.22, rg.fill_color);
          }
        }
      }
    }

    for (const st of doneStrokes) {
      ctx.strokeStyle = st.color || '#1E293B';
      ctx.lineWidth = st.stroke_width || 8.0;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      if (st.fill_on_draw) { ctx.fillStyle = st.fill_on_draw; ctx.fill(st._geo.p2d); }
      ctx.stroke(st._geo.p2d);
    }

    if (step.phase === 'draw' && step.strokes.length > 0) {
      const activeFrac = Math.min(1.0, stepT / (1.0 - step.pause_ratio));
      const totalArc = step.strokes.reduce((acc, s) => acc + s._geo.totalLen, 0);
      let targetArc = activeFrac * totalArc;

      for (const st of step.strokes) {
        const len = st._geo.totalLen;
        ctx.strokeStyle = st.color || '#1E293B';
        ctx.lineWidth = st.stroke_width || 8.0;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        if (targetArc >= len) {
          if (st.fill_on_draw) { ctx.fillStyle = st.fill_on_draw; ctx.fill(st._geo.p2d); }
          ctx.stroke(st._geo.p2d);
          targetArc -= len;
        } else if (targetArc > 0) {
          ctx.save();
          ctx.setLineDash([targetArc, len + 20]);
          ctx.stroke(st._geo.p2d);
          ctx.restore();
          const pt = st._geo.el.getPointAtLength(targetArc);
          toolPos = toCanvasXY(pt.x, pt.y);
          toolMode = 'draw';
          toolAngle = -0.32 + Math.sin(globalT * 18) * 0.05;
          ctx.fillStyle = '#3B82F6';
          ctx.beginPath(); ctx.arc(pt.x, pt.y, 7, 0, Math.PI * 2); ctx.fill();
          targetArc = 0;
        }
      }
    }
    ctx.restore();

    if (step.phase === 'intro') {
      const pulse = 1.0 + 0.04 * Math.sin(globalT * 5);
      ctx.save();
      ctx.translate(PAD.x + PAD.w / 2, PAD.y + PAD.h / 2);
      ctx.scale(pulse, pulse);
      ctx.font = `800 ${IS_SHORTS ? 50 : 60}px ${FONT_STACK}`;
      ctx.fillStyle = '#F59E0B';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const subj = IS_HI ? (step.chapter_title_hi || JOB.subject_hi) : (step.chapter_title_en || JOB.subject_en);
      ctx.fillText('🎨  ' + subj + '  ✏️', 0, -28);
      ctx.font = `700 ${IS_SHORTS ? 30 : 34}px ${FONT_STACK}`;
      ctx.fillStyle = '#475569';
      ctx.fillText(
        IS_HI ? step.step_label_hi : step.step_label_en,
        0, 46, PAD.w - 90
      );
      ctx.restore();
    }
  }

  if (step.phase === 'outro') drawConfettiAndStars(globalT);

  drawTopBar(step);
  drawPaletteAndCaption(step, activeColorHex, usedColors, globalT);

  if (toolPos && toolMode) drawToolHand(toolPos.x, toolPos.y, toolMode, toolColor, toolAngle);
}

async function runAllSteps() {
  let globalT = 0;
  for (let sIdx = 0; sIdx < JOB.steps.length; sIdx++) {
    const step = JOB.steps[sIdx];
    const totalFrames = Math.max(12, Math.round(step.duration * FPS));
    await fetch('/step_start?idx=' + sIdx + '&frames=' + totalFrames);
    for (let f = 0; f < totalFrames; f++) {
      const stepT = totalFrames > 1 ? f / (totalFrames - 1) : 1.0;
      renderFrame(sIdx, stepT, globalT);
      const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.96));
      await fetch('/frame', { method: 'POST', body: blob });
      globalT += 1.0 / FPS;
    }
    await fetch('/step_end?idx=' + sIdx);
  }
  await fetch('/done');
}

if (JOB.mode === 'thumbnail') {
  (async () => {
    try {
      const grad = ctx.createRadialGradient(W * 0.5, H * 0.5, 60, W * 0.5, H * 0.5, W * 0.75);
      grad.addColorStop(0, '#FEF08A');
      grad.addColorStop(0.55, '#FACC15');
      grad.addColorStop(1, '#FB923C');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, H);

      ctx.save();
      ctx.translate(W / 2, H / 2);
      ctx.fillStyle = 'rgba(255,255,255,0.22)';
      for (let i = 0; i < 16; i++) {
        ctx.rotate((Math.PI * 2) / 16);
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-45, -900); ctx.lineTo(45, -900); ctx.closePath(); ctx.fill();
      }
      ctx.restore();

      const heroChapter = 1;
      // Left Card: Black & White Outline of Hero Subject
      ctx.save();
      ctx.shadowColor = 'rgba(0,0,0,0.28)'; ctx.shadowBlur = 22; ctx.fillStyle = '#FFFFFF';
      ctx.beginPath(); ctx.roundRect(45, 165, 540, 445, 28); ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.translate(45 + 20, 165 + 38);
      ctx.scale(0.625, 0.625);
      for (const step of JOB.steps) {
        if ((step.chapter_index || 1) !== heroChapter) continue;
        for (const st of step.strokes) {
          ctx.strokeStyle = st.color || '#1E293B';
          ctx.lineWidth = (st.stroke_width || 8) + 2;
          ctx.lineCap = 'round'; ctx.lineJoin = 'round';
          if (st.fill_on_draw) { ctx.fillStyle = st.fill_on_draw; ctx.fill(st._geo.p2d); }
          ctx.stroke(st._geo.p2d);
        }
      }
      ctx.restore();

      // Right Card: Full Vibrant Color of Hero Subject
      ctx.save();
      ctx.shadowColor = 'rgba(0,0,0,0.28)'; ctx.shadowBlur = 22; ctx.fillStyle = '#FFFDF8';
      ctx.beginPath(); ctx.roundRect(695, 165, 540, 445, 28); ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.translate(695 + 20, 165 + 38);
      ctx.scale(0.625, 0.625);
      for (const step of JOB.steps) {
        if ((step.chapter_index || 1) !== heroChapter) continue;
        for (const rg of step.regions) fillRegionClean(rg, 1.0);
      }
      for (const step of JOB.steps) {
        if ((step.chapter_index || 1) !== heroChapter) continue;
        for (const st of step.strokes) {
          ctx.strokeStyle = st.color || '#1E293B';
          ctx.lineWidth = (st.stroke_width || 8) + 2;
          ctx.lineCap = 'round'; ctx.lineJoin = 'round';
          if (st.fill_on_draw) { ctx.fillStyle = st.fill_on_draw; ctx.fill(st._geo.p2d); }
          ctx.stroke(st._geo.p2d);
        }
      }
      ctx.restore();

      ctx.save();
      ctx.fillStyle = '#EF4444'; ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.arc(640, 388, 48, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#FFFFFF'; ctx.font = '900 48px "Noto Sans", "Segoe UI", sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('➜', 642, 390);
      ctx.restore();

      const chCount = Object.keys(JOB.chapter_subjects || {}).length;
      const headline = chCount > 1
        ? (IS_HI ? `${JOB.subject_hi} + ${chCount - 1} और ड्राइंग सीखें!` : `DRAW & COLOR ${chCount} CUTE PICTURES!`)
        : (IS_HI ? `${JOB.subject_hi} बनाना और रंग भरना सीखें!` : `DRAW & COLOR ${JOB.subject_en.toUpperCase()}!`);
      ctx.save();
      let hSize = 52;
      ctx.font = `900 ${hSize}px ${FONT_STACK}`;
      while (hSize > 32 && ctx.measureText(headline).width > 980) {
        hSize -= 2;
        ctx.font = `900 ${hSize}px ${FONT_STACK}`;
      }
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.lineWidth = 14; ctx.lineJoin = 'round'; ctx.strokeStyle = '#0F172A';
      ctx.strokeText(headline, 545, 84, 980);
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText(headline, 545, 84, 980);
      ctx.restore();

      const subBadge = IS_HI ? '✏️ आसान स्टेप्स + रंगों के नाम सीखें 🎨' : '✏️ STEP BY STEP DRAWING + COLORS 🎨';
      ctx.save();
      ctx.fillStyle = '#0F172A';
      ctx.beginPath(); ctx.roundRect(220, 635, 840, 62, 31); ctx.fill();
      ctx.fillStyle = '#FEF08A';
      ctx.font = `800 32px ${FONT_STACK}`;
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(subBadge, 640, 667);
      ctx.restore();

      if (JOB.logo_data_url) {
        const img = new Image();
        await new Promise(res => { img.onload = res; img.onerror = res; img.src = JOB.logo_data_url; });
        if (img.width > 0) ctx.drawImage(img, W - 185, 18, 165, 165);
      }

      const blob = await new Promise(r => canvas.toBlob(r, 'image/png'));
      await fetch('/frame', { method: 'POST', body: blob });
      await fetch('/done');
    } catch (err) {
      await fetch('/error', { method: 'POST', body: String(err && err.stack ? err.stack : err) });
    }
  })();
} else {
  runAllSteps().catch(async (err) => {
    await fetch('/error', { method: 'POST', body: String(err && err.stack ? err.stack : err) });
  });
}
</script>
</body>
</html>
"""


class DrawingRenderer:
    """Renders animated Learn-to-Draw & Fill-Color video segments and thumbnails."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def _serialize_job(
        self,
        pkg: DrawingPackage,
        audios: list[SceneAudio] | None,
        width: int,
        height: int,
        fps: int,
        mode: str = "video",
    ) -> dict[str, Any]:
        audio_map = {a.scene_number: a for a in audios} if audios else {}
        steps_payload = []
        for s in pkg.steps:
            dur = audio_map[s.step_number].duration_seconds if s.step_number in audio_map else 4.0
            steps_payload.append(
                {
                    "step_number": s.step_number,
                    "phase": s.phase,
                    "step_label_hi": s.step_label_hi,
                    "step_label_en": s.step_label_en,
                    "duration": dur,
                    "pause_ratio": s.pause_ratio,
                    "chapter_index": s.chapter_index,
                    "chapter_title_hi": s.chapter_title_hi,
                    "chapter_title_en": s.chapter_title_en,
                    "quiz_highlight_chapter": s.quiz_highlight_chapter,
                    "strokes": [asdict(st) for st in s.strokes],
                    "regions": [asdict(rg) for rg in s.regions],
                }
            )
        logo_data_url = ""
        if mode == "thumbnail" and self.config.logo_path.exists():
            b64 = base64.b64encode(self.config.logo_path.read_bytes()).decode("ascii")
            logo_data_url = f"data:image/png;base64,{b64}"

        return {
            "mode": mode,
            "width": width,
            "height": height,
            "fps": fps,
            "lang": self.config.story_language,
            "subject_en": pkg.subject_en,
            "subject_hi": pkg.subject_hi,
            "palette": pkg.palette,
            "chapter_palettes": {str(k): v for k, v in pkg.chapter_palettes.items()},
            "chapter_subjects": {str(k): v for k, v in pkg.chapter_subjects.items()},
            "steps": steps_payload,
            "logo_data_url": logo_data_url,
        }

    def render_segments(
        self,
        pkg: DrawingPackage,
        audios: list[SceneAudio],
        work_dir: Path,
        fps: int = 24,
    ) -> tuple[list[Path], Path]:
        """Render step-by-step animated MP4 segments + synced SFX WAV track."""
        browser = find_browser_executable()
        if browser is None:
            raise RuntimeError("Neither Google Chrome nor Microsoft Edge was found for Canvas rendering.")

        work_dir.mkdir(parents=True, exist_ok=True)
        w, h = self.config.video_resolution
        payload = self._serialize_job(pkg, audios, w, h, fps=fps, mode="video")
        html = _RENDER_HTML_TEMPLATE.replace("__JOB_JSON__", json.dumps(payload, ensure_ascii=False))

        audio_map = {a.scene_number: a for a in audios}
        seg_paths: list[Path] = [work_dir / f"seg_{s.step_number:02d}.mp4" for s in pkg.steps]

        state: dict[str, Any] = {
            "ff": None,
            "ff_log": None,
            "step_idx": -1,
            "err": None,
            "frames": 0,
        }
        done_evt = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                pass

            def _send_empty_ok(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:
                if self.path == "/":
                    body = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path.startswith("/step_start"):
                    qs = dict(part.split("=") for part in self.path.split("?", 1)[1].split("&"))
                    idx = int(qs["idx"])
                    step = pkg.steps[idx]
                    sa = audio_map[step.step_number]
                    seg_out = seg_paths[idx]
                    state["step_idx"] = idx
                    state["frames"] = 0
                    log_path = work_dir / f"ffmpeg_step_{idx + 1:02d}.log"
                    log_fp = log_path.open("wb")
                    state["ff_log"] = (log_fp, log_path)
                    print(
                        f"Rendering Draw & Color step {idx + 1}/{len(pkg.steps)}: {step.step_label_en}...",
                        flush=True,
                    )
                    state["ff"] = subprocess.Popen(
                        [
                            "ffmpeg",
                            "-y",
                            "-f",
                            "image2pipe",
                            "-vcodec",
                            "mjpeg",
                            "-framerate",
                            str(fps),
                            "-i",
                            "pipe:0",
                            "-i",
                            str(sa.audio_path),
                            "-t",
                            f"{sa.duration_seconds:.3f}",
                            "-vf",
                            f"scale={w}:{h},format=yuv420p",
                            "-c:v",
                            "libx264",
                            "-preset",
                            "veryfast",
                            "-pix_fmt",
                            "yuv420p",
                            "-c:a",
                            "aac",
                            "-b:a",
                            "192k",
                            "-shortest",
                            str(seg_out),
                        ],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL,
                        stderr=log_fp,
                    )
                    self._send_empty_ok()
                elif self.path.startswith("/step_end"):
                    ff = state.get("ff")
                    log_info = state.get("ff_log")
                    if ff is not None:
                        if ff.stdin:
                            ff.stdin.close()
                        rc = ff.wait(timeout=90)
                        if log_info is not None:
                            log_info[0].close()
                        if rc != 0:
                            err_txt = log_info[1].read_text(encoding="utf-8", errors="replace") if log_info else ""
                            state["err"] = f"FFmpeg step failed: {err_txt[-400:]}"
                        state["ff"] = None
                        state["ff_log"] = None
                    self._send_empty_ok()
                elif self.path == "/done":
                    self._send_empty_ok()
                    done_evt.set()
                else:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                data = self.rfile.read(length)
                if self.path == "/error":
                    state["err"] = f"Canvas JS error: {data.decode('utf-8', errors='replace')}"
                    self._send_empty_ok()
                    done_evt.set()
                    return
                ff = state.get("ff")
                if ff is not None and ff.stdin:
                    ff.stdin.write(data)
                    state["frames"] += 1
                self._send_empty_ok()

        class QuietTCPServer(socketserver.ThreadingTCPServer):
            def handle_error(self, request: Any, client_address: Any) -> None:
                import sys

                exc = sys.exc_info()[1]
                if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
                    return
                super().handle_error(request, client_address)

        srv = QuietTCPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory(prefix="kidshome_draw_") as prof_dir:
            proc = subprocess.Popen(
                [str(browser), *_build_browser_flags(prof_dir), f"http://127.0.0.1:{port}/"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                finished = done_evt.wait(timeout=1800)
                if not finished:
                    raise TimeoutError("Timed out waiting for Chrome Canvas drawing render.")
                if state["err"]:
                    raise RuntimeError(state["err"])
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                srv.shutdown()
                srv.server_close()

        sfx_wav = _build_step_sfx_wav(pkg.steps, audios, work_dir / "drawing_sfx.wav")
        return seg_paths, sfx_wav

    def render_thumbnail(self, pkg: DrawingPackage, out_path: Path) -> Path:
        """Render a crisp 1280x720 before/after Draw & Color YouTube thumbnail."""
        browser = find_browser_executable()
        if browser is None:
            raise RuntimeError("Neither Chrome nor Edge found for thumbnail rendering.")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._serialize_job(pkg, None, 1280, 720, fps=1, mode="thumbnail")
        html = _RENDER_HTML_TEMPLATE.replace("__JOB_JSON__", json.dumps(payload, ensure_ascii=False))
        done_evt = threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                if self.path == "/":
                    body = html.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/done":
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    done_evt.set()
                else:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                out_path.write_bytes(self.rfile.read(length))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        class QuietTCPServer(socketserver.ThreadingTCPServer):
            def handle_error(self, request: Any, client_address: Any) -> None:
                import sys

                exc = sys.exc_info()[1]
                if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
                    return
                super().handle_error(request, client_address)

        srv = QuietTCPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        with tempfile.TemporaryDirectory(prefix="kidshome_thumb_") as prof_dir:
            proc = subprocess.Popen(
                [str(browser), *_build_browser_flags(prof_dir), f"http://127.0.0.1:{port}/"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                if not done_evt.wait(timeout=45):
                    raise TimeoutError("Timed out rendering drawing thumbnail.")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                srv.shutdown()
                srv.server_close()

        return out_path
