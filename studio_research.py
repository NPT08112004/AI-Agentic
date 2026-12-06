import streamlit as st

from agents.research_agent import ResearchAgent
from core.ai_provider import AIProvider
from core.research_options import LANGUAGES, MODES, ResearchOptions
from core.storage import RunLog
from studio_ui import detail_list, safe

SOURCES = {"legacy": "RSS hiện tại", **MODES, "auto": "Tự chọn nguồn", "grounding": "AI Research · Google Search"}
OUTPUTS = {"text": "Bản tin văn bản", "audio": "Podcast", "video": "Video", "both": "Video và podcast"}


def research_controls(key, fallback_topic="", *, auto=False, grounding=False, collect_keyword=True):
    with st.expander("Nguồn và bộ lọc Research", expanded=key == "digest"):
        choices = ["legacy", *MODES, *(["auto"] if auto else []), *(["grounding"] if grounding else [])]
        mode = st.selectbox("Nguồn tìm kiếm", choices, index=choices.index("google-news"),
                            format_func=SOURCES.get, key=f"{key}_source")
        if mode == "legacy":
            return fallback_topic, None, mode
        keyword = st.text_input("Từ khóa", value=fallback_topic, max_chars=120, key=f"{key}_keyword") if collect_keyword else fallback_topic
        days = st.number_input("Số ngày gần nhất", 1, 365, 7, key=f"{key}_days")
        count = st.number_input("Số lượng tin", 1, 5, 5, key=f"{key}_count")
        lang = st.selectbox("Ngôn ngữ", tuple(LANGUAGES), format_func=LANGUAGES.get, key=f"{key}_language")
        crawl = mode in {"hybrid", "auto"} and st.checkbox("Đọc bài gốc công khai khi cần", True, key=f"{key}_crawl")
        if mode == "grounding":
            st.caption("Google Search Grounding hiển thị trực tiếp tại đây. Dùng Google News hoặc Hybrid để lưu và xuất media.")
        source = "google-news" if mode == "grounding" else mode
        live = source in {"google-news", "hybrid"}
        if live:
            st.caption("Truy vấn nguồn công khai mỗi lần chạy.")
        return keyword.strip(), ResearchOptions(source, days, count, lang, crawl, live=live), mode


def show_grounded_research(keyword, options):
    if not st.button("Tra cứu bằng Google Search", key="start_grounding", type="primary", disabled=not keyword):
        return None
    with st.status("Đang tra cứu Google Search", expanded=False) as status:
        ai = AIProvider(RunLog(display=st.text), live=options.live)
        view = ResearchAgent(ai, ai.log, options).grounded_lookup(keyword)
        status.update(label="Đã có kết quả" if view else "Google Search chưa khả dụng", state="complete")
    st.caption(f"Lượt gọi Gemini trong lần tra cứu · {ai.calls}")
    if not view:
        st.info("Đang chuyển sang Google News RSS.")
        return ai
    # The Google's associated Search Suggestions accompany the unchanged result in this response only.
    st.markdown(view["text"], unsafe_allow_html=False)
    st.html(view["search_suggestions"])
    st.html("<ul>" + "".join(
        f'<li><a href="{safe(source["url"])}" target="_blank" rel="noopener noreferrer">{safe(source["name"])}</a></li>'
        for source in view["sources"]
    ) + "</ul>")
    with st.expander("Truy vấn và liên kết bằng chứng"):
        st.json({key: view[key] for key in ("web_search_queries", "grounding_chunks", "grounding_supports")})
    return None


def show_research(edition):
    validation = edition.get("fact_validation")
    if validation:
        with st.expander(f"Kiểm tra dữ kiện · {validation['status']}"):
            counts = validation.get("counts", {})
            if counts:
                st.caption(f"{sum(counts.values())} lượt đối chiếu · {counts['supported']} có bằng chứng · "
                           f"{counts['contradicted']} mâu thuẫn · "
                           f"{counts['needs_review'] + counts['insufficient_evidence']} cần xem lại")
                rows = [row for row in validation["claims"] if row["validation_status"] != "supported"]
                if rows:
                    st.dataframe(rows, hide_index=True)
    research = edition.get("research")
    if not research:
        return
    quality = research.get("quality", {})
    with st.expander("Kết quả nghiên cứu và nguồn tham khảo", expanded=True):
        if any(item.get("event_id") for item in edition.get("items", [])):
            st.caption(f"{len(edition['items'])} sự kiện được chọn")
        events = research.get("events", {})
        if events:
            st.caption(f"{events['candidates']} ứng viên · {events['groups']} nhóm · {events['merged']} bài đã gộp")
        detail_list((
            ("Nguồn", "Tin tổng hợp" if research["mode"] == "general" else SOURCES.get(research["mode"], research["mode"])),
            ("Khoảng thời gian", f"{research['max_age_hours']} giờ" if "max_age_hours" in research else f"{research['days']} ngày"),
            ("Số lần gọi LLM", edition.get("ai_calls", "—")),
            ("Điểm kiểm tra", f"{quality['score']}/100" if quality else "—"),
        ))
        if quality:
            labels = {"research_relevance": "Khớp từ khóa", "research_dates": "Có ngày từ nguồn",
                      "research_evidence": "Đủ nội dung và bằng chứng"}
            detail_list((label, "Đạt" if quality["checks"][name] else "Cần xem lại")
                        for name, label in labels.items() if name in quality["checks"])
        if research.get("queries"):
            st.caption("Từ khóa tìm kiếm · " + " | ".join(research["queries"]))
        status = {"demo": "Mô phỏng", "headline_only": "Chỉ có tiêu đề", "rss_excerpt": "Trích đoạn RSS",
                  "publisher_excerpt": "Nội dung công khai từ bài gốc"}
        for item in edition["items"]:
            st.markdown(f"**{item['title']}**")
            if item.get("event_group_size", 1) > 1:
                st.caption(f"{item['event_group_size']} bài cùng sự kiện · Nguồn chính: {item['source']}")
            date = item.get("published_at") or "Chưa xác minh ngày"
            date_source = {"rss": "ngày theo RSS", "publisher": "ngày theo nhà xuất bản"}.get(item.get("date_source"))
            content_type = {"full_article": "Nội dung đầy đủ do nguồn công bố", "partial_article": "Một phần bài gốc",
                            "rss_snippet": "Dữ liệu RSS"}.get(item.get("content_type"), "")
            st.caption(" · ".join(part for part in (
                status.get(item["verification_status"], item["verification_status"]),
                content_type, date, date_source, item.get("author"),
                "Nội dung từ cache" if item.get("research_cached") else None,
            ) if part))
            for fact in item.get("key_facts", []):
                st.text(fact["text"])
            references = [{"name": item["source_name"], "url": item["source_url"]}, *item.get("related_sources", [])]
            if not item.get("demo"):
                st.html(" · ".join(f'<a href="{safe(r["url"])}" target="_blank" rel="noopener noreferrer">{safe(r["name"])} ↗</a>'
                                   for r in references))
