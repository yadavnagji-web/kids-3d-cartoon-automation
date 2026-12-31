"""Unit tests for quota manager, story generator, and trend finder."""

from pathlib import Path

from config import Config
from src.drawing_generator import CURATED_BLUEPRINTS, DrawingGenerator, _is_valid_svg_path
from src.drawing_renderer import _build_step_sfx_wav
from src.premiere_exporter import export_premiere_xml
from src.quota_manager import COST_PER_VIDEO_CYCLE, QuotaManager
from src.story_generator import StoryGenerator
from src.trend_finder import TrendFinder
from src.voice_generator import SceneAudio
from src.youtube_uploader import _sanitize_tags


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


def test_drawing_curated_blueprints_and_sfx(tmp_path: Path) -> None:
    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out", story_language="hi")
    qm = QuotaManager(db_path=cfg.db_path)
    tf = TrendFinder(cfg, qm)
    dg = DrawingGenerator(cfg)

    ideas = tf.find_viral_ideas(dry_run=True, content_mode="draw_color")
    assert len(ideas) >= 6

    for fn in CURATED_BLUEPRINTS:
        bp = fn()
        pkg = dg.generate_lesson(ideas[0], dry_run=True, topic_override=bp["topic_id"], chapters=1)
        assert pkg.title
        assert len(pkg.palette) >= 3
        draw_steps = [s for s in pkg.steps if s.phase == "draw"]
        color_steps = [s for s in pkg.steps if s.phase == "color"]
        assert len(draw_steps) >= 2
        assert len(color_steps) >= 2
        for s in draw_steps:
            assert all(_is_valid_svg_path(st.path_d) for st in s.strokes)
        for s in color_steps:
            assert all(_is_valid_svg_path(rg.path_d) for rg in s.regions)
        story = pkg.to_story_package()
        assert len(story.scenes) == len(pkg.steps)

    mega_pkg = dg.generate_lesson(ideas[0], dry_run=True, topic_override="cute_house", chapters=4)
    assert len(mega_pkg.chapter_subjects) == 4
    assert any(s.phase == "quiz" for s in mega_pkg.steps)
    assert len(mega_pkg.steps) >= 25

    clean_tags = _sanitize_tags(["tag<" + str(i) + ">" + "x" * 60 for i in range(20)])
    assert sum(len(t) + 2 for t in clean_tags) <= 480

    audios = [
        SceneAudio(
            scene_number=s.step_number,
            audio_path=tmp_path / f"s_{s.step_number}.mp3",
            duration_seconds=2.5,
            narration=s.narration,
        )
        for s in mega_pkg.steps
    ]
    sfx = _build_step_sfx_wav(mega_pkg.steps, audios, tmp_path / "sfx.wav")
    assert sfx.exists()
    assert sfx.stat().st_size > 1000


def test_ci_missing_youtube_credentials_error(tmp_path: Path, monkeypatch) -> None:
    import pytest
    from src.youtube_uploader import YouTubeUploader

    monkeypatch.setenv("CI", "true")
    monkeypatch.delenv("YOUTUBE_CLIENT_SECRETS_JSON", raising=False)
    monkeypatch.delenv("YOUTUBE_TOKEN_JSON", raising=False)
    cfg = Config(
        db_path=tmp_path / "state.db",
        output_dir=tmp_path / "out",
        youtube_client_secrets=tmp_path / "missing_secrets.json",
        youtube_token_file=tmp_path / "missing_token.json",
    )
    qm = QuotaManager(db_path=cfg.db_path)
    uploader = YouTubeUploader(cfg, qm)
    with pytest.raises(RuntimeError, match="GitHub Actions Secrets"):
        uploader.get_authenticated_service()


def test_drawings_do_not_repeat_across_consecutive_videos(tmp_path: Path) -> None:
    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out", story_language="hi")
    qm = QuotaManager(db_path=cfg.db_path)
    tf = TrendFinder(cfg, qm)
    dg = DrawingGenerator(cfg)

    ideas = tf.find_viral_ideas(dry_run=True, content_mode="draw_color")
    pkg1 = dg.generate_lesson(ideas[0], dry_run=True, chapters=7, usage_counts=qm.get_drawing_usage_counts())
    assert len(set(pkg1.chapter_topic_ids)) == 7
    qm.record_drawing_topics(pkg1.chapter_topic_ids)

    pkg2 = dg.generate_lesson(ideas[1], dry_run=True, chapters=7, usage_counts=qm.get_drawing_usage_counts())
    assert len(set(pkg2.chapter_topic_ids)) == 7
    # Video 2's 7 chapters must not repeat any of Video 1's 7 chapters (since 15 curated blueprints exist)
    assert set(pkg1.chapter_topic_ids).isdisjoint(set(pkg2.chapter_topic_ids))


