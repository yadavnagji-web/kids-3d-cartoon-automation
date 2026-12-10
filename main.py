"""Main orchestrator for the 3D Kids Cartoon YouTube Automation pipeline."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from config import load_config
from src.blender_renderer import BlenderRenderer
from src.premiere_exporter import export_premiere_xml
from src.quota_manager import QuotaManager
from src.story_generator import StoryGenerator
from src.trend_finder import TrendFinder
from src.veo_generator import VeoVideoGenerator
from src.video_assembler import VideoAssembler
from src.visual_generator import VisualGenerator
from src.voice_generator import VoiceGenerator
from src.youtube_uploader import YouTubeUploader


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return slug[:40] or "story"


def run_pipeline(mode: str = "once", dry_run: bool = False, auth_only: bool = False) -> None:
    cfg = load_config()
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

    possible_today = qm.max_videos_possible_today()
    print(f"YouTube Quota Used Today: {qm.get_used_today()} / {cfg.youtube_daily_quota_limit}")
    print(f"Remaining Quota: {qm.get_remaining_today()} | Max Videos Possible Today: {possible_today}")

    if not dry_run and possible_today <= 0:
        print("Daily YouTube API quota or max video cap reached. Stopping.")
        return

    target_count = 1 if mode == "once" else max(1, possible_today)
    if dry_run and mode == "daily-quota":
        target_count = min(2, cfg.max_videos_per_day)

    oauth_service = None
    if not dry_run and (not cfg.youtube_api_key or "your_youtube" in cfg.youtube_api_key):
        oauth_service = uploader.get_authenticated_service()

    trend_finder = TrendFinder(cfg, qm, oauth_service=oauth_service)
    story_gen = StoryGenerator(cfg)
    voice_gen = VoiceGenerator(cfg)
    visual_gen = VisualGenerator(cfg)
    blender_renderer = BlenderRenderer(cfg)
    veo_gen = VeoVideoGenerator(cfg)
    assembler = VideoAssembler(cfg)

    print(f"Searching viral kids 3D cartoon ideas (target count: {target_count})...")
    ideas = trend_finder.find_viral_ideas(dry_run=dry_run)
    if not ideas:
        print("No new viral ideas found.")
        return

    for idx, idea in enumerate(ideas[:target_count], start=1):
        print(f"\n=== [{idx}/{target_count}] Processing Idea: {idea.title} (Score: {idea.viral_score}) ===")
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
    args = parser.parse_args()
    run_pipeline(mode=args.mode, dry_run=args.dry_run, auth_only=args.auth_only)


if __name__ == "__main__":
    main()
