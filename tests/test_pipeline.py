"""Unit tests for quota manager, story generator, and trend finder."""

from pathlib import Path

from config import Config
from src.premiere_exporter import export_premiere_xml
from src.quota_manager import COST_PER_VIDEO_CYCLE, QuotaManager
from src.story_generator import StoryGenerator
from src.trend_finder import TrendFinder
from src.voice_generator import SceneAudio


def test_quota_manager_daily_calculation(tmp_path: Path) -> None:
    db_path = tmp_path / "state.db"
    qm = QuotaManager(db_path=db_path, daily_limit=10000, max_videos_per_day=5)

    assert qm.get_used_today() == 0
    assert qm.get_remaining_today() == 10000
    assert qm.max_videos_possible_today() == 5

    # Simulate 2 full uploads + searches
    qm.record_usage("videos.insert")
    qm.record_usage("thumbnails.set")
    qm.record_usage("search.list")
    qm.record_video_run("vid1", "Source 1", "kids", "Gen 1", "uploaded", "yt1")

    assert qm.is_source_processed("vid1") is True
    assert qm.is_source_processed("vid2") is False
    assert qm.get_uploaded_count_today() == 1
    expected_remaining = 10000 - (1600 + 50 + 100)
    assert qm.get_remaining_today() == expected_remaining
    assert qm.max_videos_possible_today() == min(expected_remaining // COST_PER_VIDEO_CYCLE, 4)


def test_dry_run_trend_and_story(tmp_path: Path) -> None:
    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out")
    qm = QuotaManager(db_path=cfg.db_path)
    tf = TrendFinder(cfg, qm)
    sg = StoryGenerator(cfg)

    ideas = tf.find_viral_ideas(dry_run=True)
    assert len(ideas) >= 1

    story = sg.generate_story(ideas[0], dry_run=True)
    assert story.title
    assert len(story.tags) >= 5
    assert len(story.scenes) >= 3


def test_premiere_xml_export(tmp_path: Path) -> None:
    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out")
    seg = tmp_path / "seg_01.mp4"
    aud = tmp_path / "scene_01.mp3"
    seg.write_bytes(b"")
    aud.write_bytes(b"")
    out_xml = tmp_path / "premiere_project.xml"
    export_premiere_xml(
        cfg,
        "Test Story",
        [seg],
        [SceneAudio(scene_number=1, audio_path=aud, duration_seconds=5.0, narration="Test")],
        None,
        out_xml,
    )
    assert out_xml.exists()
    assert "<xmeml version=\"4\">" in out_xml.read_text(encoding="utf-8")
