import re

from agents.editor_agent import EditorAgent
from agents.news_agent import NewsAgent
from agents.research_agent import ResearchAgent
from dataclasses import replace
from core.research_options import actual_keyword
from core.ai_provider import AIProvider
from core.quality_checker import evaluate, has_media_evidence
from core.rss_service import normalize, topic_for
from core.storage import new_run, timestamp, write_json

BASE_STEPS = ["collect_news", "filter_news", "edit_news", "evaluate_quality"]
MEDIA_STEPS = ["generate_audio", "generate_video"]


RESEARCH_ROUTES = {"rss": "search_rss", "google-news": "search_google_news", "hybrid": "research_web"}


def research_steps(mode, crawl):
    return [RESEARCH_ROUTES[mode], *(["crawl_article"] if mode == "hybrid" and crawl else []),
            "verify_sources", "evaluate_research", "edit_news", "evaluate_quality"]


def plan_for(goal, ai, research=None, keyword=None, output=None):
    text = normalize(goal)
    count = re.search(r"\b([1-5]) (?:ban )?tin\b", text)
    formats = []
    for tool, phrases in zip(MEDIA_STEPS, ("podcast|audio|mp3|am thanh", "video|mp4")):
        mentioned = re.search(rf"\b(?:{phrases})\b", text)
        excluded = re.search(rf"\b(?:khong|bo qua) (?:can |tao |can tao )?(?:{phrases})\b", text)
        if mentioned and not excluded:
            formats.append(tool)
    locked = bool(formats or re.search(r"\b(?:van ban|text|chi chu|khong)\b", text))
    baseline = {
        "topic": topic_for(goal), "count": int(count.group(1)) if count else 5,
        "tools": BASE_STEPS + formats + ["finish"],
    }

    if output is not None:
        formats = {"text": [], "audio": MEDIA_STEPS[:1], "video": MEDIA_STEPS[1:], "both": MEDIA_STEPS}[output]
        locked = True
        baseline["tools"] = BASE_STEPS + formats + ["finish"]
    allowed_prefixes = [BASE_STEPS]
    if research:
        subject = (keyword or actual_keyword(goal) or topic_for(goal)).strip()[:120]
        default_source = "rss" if normalize(subject) == normalize(topic_for(subject)) else "hybrid"
        mode = default_source if research.mode == "auto" else research.mode
        choices = list(RESEARCH_ROUTES) if research.mode == "auto" else [mode]
        allowed_prefixes = [research_steps(source, crawl) for source in choices
                            for crawl in ([False, True] if source == "hybrid" and research.crawl else [False])]
        baseline = {"topic": subject, "count": research.count,
                    "tools": research_steps(mode, research.crawl) + formats + ["finish"]}

    def valid(value):
        if not isinstance(value, dict):
            return False
        tools = value.get("tools")
        if not isinstance(tools, list) or len(tools) < 5:
            return False
        prefix = next((steps for steps in allowed_prefixes if tools[:len(steps)] == steps), None)
        if prefix is None:
            return False
        chosen = tools[len(prefix):-1]
        return (
            isinstance(value.get("topic"), str) and 0 < len(value["topic"].strip()) <= 100
            and type(value.get("count")) is int and 1 <= value["count"] <= 5
            and (not (count or research) or value["count"] == baseline["count"])
            and (not research or normalize(value["topic"]) == normalize(baseline["topic"]))
            and tools[-1] == "finish"
            and chosen in [[], MEDIA_STEPS[:1], MEDIA_STEPS[1:], MEDIA_STEPS]
            and (not locked or chosen == formats)
        )

    plan = ai.ask(
        "Lập kế hoạch theo mục tiêu. Trả JSON với các trường topic, count (1 đến 5), tools. "
        "Chọn một chuỗi công cụ nguồn trong allowed_prefixes rồi nối thêm công cụ xuất theo yêu cầu và finish. "
        "Ưu tiên RSS cho chủ đề đã có feed, Google News cho từ khóa tùy ý, Hybrid nếu cần thêm nguồn độc lập. "
        "Chọn crawl_article chỉ khi cần bằng chứng từ bài gốc. Chỉ chọn generate_audio cho podcast và "
        "generate_video cho video. Giữ chủ đề, định dạng và số lượng nếu đã nêu rõ.",
        {"goal": goal, "suggested": baseline, "allowed_prefixes": allowed_prefixes},
        valid,
    )
    return {**(plan or baseline), "origin": "AI" if plan else "quy tắc"}


