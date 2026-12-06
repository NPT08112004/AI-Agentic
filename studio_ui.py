from datetime import datetime
from html import escape

import streamlit as st

from core.rss_service import canonical_url
from core.storage import OUTPUTS, RunLog, read_json

PAGES = ("Trang chủ", "Đọc tin", "Lên lịch", "Trợ lý", "Video & podcast")
TOOLS = {
    "search_rss": "Tìm theo nguồn RSS",
    "search_google_news": "Tìm trên Google News RSS",
    "research_web": "Kết hợp Google News và RSS",
    "crawl_article": "Tham khảo bài công khai",
    "verify_sources": "Đối chiếu nguồn và ngày",
    "evaluate_research": "Đánh giá dữ liệu nghiên cứu",
    "collect_news": "Thu thập tin RSS",
    "filter_news": "Lọc và chọn tin",
    "edit_news": "Biên tập bản tin",
    "evaluate_quality": "Đánh giá chất lượng",
    "generate_audio": "Tạo podcast",
    "generate_video": "Tạo video",
    "finish": "Tổng hợp kết quả",
}
CHECKS = {
    "count": "Số lượng tin", "relevance": "Độ liên quan", "unique": "Tin không trùng",
    "sources": "Đường dẫn nguồn", "edited": "Nội dung biên tập", "format": "Định dạng đầu ra",
    "research_relevance": "Khớp từ khóa", "research_dates": "Ngày từ nguồn", "research_evidence": "Bằng chứng nguồn",
}


def safe(value):
    return escape(str(value), quote=True)


def display_time(value, pattern="%d/%m/%Y · %H:%M"):
    try:
        return datetime.fromisoformat(value).astimezone().strftime(pattern)
    except (ValueError, TypeError):
        return "—"


def chip(value, tone="cyan"):
    return f'<span class="studio-chip {tone}">{safe(value)}</span>'


def section(title, detail="", extra=""):
    st.html(
        f'<div class="studio-section {extra}"><h2>{safe(title)}</h2>'
        + (f"<p>{safe(detail)}</p>" if detail else "") + "</div>"
    )


def heading(context, title, description):
    st.html(
        '<div class="studio-heading">' + (f'<span class="studio-eyebrow">{safe(context)}</span>' if context else "")
        + f"<h1>{safe(title)}</h1><p>{safe(description)}</p></div>"
    )


def detail_list(rows):
    st.html('<ul class="studio-list">' + "".join(
        f"<li><span>{safe(label)}</span><strong>{safe(value)}</strong></li>" for label, value in rows
    ) + "</ul>")


def empty(title, detail):
    st.html(f'<div class="studio-empty"><strong>{safe(title)}</strong><p>{safe(detail)}</p></div>')


def run_action(key, label, action, icon, *, progress="Đang xử lý…", disabled=False, button_type="primary"):
    if not st.button(label, key=f"start_{key}", type=button_type, icon=icon, width="stretch", disabled=disabled):
        return None
    with st.status(progress, expanded=False) as status:
        latest = st.empty()
        log = RunLog(display=latest.text)
        try:
            result = action(log)
        except Exception as error:
            st.text(str(error))
            status.update(label="Chưa hoàn tất. Mở để xem chi tiết hoặc thử lại.", state="error")
            return None
        st.session_state[key] = result
        st.session_state[f"log_{key}"] = log.entries
        failed = bool(result.get("error") or result.get("status") == "error")
        status.update(label="Chưa hoàn tất. Mở để xem chi tiết." if failed else "Đã hoàn tất",
                      state="error" if failed else "complete", expanded=False)
        return result


def log_view(entries, label="Nhật ký hành động"):
    if not entries:
        return
    with st.expander(label):
        st.html('<div class="studio-log">' + "".join(
            f"<div><time>{safe(display_time(entry.get('time'), '%H:%M:%S'))}</time>"
            f"<strong>{safe(entry['event'])}</strong> · {safe(entry['message'])}</div>"
            for entry in entries
        ) + "</div>")


