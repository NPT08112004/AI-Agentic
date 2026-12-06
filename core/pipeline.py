import os

from agents.editor_agent import EditorAgent
from agents.news_agent import NewsAgent
from agents.research_agent import ResearchAgent
from core.fact_validator import validate_facts
from core.quality_checker import evaluate
from core.ai_provider import AIProvider
from core.rss_service import topic_for
from core.research_options import ResearchOptions
from core.storage import timestamp


def general_news(topic):
    return not (topic or "").strip() and os.getenv("NEWS_MODE", "general") == "general"


def general_options(research=None):
    provider = os.getenv("RESEARCH_PROVIDER", "auto")
    if provider not in {"auto", "rss"}:
        raise ValueError("RESEARCH_PROVIDER chỉ hỗ trợ auto hoặc rss.")
    return ResearchOptions(count=research.count if research else min(5, max(1, int(os.getenv("NEWS_COUNT", "5")))),
                           language=research.language if research else "vi",
                           crawl=provider == "auto" and (research is None or research.crawl), live=True)


def build_edition(topic, log, seen=(), *, research=None, shuffle=False):
    ai = AIProvider(log, live=general_news(topic) or bool(research and research.live))
    return run_agents(topic, log, ai, seen, research=research, shuffle=shuffle)


def run_agents(topic, log, ai, seen=(), *, research=None, shuffle=False, event_history=()):
    general = general_news(topic)
    topic = (topic or "").strip()[:120] or ("Tin tổng hợp" if general else "Công nghệ")
    canonical_topic = topic_for(topic)
    editor = EditorAgent(ai, log)
    if general or research:
        research = general_options(research) if general else research
        ai.require_free_project()
        agent = ResearchAgent(ai, log, research)
        articles, mode = (agent.general(seen, shuffle=shuffle, event_history=event_history) if general
                          else agent.run(topic, seen, event_history=event_history))
        edition = editor.edit(topic, articles, language=research.language)
        edition["research"] = {"mode": mode, "days": research.days, "language": research.language,
                               "queries": agent.queries, "expected": research.count}
        if general:
            edition["research"]["max_age_hours"] = max(1, int(os.getenv("NEWS_MAX_AGE_HOURS", "24")))
            edition["research"]["events"] = agent.event_stats
        edition["research"]["quality"] = evaluate(edition, research.count)
        log("Quality", edition["research"]["quality"])
    else:
        articles = NewsAgent(ai, log).select(topic, seen, event_history=event_history)
        edition = editor.edit(topic, articles)
    edition["fact_validation"] = validate_facts(edition)
    log("Kiểm tra dữ kiện", edition["fact_validation"]["status"])
    return {
        **edition, "ai_calls": ai.calls, "ai_origins": sorted(ai.origins),
        "category": "general" if general else canonical_topic, "created_at": timestamp(),
        "ai_status": "edited" if edition["editor"] == "AI" else
        ("limited" if articles else "no_news"),
        "ai_error": (getattr(ai, "last_error", None) or "Biên tập giới hạn theo quy tắc.")
        if articles and edition["editor"] != "AI" else None,
    }
