from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from agents import news_agent, research_agent
from core import ai_provider
from core.research_options import ResearchOptions
from core.storage import RunLog
from services import publisher


def test_general_uses_fresh_diverse_publisher_sources_and_replaces_unusable_items(monkeypatch):
    stamp = datetime.now(timezone.utc)
    tech = "https://publisher.example/tech.rss"
    sports = "https://publisher.example/sports.rss"
    monkeypatch.setattr(news_agent, "FEEDS", {
        "Công nghệ": [["Publisher", tech]],
        "Thể thao": [["Publisher", sports]],
    })
    monkeypatch.setattr(research_agent.requests, "get", lambda *args, **kwargs:
                        SimpleNamespace(status_code=200, content=b"", raise_for_status=lambda: None))

    def row(name, feed, description, hours=0):
        return {"title": name, "url": f"https://publisher.example/{name}", "source": "Publisher",
                "feed_url": feed, "description": description,
                "published": (stamp - timedelta(hours=hours, minutes=1)).isoformat()}

    details = "A publisher supplied this description with enough words to provide evidence. " * 3
    limited, old, seen, sport, replacement = [
        row("limited", tech, ""), row("old", sports, details, 72), row("seen", sports, details),
        row("sport", sports, details), row("replacement", tech, details),
    ]
    monkeypatch.setattr(news_agent, "read_feeds",
                        lambda feeds, log: [limited, old, seen, sport, replacement, dict(replacement)])
    agent = research_agent.ResearchAgent(SimpleNamespace(mode="rules"), RunLog(lambda _: None),
                                         ResearchOptions(count=2, crawl=False, live=True))
    articles, mode = agent.general(seen=research_agent.article_identity(seen))
    assert mode == "general"
    assert {item["title"] for item in articles} == {"sport", "replacement"}
    assert {item["category"] for item in articles} == {"Công nghệ", "Thể thao"}
    assert all(item["research_status"] == "collected" and item["date_verified"] for item in articles)


def test_free_mode_blocks_unconfirmed_gemini_before_any_request(monkeypatch):
    monkeypatch.setenv("FREE_ONLY", "true")
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    monkeypatch.setenv("GEMINI_FREE_PROJECT_CONFIRMED", "false")
    monkeypatch.setenv("OLLAMA_FALLBACK", "false")
    ai = ai_provider.AIProvider(RunLog(lambda _: None), live=True)
    monkeypatch.setattr(ai, "_request", lambda prompt: pytest.fail("Unexpected Gemini request"))
    assert ai.ask("edit", {}, bool) is None
    assert ai.mode == "rules"
    assert ai.calls == 0


def test_general_blocked_export_retains_research_without_creating_products(tmp_path, monkeypatch):
    monkeypatch.setattr(publisher, "make_audio", lambda *args: pytest.fail("Unexpected TTS"))
    edition = {"category": "general", "ai_status": "limited", "ai_error": "LLM unavailable",
               "items": [{"source": "Publisher", "url": "https://publisher.example/news",
                          "title": "News"}]}
    with pytest.raises(RuntimeError, match="LLM unavailable"):
        publisher.export_bundle(edition, tmp_path, RunLog(lambda _: None))
    assert (tmp_path / "news.json").is_file()
    assert (tmp_path / "sources.txt").is_file()
    assert not (tmp_path / "caption.txt").exists()
    assert not (tmp_path / "podcast.mp3").exists()
    assert not (tmp_path / "video.mp4").exists()
