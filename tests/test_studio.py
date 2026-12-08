import json
from types import SimpleNamespace

import pytest

import core.agentic_controller as controller
import core.ai_provider as providers
import core.storage as storage
from agents import news_agent
from agents.editor_agent import validate_edition
from core.quality_checker import evaluate
from core.rss_service import deduplicate, demo_news, parse_feed
from core.storage import RunLog
from scripts import task13, task14, task16
from services import audio_service, publisher


def quiet():
    return RunLog(display=lambda _: None)


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(storage, "OUTPUTS", tmp_path)
    monkeypatch.setattr(task13, "OUTPUTS", tmp_path)
    monkeypatch.setattr(task14, "OUTPUTS", tmp_path)
    return tmp_path


def test_rss_parsing_and_deduplication():
    rss = b"""<rss version="2.0"><channel><title>Feed</title>
      <item><title>Python update</title><link>https://example.org/item?utm_source=rss</link>
      <description><![CDATA[<p>Short text</p>]]></description>
      <pubDate>Sat, 05 Dec 2026 10:00:00 GMT</pubDate></item>
      <item><title>Other title</title><link>https://example.org/item</link></item>
      <item><title>Python update</title><link>https://example.org/copy</link></item>
      <item><title>No date</title><link>https://example.org/nodate</link></item>
    </channel></rss>"""
    articles = deduplicate(parse_feed(rss, "Test"))
    assert len(articles) == 2
    assert articles[0] == {
        "title": "Python update", "description": "Short text", "url": "https://example.org/item",
        "source": "Test", "published": "2026-12-05T10:00:00+00:00",
    }
    assert articles[1]["published"] is None


def test_main_feeds_get_backup_if_short(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    fixture = demo_news("Trí tuệ nhân tạo")
    batches = iter([fixture[:2], fixture[2:]])
    monkeypatch.setattr(news_agent, "read_feeds", lambda *args: next(batches))
    ai = providers.AIProvider(quiet())
    assert len(news_agent.NewsAgent(ai, quiet()).select("Trí tuệ nhân tạo")) == 5
    assert ai.calls == 0


def test_structured_outputs():
    result = {
        "intro": "Lời dẫn", "outro": "Tạm biệt", "caption": "Điểm tin", "hashtags": ["#AI"],
        "items": [{"id": 0, "headline": "Bản tin", "summary": "từ " * 45, "slide": "Slide", "narration": "Lời đọc"}],
    }
    assert validate_edition(result, 1)
    result["items"][0]["id"] = 9
    assert not validate_edition(result, 1)
    assert not news_agent.valid_ranking({"matches": [{"id": 0, "score": 60}] * 2}, 2)
    assert news_agent.valid_ranking({"matches": [{"id": 1, "score": 85}]}, 2)


def test_task13_selects_five_and_preserves_sources(demo):
    result = task13.run("Trí tuệ nhân tạo", quiet())
    assert result["demo"] and result["editor"] == "quy tắc"
    assert len(result["items"]) == 5
    assert all(article["url"].startswith("https://example.org/demo/") for article in result["items"])
    assert storage.read_json(demo / "task13_result.json") == result


def test_quality_checks_count_duplicate_sources_and_format(demo):
    result = task13.run("Trí tuệ nhân tạo", quiet())
    assert evaluate(result)["score"] == 100
    assert not evaluate(result, required=["generate_audio"])["checks"]["format"]
    result["items"][0]["url"] = ""
    result["items"][1]["title"] = result["items"][2]["title"]
    result["items"].pop()
    quality = evaluate(result)
    assert not quality["checks"]["unique"]
    assert not quality["checks"]["sources"]
    assert not quality["checks"]["count"]
    assert quality["score"] < 80


@pytest.mark.parametrize("goal, expected", [
    ("Thu thập 5 tin AI và tạo podcast", ["generate_audio"]),
    ("Tạo 2 tin AI dạng văn bản", []),
    ("Tạo video từ 5 tin AI", ["generate_video"]),
    ("Tạo podcast và video từ 5 tin AI", ["generate_audio", "generate_video"]),
    ("Tạo podcast AI, không cần video", ["generate_audio"]),
])
def test_conditional_routing(demo, goal, expected):
    result = controller.plan_for(goal, providers.AIProvider(quiet()))
    assert result["tools"][4:-1] == expected


def test_plan_rejects_unknown_tool_and_accepts_valid_llm_plan():
    class AI:
        def __init__(self, tools):
            self.tools = tools

        def ask(self, instruction, data, validate):
            candidate = {"topic": "Trí tuệ nhân tạo", "count": 5, "tools": self.tools}
            return candidate if validate(candidate) else None

    invalid = controller.BASE_STEPS + ["shell", "finish"]
    assert controller.plan_for("Thu thập 5 tin AI", AI(invalid))["origin"] == "quy tắc"
    valid = controller.BASE_STEPS + ["generate_video", "finish"]
    assert controller.plan_for("Thu thập 5 tin AI", AI(valid))["origin"] == "AI"


def test_agentic_single_repair_updates_log(demo, monkeypatch):
    monkeypatch.setattr(news_agent, "demo_news", lambda topic: demo_news(topic)[:1])
    log = quiet()
    result = controller.run_controller("Thu thập 5 tin AI dưới dạng văn bản", log)
    assert result["repairs"] == 1
    assert result["quality"]["count"] == 1
    assert len([entry for entry in log.entries if entry["event"] == "Replanning"]) == 1
    assert result["warnings"] and not result["files"]
    assert (demo / result["folder"] / "execution_log.json").exists()


def test_ai_budget_retry_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(providers, "DATA", tmp_path)
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "mock")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "true")
    monkeypatch.setenv("MAX_AI_CALLS_PER_RUN", "10")
    monkeypatch.setenv("MAX_RETRIES", "1")
    monkeypatch.setenv("OLLAMA_FALLBACK", "false")
    monkeypatch.setattr(providers.time, "sleep", lambda _: None)
    ai = providers.AIProvider(quiet())

    class RateLimit(Exception):
        code = 429

    def fake(prompt):
        if ai.calls <= 2:
            raise RateLimit
        return '{"ok":true}'

    monkeypatch.setattr(ai, "_request", fake)
    validate = lambda result: isinstance(result, dict) and result.get("ok") is True
    assert ai.ask("retry", {}, validate) is None
    assert ai.calls == 2
    assert ai.ask("cached", {}, validate) == {"ok": True}
    assert ai.ask("cached", {}, validate) == {"ok": True}
    assert ai.calls == 3
    assert ai.ask("four", {}, validate)
    assert ai.ask("five", {}, validate)
    assert ai.ask("six", {}, validate) is None
    assert ai.calls == 5


