import pytest
from core.event_deduplicator import group_events, seen_event
from core.fact_validator import validate_facts
from core.ai_provider import AIProvider

from core.storage import RunLog, read_json, write_json
from scripts import task14, task16
from services import audio_service


def test_audio_resume_only_renders_missing_changed_or_corrupt_segments(tmp_path, monkeypatch):
    calls = []
    fail = True
    monkeypatch.setenv("ENABLE_AUDIO_RESUME", "true")
    monkeypatch.setattr(audio_service.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(audio_service, "audio_duration",
                        lambda path: 1 if path.is_file() and path.read_bytes() == b"audio" else 0)

    async def synthesize(lines, targets, voice):
        calls.extend(lines)
        targets[0].write_bytes(b"partial" if fail and lines[0] == "five" else b"audio")
        if fail and lines[0] == "five":
            raise RuntimeError("TTS interrupted")
        return voice

    monkeypatch.setattr(audio_service, "synthesize", synthesize)
    texts = ["one", "two", "three", "four", "five", "six"]
    with pytest.raises(RuntimeError, match="interrupted"):
        audio_service.checkpoint_audio(texts, tmp_path, "voice")
    manifest = read_json(tmp_path / "audio_segments" / "manifest.json")
    assert [s["status"] for s in manifest["segments"]] == ["completed"] * 4 + ["failed", "pending"]
    assert not list((tmp_path / "audio_segments").glob("*.tmp.mp3"))
    fail = False
    calls.clear()
    tracks, _ = audio_service.checkpoint_audio(texts, tmp_path, "voice")
    assert calls == ["five", "six"]
    tracks[0].write_bytes(b"")
    tracks[2].write_bytes(b"bad")
    calls.clear()
    texts[1] = "changed"
    audio_service.checkpoint_audio(texts, tmp_path, "voice")
    assert calls == ["one", "changed", "three"]
    calls.clear()
    audio_service.checkpoint_audio(texts, tmp_path, "another voice")
    assert calls == texts
    calls.clear()
    audio_service.checkpoint_audio(texts, tmp_path, "another voice")
    assert not calls


def test_fact_check_equivalent_numbers_and_conflicting_claims(monkeypatch):
    monkeypatch.setenv("ENABLE_FACT_VALIDATION", "true")
    source = "Báo cáo ghi nhận tổng cộng 1.000 người tham gia tại hội nghị. Tỷ lệ là 15 phần trăm."
    edition = {"items": [{"url": "https://example.com/report", "description": source,
                          "summary": "Báo cáo ghi nhận tổng cộng 1000 người tham gia tại hội nghị. Tỷ lệ là 15%."}]}
    result = validate_facts(edition)
    assert result["status"] == "PASS"
    assert result["counts"]["supported"] == 2
    edition["items"][0]["summary"] = "Báo cáo ghi nhận tổng cộng 900 người tham gia tại hội nghị."
    assert validate_facts(edition)["status"] == "BLOCKED"
    edition["items"][0]["summary"] = "Ngày 03/12/2026 tại New York."
    assert validate_facts(edition)["status"] == "WARNING"
    monkeypatch.setenv("ENABLE_FACT_VALIDATION", "false")
    assert validate_facts(edition)["status"] == "DISABLED"


def test_blocked_fact_keeps_draft_and_prevents_media_and_publishing(tmp_path, monkeypatch):
    from services import publisher

    item = {"url": "https://example.com/count", "source": "Báo",
            "title": "Hội nghị", "description": "Thống kê ghi nhận tổng cộng 1000 người dự tại hội nghị.",
            "summary": "Thống kê ghi nhận tổng cộng 900 người dự tại hội nghị."}
    edition = {"items": [item], "caption": "Bản tin", "hashtags": ["#Tin"], "podcast_script": ["Tin"]}
    monkeypatch.setenv("ENABLE_FACT_VALIDATION", "true")
    monkeypatch.setattr(publisher, "make_audio", lambda *args: pytest.fail("TTS called for blocked facts"))
    log = RunLog(lambda _: None)
    with pytest.raises(RuntimeError, match="dữ kiện nghiêm trọng"):
        publisher.export_bundle(edition, tmp_path, log)
    assert (tmp_path / "caption.txt").is_file()
    assert read_json(tmp_path / "fact_validation.json")["status"] == "BLOCKED"
    with pytest.raises(ValueError, match="dữ kiện nghiêm trọng"):
        publisher.publish_facebook(tmp_path, True, log)


def test_event_grouping_preserves_updates_and_other_events(monkeypatch):
    monkeypatch.setenv("ENABLE_EVENT_GROUPING", "true")
    first = {"title": "Thành phố Hà Nội khai trương tuyến xe buýt điện mới",
             "description": "Tuyến xe buýt điện mới khai trương tại thành phố Hà Nội, phục vụ hành khách nội đô.",
             "source": "Báo A", "url": "https://example.com/a", "published": "2026-12-06T08:00:00+07:00"}
    second = {**first, "title": "Hà Nội khai trương tuyến xe buýt điện mới",
              "source": "Báo B", "url": "https://example.net/b", "content_type": "partial_article"}
    update = {**second, "title": "Cập nhật Hà Nội khai trương tuyến xe buýt điện mới",
              "url": "https://example.net/update"}
    different = {**first, "title": "Hà Nội điều chỉnh dự án tuyến đường sắt đô thị",
                 "url": "https://example.com/different"}
    old = {**first, "published": "2026-12-02T08:00:00+07:00", "url": "https://example.com/old"}
    grouped = group_events([first, second, update, different, old])
    assert len(grouped) == 4
    assert grouped[0]["url"] == second["url"]
    assert grouped[0]["related_sources"][0]["url"] == first["url"]
    assert seen_event(second, [first]) and not seen_event(update, [first])
    monkeypatch.setenv("ENABLE_EVENT_GROUPING", "false")
    assert group_events([first, second]) == [first, second]


def test_automation_records_only_success_and_returns_new_article_next_cycle(tmp_path, monkeypatch):
    from core import storage
    from services import publisher

    monkeypatch.setattr(storage, "OUTPUTS", tmp_path)
    monkeypatch.setattr(task14, "OUTPUTS", tmp_path)
    monkeypatch.setenv("NEWS_MODE", "general")
    requests = []
    fail = True

    class Provider:
        mode = "gemini"
        calls = 0

        def __init__(self, *_args, **_kwargs):
            pass

    def pipeline(topic, log, ai, seen, **kwargs):
        choices = [i for i in (1, 2) if f"https://example.com/{i}" not in seen]
        requests.append(tuple(choices))
        if choices:
            ai.calls += 1
        items = [{"url": f"https://example.com/{i}", "title": f"Tin {i}", "source": "Báo",
                  "description": "Bằng chứng", "published": storage.timestamp()} for i in choices[:1]]
        return {"items": items, "demo": False, "category": "general", "ai_status": "edited",
                "fact_validation": {"status": "PASS"}}

    def render(edition, folder, log, output):
        assert output == "both"
        (folder / "caption.txt").write_text("caption", encoding="utf-8")
        if fail:
            raise RuntimeError("Edge TTS down")
        for name in ("podcast.mp3", "video.mp4"):
            (folder / name).write_bytes(b"fixture")

    monkeypatch.setattr(task14, "AIProvider", Provider)
    monkeypatch.setattr(task14, "run_agents", pipeline)
    monkeypatch.setattr(publisher, "export_bundle", render)
    quiet = RunLog(lambda _: None)
    assert task14.run_once(log=quiet, output="both")["status"] == "media_failed"
    assert task14.load_job_state(task14.job_state(None, False))[0] == set()
    fail = False
    second = task14.run_once(log=quiet, output="both")
    third = task14.run_once(log=quiet, output="both")
    fourth = task14.run_once(log=quiet, output="both")
    assert [second["status"], third["status"], fourth["status"]] == ["ok", "ok", "no_new"]
    assert requests == [(1, 2), (1, 2), (2,), ()]
    assert fourth["outcome"] == "SKIPPED_NO_NEW_ARTICLES" and fourth["ai_calls"] == 0


def test_retry_preserves_post_and_does_not_request_ai_or_research(tmp_path, monkeypatch):
    from services import publisher

    edition = {"items": [{"url": "https://example.com/news", "title": "Tin", "source": "Báo"}],
               "demo": True, "topic": "Tin", "ai_status": "edited", "caption": "Bài đăng",
               "hashtags": ["#Tin"], "podcast_script": ["intro", "news", "outro"], "media_output": "both"}
    write_json(tmp_path / "news.json", edition)
    post = tmp_path / "caption.txt"
    post.write_text("Bài đăng đã được người dùng sửa", encoding="utf-8")
    before = post.stat().st_mtime_ns
    monkeypatch.setattr(task16, "AIProvider", lambda *args, **kwargs: pytest.fail("Gemini retry"))
    monkeypatch.setattr(task16, "build_edition", lambda *args, **kwargs: pytest.fail("Research retry"))
    monkeypatch.setattr(publisher, "make_audio", lambda *args: (tmp_path / "podcast.mp3", []))
    monkeypatch.setattr(publisher, "make_video", lambda *args: tmp_path / "video.mp4")
    result = task16.retry_export(tmp_path, None, RunLog(lambda _: None))
    assert not result.get("error") and post.stat().st_mtime_ns == before


def test_invalid_model_json_retries_within_existing_budget(tmp_path, monkeypatch):
    from core import ai_provider

    monkeypatch.setattr(ai_provider, "DATA", tmp_path)
    for name, value in {"AI_PROVIDER": "gemini", "GEMINI_API_KEY": "fixture",
                        "GEMINI_MODEL": "gemini-3.1-flash-lite", "GEMINI_FREE_PROJECT_CONFIRMED": "true",
                        "MAX_AI_CALLS_PER_RUN": "2", "MAX_RETRIES": "1", "OLLAMA_FALLBACK": "false"}.items():
        monkeypatch.setenv(name, value)
    ai = AIProvider(RunLog(lambda _: None), live=True)
    replies = iter(["{}", '{"ok": true}'])
    monkeypatch.setattr(ai, "_request", lambda prompt: next(replies))
    assert ai.ask("fixture", {}, lambda result: result.get("ok")) == {"ok": True}
    assert ai.calls == 2
    assert ai.ask("fixture", {}, lambda result: result.get("ok")) == {"ok": True}
    assert ai.calls == 2


def test_edge_failure_before_audio_uses_one_local_voice(tmp_path, monkeypatch):
    monkeypatch.setenv("ENABLE_AUDIO_RESUME", "true")
    monkeypatch.setattr(audio_service, "piper_available", lambda: True)
    model = tmp_path / "test.onnx"
    model.touch()
    model.with_suffix(".onnx.json").touch()
    monkeypatch.setattr(audio_service, "PIPER_MODEL", model)
    monkeypatch.setattr(audio_service, "audio_duration", lambda path: 1 if path.is_file() else 0)
    calls = []

    async def synth(lines, targets, voice):
        calls.append(voice)
        if voice != audio_service.PIPER_VOICE:
            raise audio_service.EdgeSpeechUnavailable("Edge closed")
        targets[0].write_bytes(b"local track")
        return voice

    monkeypatch.setattr(audio_service, "synthesize", synth)
    monkeypatch.setattr(audio_service, "ffmpeg", lambda *args, cwd: (cwd / "podcast.tmp.mp3").write_bytes(b"podcast"))
    edition = {"items": [{}], "podcast_script": ["intro", "news", "outro"]}
    podcast, tracks = audio_service.make_audio(edition, tmp_path, audio_service.VOICES[0])
    manifest = read_json(tmp_path / "audio_segments" / "manifest.json")
    assert calls == [audio_service.VOICES[0]] + [audio_service.PIPER_VOICE] * 3
    assert len(tracks) == 3 and all(row["voice"] == audio_service.PIPER_VOICE for row in manifest["segments"])
    assert audio_service.make_audio(edition, tmp_path, audio_service.VOICES[0]) == (podcast, tracks)
    assert len(calls) == 4
