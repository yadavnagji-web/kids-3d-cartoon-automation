"""Main orchestrator for the 3D Kids Cartoon YouTube Automation pipeline."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from config import Config, load_config
from src.blender_renderer import BlenderRenderer
from src.drawing_generator import CURATED_BLUEPRINTS, DrawingGenerator, DrawingPackage
from src.drawing_renderer import DrawingRenderer
from src.premiere_exporter import export_premiere_xml
from src.quota_manager import QuotaManager
from src.story_generator import StoryGenerator, StoryPackage
from src.trend_finder import DRAWING_FALLBACK_IDEAS, TrendFinder, ViralVideoIdea
from src.veo_generator import VeoVideoGenerator
from src.video_assembler import VideoAssembler
from src.visual_generator import VisualGenerator
from src.voice_generator import SceneAudio, VoiceGenerator
from src.youtube_uploader import YouTubeUploader


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or "story"


def _format_chapter_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    return f"{hrs:d}:{mins:02d}:{secs:02d}" if hrs > 0 else f"{mins:02d}:{secs:02d}"


def _build_youtube_chapters(pkg: DrawingPackage, audios: list[SceneAudio], is_hi: bool) -> str:
    audio_map = {a.scene_number: a for a in audios}
    lines: list[str] = []
    cursor = 0.0
    seen_chapters: set[int] = set()
    added_quiz = False

    for step in pkg.steps:
        dur = audio_map[step.step_number].duration_seconds if step.step_number in audio_map else 0.0
        if step.step_number == 1:
            lines.append(f"{_format_chapter_ts(cursor)} {'परिचय (Intro)' if is_hi else 'Intro'}")
        elif step.phase == "intro" and step.chapter_index not in seen_chapters:
            seen_chapters.add(step.chapter_index)
            lbl = step.chapter_title_hi if is_hi else step.chapter_title_en
            lines.append(f"{_format_chapter_ts(cursor)} {step.chapter_index}. {lbl}")
        elif step.phase == "quiz" and not added_quiz:
            added_quiz = True
            lines.append(f"{_format_chapter_ts(cursor)} {'रंग पहचानो क्विज़ (Color Quiz)' if is_hi else 'Color Quiz Recap'}")
        cursor += dur
    return "\n".join(lines)


def _run_draw_color_job(
    cfg: Config,
    idea: ViralVideoIdea,
    voice_gen: VoiceGenerator,
    assembler: VideoAssembler,
    dry_run: bool,
    topic_override: str,
    chapters: int,
    cleanup_work: bool = False,
) -> tuple[StoryPackage, Path, Path, Path]:
    """Run one complete Learn-to-Draw & Fill-Color video job."""
    draw_gen = DrawingGenerator(cfg)
    draw_renderer = DrawingRenderer(cfg)

    pkg = draw_gen.generate_lesson(
        idea,
        dry_run=dry_run,
        topic_override=topic_override,
        chapters=chapters,
    )
    story = pkg.to_story_package()
    print(f"Generated Draw & Color Title: {story.title}", flush=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_dir = cfg.output_dir / f"{stamp}_draw_{_slugify(pkg.subject_en)}"
    assets_work = job_dir / "work"

    audios = voice_gen.generate_scene_audio(story.scenes, assets_work)
    chapters_txt = _build_youtube_chapters(pkg, audios, is_hi=(cfg.story_language == "hi"))
    if chapters_txt:
        header = "Chapters:" if cfg.story_language != "hi" else "वीडियो अध्याय (Chapters):"
        story.description = f"{story.description}\n\n{header}\n{chapters_txt}"[:5000]

    prebuilt_segments, sfx_wav = draw_renderer.render_segments(pkg, audios, assets_work)
    thumbnail_path = draw_renderer.render_thumbnail(pkg, job_dir / "thumbnail.png")
    final_video = assembler.assemble(
        [],
        audios,
        assets_work,
        job_dir / "final_video.mp4",
        prebuilt_segments=prebuilt_segments,
        extra_sfx_wav=sfx_wav,
    )

    seo_txt = (
        f"Title:\n{story.title}\n\n"
        f"Description:\n{story.description}\n\n"
        f"Tags:\n{', '.join(story.tags)}\n"
    )
    (job_dir / "youtube_seo.txt").write_text(seo_txt, encoding="utf-8")

    seg_files = sorted(assets_work.glob("seg_*.mp4"))
    if seg_files and not cleanup_work:
        xml_path = export_premiere_xml(
            cfg,
            story.title,
            seg_files,
            audios,
            assets_work / "bgm.wav",
            job_dir / "premiere_project.xml",
        )
        print(f"Premiere Pro XML exported: {xml_path}", flush=True)

    if cleanup_work and assets_work.exists():
        shutil.rmtree(assets_work, ignore_errors=True)

    return story, final_video, thumbnail_path, job_dir


def run_pipeline(
    mode: str = "once",
    dry_run: bool = False,
    auth_only: bool = False,
    pipeline: str = "",
    topic: str = "",
    chapters: int = 0,
    cleanup_work: bool = False,
) -> None:
    cfg = load_config()
    active_pipeline = (pipeline or cfg.content_mode or "story").lower()
    active_topic = topic or cfg.drawing_topic
    active_chapters = chapters if chapters > 0 else cfg.drawing_chapters
    auto_cleanup = cleanup_work or (os.getenv("CI", "").lower() == "true")

    qm = QuotaManager(
        db_path=cfg.db_path,
        daily_limit=cfg.youtube_daily_quota_limit,
        max_videos_per_day=cfg.max_videos_per_day,
    )

    uploader = YouTubeUploader(cfg, qm)
    if auth_only:
        uploader.get_authenticated_service()
        print("YouTube OAuth authentication successful! Token saved.")
        return

    possible_today = qm.max_uploads_after_search_today()
    print(f"YouTube Quota Used Today: {qm.get_used_today()} / {cfg.youtube_daily_quota_limit}")
    print(f"Remaining Quota: {qm.get_remaining_today()} | Max Uploads Possible Today: {possible_today}")

    if not dry_run and possible_today <= 0:
        print("Daily YouTube API quota or max video cap reached. Stopping.")
        return

    target_count = 1 if mode == "once" else max(1, possible_today)
    if dry_run and mode == "daily-quota":
        target_count = min(2, cfg.max_videos_per_day)

    oauth_service = None
    if not dry_run:
        oauth_service = uploader.get_authenticated_service()

    trend_finder = TrendFinder(cfg, qm, oauth_service=oauth_service)
    story_gen = StoryGenerator(cfg)
    voice_gen = VoiceGenerator(cfg)
    visual_gen = VisualGenerator(cfg)
    blender_renderer = BlenderRenderer(cfg)
    veo_gen = VeoVideoGenerator(cfg)
    assembler = VideoAssembler(cfg)

    print(f"Searching viral kids ideas (pipeline: {active_pipeline}, target count: {target_count})...")
    ideas = trend_finder.find_viral_ideas(dry_run=dry_run, content_mode=active_pipeline)
    if active_pipeline == "draw_color":
        # Top up with unused fallback drawing ideas so daily-quota always hits full 5 videos/day
        existing_ids = {i.video_id for i in ideas}
        for fb in DRAWING_FALLBACK_IDEAS:
            if len(ideas) >= target_count:
                break
            if fb.video_id not in existing_ids and not qm.is_source_processed(fb.video_id, include_dry_run=False):
                ideas.append(fb)
                existing_ids.add(fb.video_id)
        if len(ideas) < target_count:
            for fb in DRAWING_FALLBACK_IDEAS:
                if len(ideas) >= target_count:
                    break
                if fb.video_id not in existing_ids:
                    ideas.append(fb)
                    existing_ids.add(fb.video_id)

    if not ideas:
        print("No new viral ideas found.")
        return

    if not dry_run:
        target_count = min(target_count, qm.max_uploads_after_search_today())
        if target_count <= 0:
            print("Remaining quota after search cannot afford an upload today. Stopping.")
            return

    all_topic_ids = [fn()["topic_id"] for fn in CURATED_BLUEPRINTS]

    for idx, idea in enumerate(ideas[:target_count], start=1):
        print(f"\n=== [{idx}/{target_count}] Processing Idea: {idea.title} (Score: {idea.viral_score}) ===")
        if active_pipeline == "draw_color":
            # Ensure each video in a multi-video daily batch uses a distinct hero drawing when no explicit topic is pinned
            batch_topic = active_topic or (all_topic_ids[(idx - 1 + datetime.now().timetuple().tm_yday) % len(all_topic_ids)] if target_count > 1 and idx > 1 else "")
            story, final_video, thumbnail_path, job_dir = _run_draw_color_job(
                cfg=cfg,
                idea=idea,
                voice_gen=voice_gen,
                assembler=assembler,
                dry_run=dry_run,
                topic_override=batch_topic,
                chapters=active_chapters,
                cleanup_work=auto_cleanup,
            )
            print(f"Video rendered: {final_video}", flush=True)
            video_id = uploader.upload(
                final_video,
                thumbnail_path,
                story,
                dry_run=dry_run,
                category_id=cfg.youtube_category_id or "27",
            )
            if auto_cleanup and final_video.exists() and not dry_run:
                shutil.rmtree(job_dir, ignore_errors=True)
            status = "dry_run" if dry_run else "uploaded"
            qm.record_video_run(
                source_video_id=idea.video_id,
                source_title=idea.title,
                niche=idea.niche,
                generated_title=story.title,
                status=status,
                uploaded_video_id=video_id,
            )
            print(f"Completed ({status}): Video ID = {video_id}", flush=True)
            continue

        story = story_gen.generate_story(idea, dry_run=dry_run)
        print(f"Generated Original Title: {story.title}")

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_dir = cfg.output_dir / f"{stamp}_{_slugify(story.title)}"
        assets_work = job_dir / "work"

        audios = voice_gen.generate_scene_audio(story.scenes, assets_work)
        if cfg.visual_provider == "vertex_veo":
            prebuilt_segments = [
                veo_gen.generate_scene_segment(scene, audio, assets_work)
                for scene, audio in zip(story.scenes, audios)
            ]
            thumbnail_path = visual_gen.generate_thumbnail(story, job_dir / "thumbnail.png", dry_run=dry_run)
            final_video = assembler.assemble(
                [], audios, assets_work, job_dir / "final_video.mp4", prebuilt_segments=prebuilt_segments
            )
        elif cfg.visual_provider == "blender_3d" and blender_renderer.is_available():
            prebuilt_segments = [
                blender_renderer.render_scene_segment(scene, audio, assets_work)
                for scene, audio in zip(story.scenes, audios)
            ]
            first_frame = assets_work / "blender_frames_01" / "frame_0012.png"
            if first_frame.exists():
                thumbnail_path = blender_renderer.create_thumbnail_from_frame(
                    story, first_frame, job_dir / "thumbnail.png"
                )
            else:
                thumbnail_path = visual_gen.generate_thumbnail(story, job_dir / "thumbnail.png", dry_run=dry_run)
            final_video = assembler.assemble(
                [], audios, assets_work, job_dir / "final_video.mp4", prebuilt_segments=prebuilt_segments
            )
        else:
            visuals = visual_gen.generate_scene_visuals(story, assets_work, dry_run=dry_run)
            thumbnail_path = visual_gen.generate_thumbnail(story, job_dir / "thumbnail.png", dry_run=dry_run)
            final_video = assembler.assemble(visuals, audios, assets_work, job_dir / "final_video.mp4")

        seg_files = sorted(assets_work.glob("seg_*.mp4"))
        if seg_files:
            xml_path = export_premiere_xml(
                cfg,
                story.title,
                seg_files,
                audios,
                assets_work / "bgm.wav",
                job_dir / "premiere_project.xml",
            )
            print(f"Premiere Pro XML exported: {xml_path}")

        print(f"Video rendered: {final_video}")
        video_id = uploader.upload(final_video, thumbnail_path, story, dry_run=dry_run)
        status = "dry_run" if dry_run else "uploaded"
        qm.record_video_run(
            source_video_id=idea.video_id,
            source_title=idea.title,
            niche=idea.niche,
            generated_title=story.title,
            status=status,
            uploaded_video_id=video_id,
        )
        print(f"Completed ({status}): Video ID = {video_id}")


class handler(BaseHTTPRequestHandler):
    """Vercel Python serverless entrypoint for status checks."""

    def do_GET(self) -> None:  # noqa: N802
        payload = {
            "status": "ok",
            "service": "3D Kids Cartoon YouTube Automation",
            "note": "Video rendering with FFmpeg runs locally via main.py --mode daily-quota (5 AM Windows Scheduler).",
        }
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="3D Kids Cartoon YouTube Automation")
    parser.add_argument(
        "--mode",
        choices=["once", "daily-quota"],
        default="once",
        help="'once' generates 1 video; 'daily-quota' runs up to daily YouTube API limit.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Run full pipeline without uploading to YouTube.")
    parser.add_argument("--auth-only", action="store_true", help="Authenticate YouTube OAuth and save token.json.")
    parser.add_argument(
        "--pipeline",
        choices=["story", "draw_color"],
        default="",
        help="'story' generates 3D moral stories; 'draw_color' generates Learn-to-Draw & Fill-Color videos.",
    )
    parser.add_argument(
        "--topic",
        default="",
        help="Optional drawing topic for draw_color pipeline (or any custom topic).",
    )
    parser.add_argument(
        "--chapters",
        type=int,
        default=0,
        help="Number of drawings per draw_color video (default from DRAWING_CHAPTERS=4 for 7-9 min episodes).",
    )
    parser.add_argument(
        "--cleanup-work",
        action="store_true",
        help="Delete intermediate segment files after rendering final_video.mp4.",
    )
    args = parser.parse_args()
    run_pipeline(
        mode=args.mode,
        dry_run=args.dry_run,
        auth_only=args.auth_only,
        pipeline=args.pipeline,
        topic=args.topic,
        chapters=args.chapters,
        cleanup_work=args.cleanup_work,
    )


if __name__ == "__main__":
    main()