def test_automation_once_and_no_calls_when_seen(demo, monkeypatch):
    first = task14.run_once("Công nghệ", log=quiet())
    assert (first["status"], first["count"]) == ("ok", 5)

    def unexpected(*args):
        pytest.fail("Không được gọi provider khi không có tin mới.")

    monkeypatch.setattr(providers.AIProvider, "ask", unexpected)
    second = task14.run_once("Công nghệ", log=quiet())
    assert second["status"] == "no_new" and second["ai_calls"] == 0
    assert len(task14.history()) == 2


@pytest.mark.parametrize("postcard", [False, True])
def test_media_output_with_local_audio(demo, monkeypatch, postcard):
    async def fake_tts(lines, tracks, voice):
        for target in tracks:
            audio_service.ffmpeg(
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=24000", "-t", "0.35",
                target.name, cwd=target.parent,
            )
        return voice

    monkeypatch.setenv("VIDEO_SMALL", "true")
    monkeypatch.setattr(audio_service, "synthesize", fake_tts)
    result = task16.run("Trí tuệ nhân tạo", log=quiet(), postcard=postcard,
                        video_title="Những điểm chính về AI" if postcard else None)
    folder = demo / result["folder"]
    assert result["status"] == publisher.READY
    for name in ("news.json", "script.txt", "caption.txt", "sources.txt", "podcast.mp3", "video.mp4", "execution_log.json"):
        assert (folder / name).stat().st_size > 0
    assert len(list(folder.glob("slide_*.png"))) == 5
    assert (folder / "postcard_cover.png").is_file() == postcard
    if postcard:
        edition = result["edition"]
        assert edition["postcard_title"] == "Những điểm chính về AI"
        assert edition["podcast_script"][0] == "Những điểm chính về AI."
        assert all(item["slide"] in item["narration"] for item in edition["items"])
    audio_service.ffmpeg("-i", "video.mp4", "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-", cwd=folder)


def test_no_fake_audio_on_tts_failure(demo, monkeypatch):
    async def unavailable(*args):
        raise RuntimeError("Edge TTS không hoạt động.")

    monkeypatch.setattr(audio_service, "synthesize", unavailable)
    result = task16.run("Trí tuệ nhân tạo", log=quiet())
    folder = demo / result["folder"]
    assert result["status"] == publisher.INCOMPLETE
    assert (folder / "caption.txt").is_file()
    assert not (folder / "podcast.mp3").is_file()
    assert not (folder / "video.mp4").is_file()


def test_facebook_requires_confirmation_and_records_only_safe_response(tmp_path, monkeypatch):
    monkeypatch.setattr(publisher, "facebook_config", lambda: ("12", "PAGE_TOKEN", "v27.0", "34", "USER_TOKEN"))
    (tmp_path / "caption.txt").write_text("Demo", encoding="utf-8")
    (tmp_path / "video.mp4").write_bytes(b"mock")
    responses = iter([{"id": "upload:123"}, {"h": "handle"}, {"id": "9876"}])
    calls = []

    def post(url, **options):
        calls.append(url)
        body = next(responses)
        return SimpleNamespace(ok=True, status_code=200, json=lambda: body)

    monkeypatch.setattr(publisher.requests, "post", post)
    with pytest.raises(ValueError, match="xác nhận"):
        publisher.publish_facebook(tmp_path, False, quiet())
    assert not calls
    result = publisher.publish_facebook(tmp_path, True, quiet())
    assert result["video_id"] == "9876" and len(calls) == 3
    assert "TOKEN" not in json.dumps(result)
    assert publisher.publish_facebook(tmp_path, True, quiet()) == result
    assert len(calls) == 3
