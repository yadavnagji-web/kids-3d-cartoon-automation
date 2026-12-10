"""Adobe Premiere Pro (xmeml v4) timeline exporter for 1-click editing."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

from config import Config
from src.voice_generator import SceneAudio


def _file_url(path: Path) -> str:
    resolved = path.resolve().as_posix()
    return f"file://localhost/{quote(resolved, safe='/:')}"


def _add_rate(parent: ET.Element, timebase: int = 24) -> None:
    rate = ET.SubElement(parent, "rate")
    ET.SubElement(rate, "timebase").text = str(timebase)
    ET.SubElement(rate, "ntsc").text = "FALSE"


def export_premiere_xml(
    config: Config,
    title: str,
    segment_paths: list[Path],
    audios: list[SceneAudio],
    bgm_path: Path | None,
    out_xml: Path,
    fps: int = 24,
) -> Path:
    """Generate a Premiere Pro compatible Final Cut Pro 7 XML (xmeml v4) timeline."""
    w, h = config.video_resolution
    total_frames = sum(max(1, int(round(a.duration_seconds * fps))) for a in audios)

    xmeml = ET.Element("xmeml", version="4")
    sequence = ET.SubElement(xmeml, "sequence", id="sequence-1")
    ET.SubElement(sequence, "name").text = title[:80]
    ET.SubElement(sequence, "duration").text = str(total_frames)
    _add_rate(sequence, fps)

    media = ET.SubElement(sequence, "media")
    video = ET.SubElement(media, "video")
    v_format = ET.SubElement(video, "format")
    sc = ET.SubElement(v_format, "samplecharacteristics")
    _add_rate(sc, fps)
    ET.SubElement(sc, "width").text = str(w)
    ET.SubElement(sc, "height").text = str(h)
    ET.SubElement(sc, "pixelaspectratio").text = "square"

    # Track V1: Scene video clips
    v_track1 = ET.SubElement(video, "track")
    cursor = 0
    for idx, (seg_path, audio) in enumerate(zip(segment_paths, audios), start=1):
        dur_frames = max(1, int(round(audio.duration_seconds * fps)))
        clip = ET.SubElement(v_track1, "clipitem", id=f"vclip-{idx}")
        ET.SubElement(clip, "name").text = seg_path.name
        ET.SubElement(clip, "duration").text = str(dur_frames)
        _add_rate(clip, fps)
        ET.SubElement(clip, "start").text = str(cursor)
        ET.SubElement(clip, "end").text = str(cursor + dur_frames)
        ET.SubElement(clip, "in").text = "0"
        ET.SubElement(clip, "out").text = str(dur_frames)

        f_el = ET.SubElement(clip, "file", id=f"vfile-{idx}")
        ET.SubElement(f_el, "name").text = seg_path.name
        ET.SubElement(f_el, "pathurl").text = _file_url(seg_path)
        _add_rate(f_el, fps)
        ET.SubElement(f_el, "duration").text = str(dur_frames)
        f_media = ET.SubElement(f_el, "media")
        f_vid = ET.SubElement(f_media, "video")
        f_sc = ET.SubElement(f_vid, "samplecharacteristics")
        ET.SubElement(f_sc, "width").text = str(w)
        ET.SubElement(f_sc, "height").text = str(h)

        cursor += dur_frames

    # Track V2: Persistent Kidshome logo overlay across full timeline
    if config.logo_path.exists():
        v_track2 = ET.SubElement(video, "track")
        logo_clip = ET.SubElement(v_track2, "clipitem", id="logo-clip-1")
        ET.SubElement(logo_clip, "name").text = config.logo_path.name
        ET.SubElement(logo_clip, "duration").text = str(total_frames)
        _add_rate(logo_clip, fps)
        ET.SubElement(logo_clip, "start").text = "0"
        ET.SubElement(logo_clip, "end").text = str(total_frames)
        ET.SubElement(logo_clip, "in").text = "0"
        ET.SubElement(logo_clip, "out").text = str(total_frames)
        f_logo = ET.SubElement(logo_clip, "file", id="logo-file-1")
        ET.SubElement(f_logo, "name").text = config.logo_path.name
        ET.SubElement(f_logo, "pathurl").text = _file_url(config.logo_path)
        _add_rate(f_logo, fps)
        ET.SubElement(f_logo, "duration").text = str(total_frames)

    # Audio Tracks
    audio_node = ET.SubElement(media, "audio")
    a_track1 = ET.SubElement(audio_node, "track")
    cursor = 0
    for idx, audio in enumerate(audios, start=1):
        dur_frames = max(1, int(round(audio.duration_seconds * fps)))
        aclip = ET.SubElement(a_track1, "clipitem", id=f"aclip-{idx}")
        ET.SubElement(aclip, "name").text = audio.audio_path.name
        ET.SubElement(aclip, "duration").text = str(dur_frames)
        _add_rate(aclip, fps)
        ET.SubElement(aclip, "start").text = str(cursor)
        ET.SubElement(aclip, "end").text = str(cursor + dur_frames)
        ET.SubElement(aclip, "in").text = "0"
        ET.SubElement(aclip, "out").text = str(dur_frames)
        f_aud = ET.SubElement(aclip, "file", id=f"afile-{idx}")
        ET.SubElement(f_aud, "name").text = audio.audio_path.name
        ET.SubElement(f_aud, "pathurl").text = _file_url(audio.audio_path)
        _add_rate(f_aud, fps)
        ET.SubElement(f_aud, "duration").text = str(dur_frames)
        cursor += dur_frames

    if bgm_path and bgm_path.exists():
        a_track2 = ET.SubElement(audio_node, "track")
        bclip = ET.SubElement(a_track2, "clipitem", id="bgm-clip-1")
        ET.SubElement(bclip, "name").text = bgm_path.name
        ET.SubElement(bclip, "duration").text = str(total_frames)
        _add_rate(bclip, fps)
        ET.SubElement(bclip, "start").text = "0"
        ET.SubElement(bclip, "end").text = str(total_frames)
        ET.SubElement(bclip, "in").text = "0"
        ET.SubElement(bclip, "out").text = str(total_frames)
        f_bgm = ET.SubElement(bclip, "file", id="bgm-file-1")
        ET.SubElement(f_bgm, "name").text = bgm_path.name
        ET.SubElement(f_bgm, "pathurl").text = _file_url(bgm_path)
        _add_rate(f_bgm, fps)
        ET.SubElement(f_bgm, "duration").text = str(total_frames)

    out_xml.parent.mkdir(parents=True, exist_ok=True)
    tree = ET.ElementTree(xmeml)
    ET.indent(tree, space="  ")
    tree.write(out_xml, encoding="utf-8", xml_declaration=True)
    return out_xml
