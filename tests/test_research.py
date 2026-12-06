from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from google import genai
from google.genai import types

from agents import research_agent as research
from core import ai_provider, article_reader, storage
from core.agentic_controller import run_controller
from core.research_options import ResearchOptions
from core.storage import RunLog
from scripts import task14, task16
from services import audio_service, publisher

RSS = b"""<rss version="2.0"><channel><title>Google News</title><item>
    <title>Python tool ships - Example News</title>
    <description><![CDATA[<a href="https://news.google.com/rss/articles/item">Python tool ships</a>
    <font>Example News</font>]]></description>
    <source url="https://example.com/">Example News</source>
    <link>https://news.google.com/rss/articles/item</link>
    <pubDate>Sat, 05 Dec 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""


@pytest.fixture
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "false")
    monkeypatch.setattr(research, "DATA", tmp_path)
    monkeypatch.setattr(storage, "OUTPUTS", tmp_path)
    monkeypatch.setattr(task14, "OUTPUTS", tmp_path)
    return tmp_path


def log():
    return RunLog(display=lambda _: None)


def story(name, number=1, **changes):
    return {
        "title": name, "description": "Python release notes document a new tool for the language.",
        "url": f"https://example.com/{number}", "source": "Public RSS",
        "published": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(), **changes,
    }


def response_with_grounding():
    metadata = types.GroundingMetadata(
        web_search_queries=["python programming"],
        grounding_chunks=[
            types.GroundingChunk(web=types.GroundingChunkWeb(uri="https://example.com/article", title="Example")),
            types.GroundingChunk(web=types.GroundingChunkWeb(uri="https://example.com/unsupported", title="Unused")),
        ],
        grounding_supports=[
            types.GroundingSupport(segment=types.Segment(text="Python has a new release."), grounding_chunk_indices=[0])
        ],
        search_entry_point=types.SearchEntryPoint(rendered_content="<div>Search suggestion</div>"),
    )
    return types.GenerateContentResponse(candidates=[types.Candidate(
        grounding_metadata=metadata,
        content=types.Content(parts=[types.Part(text="Python has a new release.")], role="model"),
    )])


def test_grounding_parses_sdk_metadata_and_only_cited_sources():
    answer = research.grounding_view(response_with_grounding())
    assert answer["content_type"] == "grounded_research"
    assert answer["web_search_queries"] == ["python programming"]
    assert len(answer["grounding_chunks"]) == 2
    assert answer["grounding_supports"][0]["grounding_chunk_indices"] == [0]
    assert answer["sources"] == [{"index": 0, "name": "Example", "url": "https://example.com/article"}]
    response = response_with_grounding()
    response.candidates[0].grounding_metadata.search_entry_point = None
    assert research.grounding_view(response) is None


def test_grounding_requires_free_confirmation_and_shares_budget(setup, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_SEARCH_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("MAX_AI_CALLS_PER_RUN", "1")
    calls = []

    def generate(**kwargs):
        calls.append(kwargs)
        return response_with_grounding()

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["http_options"].retry_options.attempts == 1
            self.models = SimpleNamespace(generate_content=generate)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    monkeypatch.setattr(genai, "Client", Client)
    ai = ai_provider.AIProvider(log())
    agent = research.ResearchAgent(ai, log())
    assert agent.grounded_lookup("Python") is None
    assert not calls and ai.calls == 0
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "true")
    assert agent.grounded_lookup("Python")["sources"]
    assert calls[0]["config"].tools[0].google_search is not None
    assert agent.grounded_lookup("Python") is None
    assert ai.calls == 1 and len(calls) == 1
    assert list(setup.iterdir()) == []


def test_grounding_rate_limit_has_no_retry_or_paid_fallback(setup, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_SEARCH_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "true")

    class Quota(Exception):
        code = 429

    def error(**kwargs):
        raise Quota

    monkeypatch.setattr(genai, "Client", error)
    ai = ai_provider.AIProvider(log())
    assert research.ResearchAgent(ai, log()).grounded_lookup("Python") is None
    assert ai.calls == 1


def test_google_news_public_source_and_cache(setup, monkeypatch):
    calls = []

    def get(url, **request):
        calls.append((url, request["params"]))
        return SimpleNamespace(content=RSS, status_code=200, raise_for_status=lambda: None)

    monkeypatch.setattr(research.requests, "get", get)
    opts = ResearchOptions("google-news", days=3, language="en")
    article = research.google_news("Python", opts, log())[0]
    assert article["source"] == "Example News"
    assert article["title"] == "Python tool ships"
    assert article["description"] == ""
    assert article["url"] == "https://news.google.com/rss/articles/item"
    assert article["published"].startswith("2026-12-05")
    assert research.google_news("Python", opts, log()) == [article]
    assert calls == [(research.GOOGLE_NEWS_URL, {"q": "Python when:3d", "hl": "en-US", "gl": "US", "ceid": "US:en"})]


def test_live_google_news_ignores_demo_mode_and_cached_results(setup, monkeypatch):
    from core.pipeline import build_edition

    calls = []

    def get(url, **request):
        calls.append(request["params"]["q"])
        return SimpleNamespace(content=RSS, status_code=200, raise_for_status=lambda: None)

    monkeypatch.setattr(research.requests, "get", get)
    # Prime the same query in the RSS cache, then switch to the explicit live mode.
    research.google_news("Python", ResearchOptions("google-news", days=365), log())
    monkeypatch.setenv("DEMO_MODE", "true")
    edition = build_edition("Python", log(), research=ResearchOptions("google-news", days=365, count=1, live=True))
    assert not edition["demo"]
    assert edition["items"][0]["source"] == "Example News"
    assert edition["items"][0]["source_url"] == "https://news.google.com/rss/articles/item"
    assert calls.count("Python when:365d") == 2


def test_hybrid_fallback_uses_public_feeds_and_bound(setup, monkeypatch):
    calls = []
    monkeypatch.setattr(research, "google_news", lambda *args: [])
    def collect(self, topic, backup=False):
        calls.append(backup)
        return [story("Python standard library", 1 if not backup else 2)]
    monkeypatch.setattr(research.NewsAgent, "collect", collect)
    agent = research.ResearchAgent(ai_provider.AIProvider(log()), log(), ResearchOptions("hybrid", count=5, crawl=False))
    result, mode = agent.run("Python")
    assert mode == "hybrid" and len(result) == 1 and calls == [False, True]
    assert result[0]["content_type"] == "rss_snippet"
    assert result[0]["key_facts"][0]["source_url"] == result[0]["source_url"]


def test_detailed_research_prefers_publisher_content_and_builds_spoken_points(setup, monkeypatch):
    from core.pipeline import build_edition

    headline = story("Python update without excerpt", 1, channel="google-news", description="")
    publisher_story = story("Python runtime release", 2)
    description = (
        "The new Python release improves startup diagnostics for command-line tools. "
        "The documentation explains how developers can enable traces when troubleshooting imports. "
        "Tool maintainers can review the compatibility sections before updating."
    )
    monkeypatch.setattr(research, "google_news", lambda *args: [headline])
    monkeypatch.setattr(research.NewsAgent, "collect", lambda *args, **kwargs: [publisher_story])
    reads = []

    def read_article(url):
        reads.append(url)
        return {"description": description, "content_type": "partial_article",
                "published": publisher_story["published"]}

    monkeypatch.setattr(research, "crawl_article", read_article)
    result = build_edition("Python", log(), research=ResearchOptions("hybrid", count=2, require_content=True))
    assert len(result["items"]) == 1 and reads == [publisher_story["url"]]
    assert result["research"]["require_content"]
    item = result["items"][0]
    assert item["url"] == publisher_story["url"] and item["content"] == description
    assert len(item["main_points"]) == 3
    assert item["main_points"][1] in result["podcast_script"][1]
    assert "without excerpt" not in result["podcast_script"][1]


def test_date_dedup_and_related_sources(setup):
    agent = research.ResearchAgent(ai_provider.AIProvider(log()), log(), ResearchOptions("rss", days=3))
    rows = [
        story("Python release", 1),
        story("Python release", 2, source="Second outlet"),
        story("Python old guide", 3, published="2021-01-01T00:00:00+00:00"),
        story("Python preview", 4, published=None),
        story("Markets update", 5, description="Unrelated stocks"),
    ]
    result = agent.select("Python", rows)
    assert {item["title"] for item in result} == {"Python release", "Python preview"}
    assert result[0]["related_sources"] == [{"name": "Second outlet", "url": "https://example.com/2"}]
    assert not result[1]["date_verified"]
    assert len(agent.select("Python", rows, seen=research.article_identity(result[0]))) == 1


def test_crawler_respects_robots_and_preserves_public_metadata(monkeypatch):
    html = b"""<html><head><meta property="article:published_time" content="2026-12-05T10:00:00+00:00">
    </head><body><article><p>Python released a new documented workflow with two practical examples for developers.</p>
    </article></body></html>"""
    calls = []

    def read(url, limit):
        calls.append(url)
        if url.endswith("robots.txt"):
            return 200, "", "text/plain", b"User-agent: *\nDisallow: /blocked"
        return 200, "", "text/html", html

    monkeypatch.setattr(article_reader, "_read_public", read)
    assert article_reader.crawl_article("https://example.com/blocked") == {}
    assert calls == ["https://example.com/robots.txt"]
    article = article_reader.crawl_article("https://example.com/news")
    assert article["content_type"] == "partial_article"
    assert article["published"] == "2026-12-05T10:00:00+00:00"


def test_automation_filters_republished_headlines(setup, monkeypatch):
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", 1)])
    options = ResearchOptions("google-news", count=1)
    first = task14.run_once("Python", research=options, log=log())
    assert first["status"] == "ok"
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", 2)])
    second = task14.run_once("Python", research=options, log=log())
    assert second["status"] == "no_new"
    assert second["ai_calls"] == 0


def test_automation_retries_headline_media_from_saved_edition(setup, monkeypatch):
    source_calls = []
    audio_calls = []

    def google_news(*args):
        source_calls.append(args)
        return [story(f"Python release {number}", number, description="") for number in range(1, 6)]

    async def synthesize(lines, tracks, voice):
        audio_calls.append(lines)
        if len(audio_calls) == 1:
            raise RuntimeError("Edge TTS unavailable")
        for track in tracks:
            audio_service.ffmpeg("-f", "lavfi", "-i", "sine=frequency=400:sample_rate=24000",
                                 "-t", "0.35", track.name, cwd=track.parent)
        return voice

    monkeypatch.setattr(research, "google_news", google_news)
    monkeypatch.setattr(audio_service, "synthesize", synthesize)
    monkeypatch.setenv("VIDEO_SMALL", "true")
    options = ResearchOptions("google-news", count=5)
    first = task14.run_once("Python", media=True, research=options, log=log())
    assert (first["status"], first["news_status"], first["media_status"], first["count"]) == (
        "error", "saved", "pending", 5,
    )
    folder = setup / first["media_run"]
    saved = storage.read_json(folder / "news.json")
    assert saved["media_kind"] == "headline_digest" and len(saved["items"]) == 5
    assert not (folder / "podcast.mp3").exists()
    call_count = len(source_calls)

    retry = task14.run_once("Python", media=True, research=options, log=log())
    assert (retry["status"], retry["media_status"], retry["count"], retry["ai_calls"]) == ("ok", "ready", 0, 0)
    assert retry["media_retry"] and retry["file"] == first["file"]
    assert retry["media_run"] == first["media_run"]
    assert len(source_calls) == call_count and audio_calls[0] == audio_calls[1]
    assert (folder / "podcast.mp3").stat().st_size and (folder / "video.mp4").stat().st_size
    assert "https://example.com/5" in (folder / "caption.txt").read_text(encoding="utf-8")
    audio_service.ffmpeg("-i", "video.mp4", "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-", cwd=folder)

    repeated = task14.run_once("Python", media=True, research=options, log=log())
    assert repeated["status"] == "no_new" and len(audio_calls) == 2


def test_automation_preserves_legacy_seen_list(setup, monkeypatch):
    import hashlib

    key = hashlib.sha256(b"python").hexdigest()[:20]
    state_path = setup / "automation" / f"rss_{key}.json"
    storage.write_json(state_path, ["https://example.com/1"])
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", 1)])
    result = task14.run_once("Python", research=ResearchOptions("google-news", count=1), log=log())
    assert result["status"] == "no_new"


def test_headline_only_export_keeps_references_without_calling_tts(setup, monkeypatch):
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", 1, description="")])
    monkeypatch.setattr(publisher, "make_audio", lambda *args: pytest.fail("Thiếu bằng chứng nguồn"))
    options = ResearchOptions("google-news", count=1)
    exported = task16.run("Python", log=log(), research=options)
    folder = setup / exported["folder"]
    assert exported.get("error")
    assert (folder / "sources.txt").is_file()
    assert not (folder / "podcast.mp3").exists()


def test_point_headlines_can_export_with_source_and_without_inventing_content(setup, monkeypatch):
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", description="")])
    captured = {}

    def fake_audio(edition, folder, voice):
        captured.update(edition)
        podcast = folder / "podcast.mp3"
        podcast.write_bytes(b"test podcast")
        return podcast, []

    def fake_video(edition, folder, tracks):
        video = folder / "video.mp4"
        video.write_bytes(b"test video")
        return video

    monkeypatch.setattr(publisher, "make_audio", fake_audio)
    monkeypatch.setattr(publisher, "make_video", fake_video)
    result = task16.run("Python", log=log(), research=ResearchOptions("google-news", count=1), headline_digest=True)
    folder = setup / result["folder"]
    assert result["status"] == publisher.READY and captured["media_kind"] == "headline_digest"
    assert captured["podcast_script"][1] == "Public RSS. Python release"
    assert "điểm tiêu đề" in captured["podcast_script"][0]
    assert "https://example.com/1" in (folder / "caption.txt").read_text(encoding="utf-8")
    assert captured["items"][0]["description"] == ""
    assert (folder / "video.mp4").exists()


def test_headline_digest_rejects_missing_reference(setup, monkeypatch):
    from core.quality_checker import can_export_headline_digest

    edition = {"research": {"mode": "google-news"}, "items": [{
        "title": "Python release", "source": "Public RSS", "url": "", "verification_status": "headline_only",
    }]}
    assert not can_export_headline_digest(edition)
    edition["items"][0]["url"] = "https://example.com/1"
    assert can_export_headline_digest(edition)
    edition["demo"] = True
    assert not can_export_headline_digest(edition)


def test_controller_research_preview_and_export_media(setup, monkeypatch):
    monkeypatch.setattr(research, "google_news", lambda *args: [story("Python release", 1)])
    plan_log = log()
    result = run_controller("Tìm 1 tin Python và tạo video", plan_log,
                            research=ResearchOptions("google-news", count=1), output="both", preview=True)
    assert result["plan"]["topic"] == "Python"
    assert "search_google_news" in result["plan"]["tools"]
    assert result["preview_media"] == ["generate_audio", "generate_video"] and not result["files"]
    assert result["quality"]["checks"]["research_evidence"]

    async def sound(lines, tracks, voice):
        for track in tracks:
            audio_service.ffmpeg("-f", "lavfi", "-i", "sine=frequency=400:sample_rate=24000",
                                 "-t", "0.4", track.name, cwd=track.parent)
        return voice

    monkeypatch.setattr(audio_service, "synthesize", sound)
    monkeypatch.setenv("VIDEO_SMALL", "true")
    export = task16.export_edition(result["edition"], None, log())
    folder = setup / export["folder"]
    assert (folder / "podcast.mp3").stat().st_size and (folder / "video.mp4").stat().st_size
    assert "https://example.com/1" in (folder / "sources.txt").read_text(encoding="utf-8")
    audio_service.ffmpeg("-i", "video.mp4", "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-", cwd=folder)
