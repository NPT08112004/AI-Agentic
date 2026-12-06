import streamlit as st

from agents.research_agent import ResearchAgent
from core.ai_provider import AIProvider
from core.research_options import LANGUAGES, ResearchOptions
from core.storage import RunLog
from studio_ui import detail_list, safe

SOURCES = {
    "google-news": "Google Tin tức", "hybrid": "Google và các báo", "rss": "Nguồn từ các báo",
    "legacy": "Nguồn có sẵn", "auto": "Tự chọn nguồn", "grounding": "Tra cứu với Gemini",
}
OUTPUTS = {"text": "Bản tin văn bản", "audio": "Podcast", "video": "Video", "both": "Video và podcast"}


def research_controls(key, fallback_topic="", *, auto=False, grounding=False, collect_keyword=True):
    keyword = st.text_input("Chủ đề", value=fallback_topic, max_chars=120, key=f"{key}_keyword",
                            placeholder="Ví dụ: Trí tuệ nhân tạo") if collect_keyword else fallback_topic
    with st.expander("Tùy chọn tìm tin"):
        if not collect_keyword:
            keyword = st.text_input("Chủ đề riêng (không bắt buộc)", max_chars=120, key=f"{key}_keyword",
                                    placeholder="Để trống để dùng chủ đề trong yêu cầu")
        choices = ["hybrid", "google-news", "rss", "legacy"]
        if auto:
            choices.insert(0, "auto")
        if grounding:
            choices.append("grounding")
        mode = st.selectbox("Tìm tin từ", choices, format_func=SOURCES.get, key=f"{key}_source")
        if mode == "legacy":
            return keyword.strip(), None, mode
        days = st.number_input("Tìm trong số ngày gần nhất", 1, 365, 7, key=f"{key}_days")
        count = st.number_input("Số tin tối đa", 1, 5, 5, key=f"{key}_count")
        lang = st.selectbox("Ngôn ngữ", tuple(LANGUAGES), format_func=LANGUAGES.get, key=f"{key}_language")
        require_content = st.checkbox("Chỉ chọn tin có nội dung", True, key=f"{key}_require_content")
        crawl = mode in {"hybrid", "auto", "rss"} and st.checkbox("Đọc thêm từ bài gốc", True, key=f"{key}_crawl")
        if mode == "grounding":
            st.caption("Kết quả Gemini hiển thị ở trang này. Để lưu hoặc tạo video, chọn Google Tin tức.")
        source = "google-news" if mode == "grounding" else mode
        live = source in {"google-news", "hybrid", "auto", "rss"}
        return keyword.strip(), ResearchOptions(
            source, days, count, lang, crawl, live=live, require_content=require_content,
        ), mode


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
    research = edition.get("research")
    if not research:
        return
    quality = research.get("quality", {})
    with st.expander("Chi tiết tìm tin và nguồn tham khảo"):
        detail_list((
            ("Nguồn", SOURCES.get(research["mode"], research["mode"])), ("Khoảng thời gian", f"{research['days']} ngày"),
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
            date = item.get("published_at") or "Chưa xác minh ngày"
            date_source = {"rss": "ngày theo RSS", "publisher": "ngày theo nhà xuất bản"}.get(item.get("date_source"))
            content_type = {"full_article": "Nội dung đầy đủ do nguồn công bố", "partial_article": "Một phần bài gốc",
                            "rss_snippet": "Dữ liệu RSS"}.get(item.get("content_type"), "")
            st.caption(" · ".join(part for part in (
                status.get(item["verification_status"], item["verification_status"]),
                content_type, date, date_source,
            ) if part))
            for fact in item.get("key_facts", []):
                st.text(fact["text"])
            references = [{"name": item["source_name"], "url": item["source_url"]}, *item.get("related_sources", [])]
            if not item.get("demo"):
                st.html(" · ".join(f'<a href="{safe(r["url"])}" target="_blank" rel="noopener noreferrer">{safe(r["name"])} ↗</a>'
                                   for r in references))