def test_quota_manager_per_format_independence(tmp_path: Path) -> None:
    db_path = tmp_path / "state.db"
    qm_short = QuotaManager(db_path=db_path, daily_limit=10000, max_videos_per_day=1, video_format="shorts")
    qm_short.record_usage("videos.insert")
    qm_short.record_usage("thumbnails.set")
    qm_short.record_video_run("short_1", "Short 1", "kids", "Short Title #Shorts", "uploaded", "yt_s1")

    assert qm_short.get_uploaded_count_today() == 1
    assert qm_short.max_uploads_after_search_today() == 0

    qm_long = QuotaManager(db_path=db_path, daily_limit=10000, max_videos_per_day=1, video_format="landscape")
    assert qm_long.get_uploaded_count_today() == 0
    assert qm_long.max_uploads_after_search_today() == 1


def test_viral_scoring_and_shorts_seo(tmp_path: Path) -> None:
    from main import _apply_shorts_metadata
    from src.trend_finder import _compute_viral_score, _extract_hashtags

    high = _compute_viral_score(views=500000, likes=25000, comments=1200, age_days=10.0)
    low = _compute_viral_score(views=5000, likes=50, comments=2, age_days=10.0)
    assert high > low

    tags = _extract_hashtags("Watch #KidsDrawing and #Shorts #ViralKids #kidsdrawing!")
    assert tags == ["KidsDrawing", "Shorts", "ViralKids"]

    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out", video_format="shorts", story_language="hi")
    qm = QuotaManager(db_path=cfg.db_path)
    ideas = TrendFinder(cfg, qm).find_viral_ideas(dry_run=True, content_mode="draw_color")
    pkg = DrawingGenerator(cfg).generate_lesson(ideas[0], dry_run=True, chapters=1)
    story = pkg.to_story_package()
    _apply_shorts_metadata(story)
    assert "#shorts" in story.title.lower()
    assert "#shorts" in story.description.lower()
    assert any(t.lower() == "shorts" for t in story.tags)
    assert any(t.lower() == "viral shorts" for t in story.tags)


def test_auto_playlist_creation_and_insert(tmp_path: Path) -> None:
    from unittest.mock import MagicMock
    from src.youtube_uploader import YouTubeUploader

    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out", youtube_playlist_id="", video_format="shorts")
    qm = QuotaManager(db_path=cfg.db_path)
    uploader = YouTubeUploader(cfg, qm)

    mock_yt = MagicMock()
    mock_yt.playlists.return_value.list.return_value.execute.return_value = {"items": []}
    mock_yt.playlists.return_value.insert.return_value.execute.return_value = {"id": "PL_AUTO_SHORTS_123"}
    mock_yt.playlistItems.return_value.insert.return_value.execute.return_value = {"id": "PLI_1"}

    pl_id = uploader._add_video_to_playlist(mock_yt, "VID_999", is_short=True)
    assert pl_id == "PL_AUTO_SHORTS_123"
    mock_yt.playlists.return_value.insert.assert_called_once()
    mock_yt.playlistItems.return_value.insert.assert_called_once()


