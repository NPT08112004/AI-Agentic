from agents.editor_agent import EditorAgent
from agents.news_agent import NewsAgent
from agents.research_agent import ResearchAgent
from core.quality_checker import evaluate
from core.ai_provider import AIProvider
from core.rss_service import topic_for
from core.storage import timestamp


def build_edition(topic, log, seen=(), *, research=None):
    topic = topic.strip()[:120] or "Công nghệ"
    ai = AIProvider(log, live=bool(research and research.live))
    return run_agents(topic, log, ai, seen, research=research)


def run_agents(topic, log, ai, seen=(), *, research=None):
    canonical_topic = topic_for(topic)
    editor = EditorAgent(ai, log)
    if research:
        ai.require_free_project()
        agent = ResearchAgent(ai, log, research)
        articles, mode = agent.run(topic, seen)
        edition = editor.edit(topic, articles, language=research.language)
        edition["research"] = {"mode": mode, "days": research.days, "language": research.language,
                               "queries": agent.queries, "expected": research.count,
                               "require_content": research.require_content}
        edition["research"]["quality"] = evaluate(edition, research.count)
    else:
        articles = NewsAgent(ai, log).select(topic, seen)
        edition = editor.edit(topic, articles)
    return {
        **edition, "ai_calls": ai.calls, "ai_origins": sorted(ai.origins),
        "category": canonical_topic, "created_at": timestamp(),
    }