def run_controller(goal, log, voice=None, *, research=None, keyword=None, output=None, preview=False):
    goal = goal.strip()[:800]
    if not goal:
        raise ValueError("Cần nhập mục tiêu.")
    ai = AIProvider(log, live=bool(research and research.live))
    log("Goal", goal)
    if research:
        ai.require_free_project()
    plan = plan_for(goal, ai, research, keyword, output)
    log("Generated Plan", plan)
    folder = new_run("task15")
    news, editor = NewsAgent(ai, log), EditorAgent(ai, log)
    topic, expected = plan["topic"], plan["count"]
    media = [tool for tool in plan["tools"] if tool in MEDIA_STEPS]
    first_steps = [tool for tool in plan["tools"] if tool not in MEDIA_STEPS and tool != "finish"]
    agent = ResearchAgent(ai, log, replace(research, count=expected)) if research else None
    state = {"articles": [], "selected": [], "repair": "", "repairs": 0, "files": {}, "warnings": []}

    def collect_news():
        state["articles"] += news.collect(topic, backup=state["repair"] == "research")
        return f"{len(state['articles'])} bài trong tập ứng viên"

    def filter_news():
        state["selected"] = news.filter(topic, state["articles"], limit=expected)
        return f"{len(state['selected'])} bài đã chọn"

    def acquire(mode):
        state["source_mode"] = mode
        state["articles"] += agent.collect(topic, mode, supplemental=state["repair"] == "research")
        return f"{len(state['articles'])} mục ứng viên · {mode}"

    def verify_sources():
        state["selected"] = agent.select(topic, state["articles"])
        return f"{len(state['selected'])} tin có đường dẫn nguồn"

    def read_public_articles():
        # Select and measure the evidence before reading only incomplete public articles.
        state["selected"] = agent.select(topic, state["articles"], crawl=True)
        enriched = {item["url"]: item for item in state["selected"]}
        state["articles"] = [enriched.get(item["url"], item) for item in state["articles"]]
        return f"Đã xem xét độ đầy đủ của {len(state['selected'])} tin"

    def evaluate_research():
        dates = sum(item["date_verified"] for item in state["selected"])
        evidence = sum(item["research_status"] == "collected" for item in state["selected"])
        return f"{dates} tin có ngày nguồn · {evidence} tin có nội dung ngoài tiêu đề"

    def edit_news():
        feedback = "Viết lại phần còn thiếu dựa trên nguồn. Giữ nguyên dữ kiện nguồn." if state["repair"] == "edit" else ""
        state["edition"] = editor.edit(topic, state["selected"], feedback, language=research.language if research else "vi")
        if research:
            state["edition"]["research"] = {"mode": state["source_mode"], "days": research.days,
                                             "language": research.language, "queries": list(agent.queries),
                                             "require_content": research.require_content}
        return f"{len(state['edition']['items'])} bài đã biên tập"

    def evaluate_quality():
        state["quality"] = evaluate(state["edition"], expected)
        log("Evaluation Score", f"{state['quality']['score']}/100")
        return state["quality"]["checks"]

    def generate_audio():
        from services.audio_service import make_audio
        path, _ = make_audio(state["edition"], folder, voice)
        state["files"]["generate_audio"] = path.name
        return path.name

    def generate_video():
        from services.audio_service import make_audio
        from services.video_service import make_video
        _, tracks = make_audio(state["edition"], folder, voice)
        path = make_video(state["edition"], folder, tracks)
        state["files"]["generate_video"] = path.name
        return path.name

    def finish():
        quality = evaluate(state["edition"], expected, media, state["files"])
        if media:
            log("Evaluation Score", f"Sau xuất media: {quality['score']}/100")
        if quality["score"] < quality["threshold"] or not all(quality["checks"].values()):
            missing = ", ".join(check for check, passed in quality["checks"].items() if not passed)
            state["warnings"].append(f"Tiêu chí chưa đạt: {missing}.")
        return "Kết quả đã được tổng hợp"

    registry = {
        "collect_news": collect_news, "filter_news": filter_news, "edit_news": edit_news,
        "search_rss": lambda: acquire("rss"), "search_google_news": lambda: acquire("google-news"),
        "research_web": lambda: acquire("hybrid"), "crawl_article": read_public_articles,
        "verify_sources": verify_sources, "evaluate_research": evaluate_research,
        "evaluate_quality": evaluate_quality, "generate_audio": generate_audio,
        "generate_video": generate_video, "finish": finish,
    }

    def execute(names):
        for name in names:
            log("Selected Tool", name)
            if name in MEDIA_STEPS and not has_media_evidence(state["edition"]):
                state["warnings"].append(f"Bỏ qua {name} vì thiếu nội dung nguồn để tạo media.")
                log("Execution Result", state["warnings"][-1])
                continue
            try:
                result = registry[name]()
            except (RuntimeError, OSError) as error:
                if name not in MEDIA_STEPS:
                    raise
                result = str(error)
                state["warnings"].append(f"{name}: {result}")
            log("Execution Result", result)

    if research:
        log("Decision", f"Chọn {first_steps[0]} theo từ khóa, nguồn và quyền đọc bài công khai đã cấu hình.")
    execute(first_steps)
    quality = state["quality"]
    checks = quality["checks"]
    if not checks["count"] or not checks["sources"] or not checks["relevance"] or not checks["unique"] or (
        research and not checks.get("research_evidence", True)
    ):
        decision = "research"
    elif quality["score"] < 80 or not checks["edited"] or not checks["format"]:
        decision = "edit"
    else:
        decision = "continue"
    if decision != "continue":
        reflection = ai.ask(
            'Dựa vào các phép kiểm tra để chọn hành động sửa phù hợp. '
            'research khi cần thêm nguồn, edit khi cần biên tập lại, limit khi RSS thiếu căn cứ. '
            'Trả {"action":"research|edit|limit"}.',
            {"checks": checks, "score": quality["score"], "suggested": decision},
            lambda value: isinstance(value, dict) and value.get("action") in (decision, "limit"),
        )
        decision = reflection["action"] if reflection else decision
    log("Decision", {"action": decision, "checks": checks})
    if decision in {"research", "edit"}:
        state["repair"] = decision
        state["repairs"] = 1
        steps = [step for step in first_steps if step != "crawl_article"] if decision == "research" else first_steps[-2:]
        if decision == "research" and research and research.mode == "auto" and state["source_mode"] != "hybrid":
            steps[0] = "research_web"
        log("Replanning", steps)
        execute(steps)
    elif decision == "limit":
        state["warnings"].append("Nguồn thiếu dữ liệu. Trả về phần có thể xử lý.")
    requested_media = list(media)
    if preview and media:
        log("Decision", "Đã chuẩn bị nguồn để xem trước. Media sẽ tạo khi được xác nhận.")
        media = []
    if research:
        state["edition"]["research"]["quality"] = evaluate(state["edition"], expected)
        state["edition"]["ai_calls"] = ai.calls
    execute(media + ["finish"])
    result = {
        "goal": goal, "plan": plan, "edition": state["edition"], "repairs": state["repairs"],
        "quality": evaluate(state["edition"], expected, media, state["files"]),
        "warnings": state["warnings"], "files": state["files"],
        "preview_media": requested_media if preview else [],
        "folder": folder.name, "ai_calls": ai.calls, "ai_origins": sorted(ai.origins),
        "created_at": timestamp(),
    }
    log("Final Result", f"{folder.name} | {len(state['edition']['items'])} tin | {result['quality']['score']}/100")
    write_json(folder / "news.json", state["edition"])
    write_json(folder / "result.json", result)
    write_json(folder / "execution_log.json", log.entries)
    return result