def latest_saved(task, name, demo, source=None, *, require_content=False):
    for folder in sorted(OUTPUTS.glob(f"{task}_*"), reverse=True):
        result = read_json(folder / name, {})
        edition = result.get("edition", result)
        if result and bool(edition.get("demo")) == demo:
            research = edition.get("research", {})
            if (source is None or research.get("mode") == source) and (
                not require_content or research.get("require_content")
            ):
                return result, folder
    return {}, None


def news_cards(items, edited):
    if not items:
        empty("Chưa tìm thấy tin đủ nội dung", "Thử từ khóa khác, thêm nguồn báo hoặc mở rộng khoảng thời gian tìm kiếm.")
        return
    cards = []
    for item in items:
        title = item.get("headline" if edited else "title")
        body = item.get("summary" if edited else "description") or "Nguồn chỉ cung cấp tiêu đề."
        posted = display_time(item.get("published"), "%d/%m · %H:%M") if item.get("published") else ""
        url = canonical_url(item.get("url", ""))
        link = f'<a href="{safe(url)}" target="_blank" rel="noopener noreferrer">Đọc bài gốc ↗</a>' if url and not item.get("demo") else ""
        details = ""
        if edited:
            content = item.get("content") or item.get("description")
            points = item.get("main_points", [])
            if points:
                lead = f"<p>{safe(body)}</p>" if body not in points else ""
                body = lead + '<strong class="studio-points-label">Ý chính</strong><ul class="studio-points">' + "".join(
                    f"<li>{safe(point)}</li>" for point in points
                ) + "</ul>"
            else:
                body = f"<p>{safe(body)}</p>"
            if content:
                details = (
                    '<details class="studio-article-details"><summary>Nội dung bản tin</summary>'
                    f"<p>{safe(content)}</p></details>"
                )
        else:
            body = f"<p>{safe(body)}</p>"
        cards.append(
            '<article class="studio-news">'
            f'<div class="studio-news-meta"><strong>{safe(item["source"])}</strong><span>{safe(posted)}</span></div>'
            f"<h3>{safe(title)}</h3>{body}{details}{link}</article>"
        )
    st.html("".join(cards))


def show_news(edition):
    if edition.get("demo"):
        st.html(chip("Tin mô phỏng", "violet"))
    news_cards(edition["items"], edited=True)
    if edition["items"]:
        with st.expander("Xem bài gốc và lời đọc"):
            sources, scripts = st.tabs(["Thông tin gốc", "Lời đọc"])
            with sources:
                news_cards(edition["items"], edited=False)
            with scripts:
                for text in edition["podcast_script"]:
                    st.text(text)
                st.divider()
                st.text(edition["caption"] + "\n" + " ".join(edition["hashtags"]))


def trace_html(entries, plan=None, warnings=(), running=False):
    rows = []
    for entry in entries:
        event, message = entry["event"], entry["message"]
        if event == "Selected Tool":
            rows.append([message, entry["time"], "", "active"])
        elif event == "Execution Result" and rows and rows[-1][3] == "active":
            failed = any(str(warning).endswith(message) for warning in warnings)
            state = "warn" if failed or message.startswith("Bỏ qua") else "done"
            rows[-1][2:] = [message, state]
    if any(entry["event"] == "Replanning" for entry in entries):
        planned = []
    else:
        traced = {row[0] for row in rows}
        planned = [[tool, None, "", "pending"] for tool in (plan or {}).get("tools", []) if tool not in traced]
    if not rows and not planned:
        return ""
    labels = {"active": ("Đang chạy", "cyan"), "done": ("Đã thực hiện", "green"),
              "warn": ("Có lưu ý", "warn"), "pending": ("Chờ thực hiện", "")}
    html = []
    for tool, stamp, message, state in rows + planned:
        if state == "active" and not running:
            state = "warn"
        label, tone = labels[state]
        html.append(
            f'<li class="{state}"><span class="studio-dot"></span><article>'
            f'<div class="studio-trace-head"><strong>{safe(TOOLS.get(tool, tool))}</strong>'
            + (f'<time>{safe(display_time(stamp, "%H:%M:%S"))}</time>' if stamp else "") + chip(label, tone)
            + f"</div>{f'<p>{safe(message)}</p>' if message else ''}</article></li>"
        )
    return '<ol class="studio-trace">' + "".join(html) + "</ol>"