def test_fal_video_generator_queue_flow(tmp_path: Path, monkeypatch) -> None:
    from unittest.mock import MagicMock
    from src.fal_video_generator import FalVideoGenerator
    from src.story_generator import Scene

    cfg = Config(
        db_path=tmp_path / "state.db",
        output_dir=tmp_path / "out",
        fal_key="test_fal_key",
        fal_video_model="fal-ai/wan/v2.2-5b/text-to-video",
        video_format="shorts",
    )
    fg = FalVideoGenerator(cfg)
    assert fg.is_configured() is True

    mock_post = MagicMock()
    mock_post.return_value.json.return_value = {
        "status_url": "https://queue.fal.run/status/1",
        "response_url": "https://queue.fal.run/res/1",
    }
    mock_get = MagicMock()
    mock_get.side_effect = [
        MagicMock(json=lambda: {"status": "COMPLETED"}),
        MagicMock(json=lambda: {"video": {"url": "https://cdn.fal.ai/clip.mp4"}}),
        MagicMock(content=b"fake_mp4_bytes"),
    ]
    mock_run = MagicMock()

    monkeypatch.setattr("src.fal_video_generator.requests.post", mock_post)
    monkeypatch.setattr("src.fal_video_generator.requests.get", mock_get)
    monkeypatch.setattr("src.fal_video_generator.subprocess.run", mock_run)

    audio_file = tmp_path / "a1.mp3"
    audio_file.write_bytes(b"audio")
    seg = fg.generate_scene_segment(
        Scene(scene_number=1, narration="Hi", visual_prompt="3D fox", mood="warm"),
        SceneAudio(scene_number=1, audio_path=audio_file, duration_seconds=4.0, narration="Hi"),
        tmp_path / "work",
    )
    assert seg.name == "seg_01.mp4"
    mock_run.assert_called_once()


def test_made_for_kids_default_is_false() -> None:
    cfg = Config()
    assert cfg.youtube_made_for_kids is False


def test_authentic_story_bank_guardrail_and_rotation(tmp_path: Path) -> None:
    from src.authentic_story_bank import (
        AUTHENTIC_STORY_BANK,
        AuthenticWhiteboardStoryGenerator,
        WhiteboardSceneSpec,
        select_next_authentic_topic,
        validate_authentic_story,
    )

    assert len(AUTHENTIC_STORY_BANK) >= 20
    for t in AUTHENTIC_STORY_BANK:
        assert t.verified_source
        assert len(t.verified_facts) >= 3

    qm = QuotaManager(db_path=tmp_path / "state.db")
    t1 = select_next_authentic_topic(qm.get_used_whiteboard_topics())
    qm.record_whiteboard_topic(t1.topic_id)
    t2 = select_next_authentic_topic(qm.get_used_whiteboard_topics())
    assert t1.topic_id != t2.topic_id

    cfg = Config(db_path=tmp_path / "state.db", output_dir=tmp_path / "out")
    pkg, specs = AuthenticWhiteboardStoryGenerator(cfg).generate(t1, dry_run=True)
    ok, reason = validate_authentic_story(specs, pkg.title)
    assert ok is True, reason
    assert t1.verified_source in pkg.description
    assert len(pkg.tags) >= 12
    assert "#" in pkg.description

    bad_specs = [
        WhiteboardSceneSpec(i, "T", "S", "यह नफरत फैलाने वाली गलत कहानी है और दंगा फैलाओ।", "prompt")
        for i in range(1, 7)
    ]
    bad_ok, _ = validate_authentic_story(bad_specs, "Bad")
    assert bad_ok is False


def test_elevenlabs_auto_fallback_to_edge_tts(tmp_path: Path, monkeypatch) -> None:
    from src.story_generator import Scene
    from src.voice_generator import VoiceGenerator

    cfg = Config(
        db_path=tmp_path / "state.db",
        output_dir=tmp_path / "out",
        tts_provider="elevenlabs_auto",
        elevenlabs_api_key="fake_key",
    )
    vg = VoiceGenerator(cfg)
    called_edge = []

    def fail_elevenlabs(text: str, out_path: Path) -> None:
        raise RuntimeError("402 quota exceeded")

    async def fake_edge(text: str, out_path: Path) -> None:
        called_edge.append(text)
        out_path.write_bytes(b"fake_mp3")

    monkeypatch.setattr(vg, "_elevenlabs_save", fail_elevenlabs)
    monkeypatch.setattr(vg, "_edge_tts_save", fake_edge)
    monkeypatch.setattr("src.voice_generator.get_audio_duration", lambda p: 3.5)

    audios = vg.generate_scene_audio(
        [Scene(1, "कहानी एक", "p1", "warm"), Scene(2, "कहानी दो", "p2", "warm")],
        tmp_path / "work",
    )
    assert len(audios) == 2
    assert len(called_edge) == 2




