from collections import Counter
from datetime import datetime

import streamlit as st

from core.ai_provider import AIProvider
from core.rss_service import FEEDS, TOPICS
from core.storage import OUTPUTS, ROOT, RunLog, read_json
from scripts import task13, task14
from studio_pages import agentic_page, media_page
from studio_research import research_controls, show_grounded_research, show_research
from studio_ui import (
    MODES, PAGES, chip, detail_list, display_time, empty, heading, latest_saved, log_view,
    run_action, safe, section, show_news, stat,
)

st.set_page_config(page_title="AI News Studio", page_icon=":material/podcasts:", layout="wide")
st.html(ROOT / "assets" / "studio.css")


def navigate(page):
    st.session_state.studio_navigation = page


def overview(provider):
    mode, tone = MODES[provider.mode]
    st.html(
        '<section class="studio-hero"><div>'
        '<span class="studio-eyebrow">Bản tin tự động</span>'
        '<h1>AI <span>News Studio</span></h1>'
        '<p>Chọn tin từ RSS, biên tập theo chủ đề và xuất podcast hoặc video dọc.</p>'
        '</div><div class="studio-flow" aria-label="Quy trình bản tin">'
        '<div><span>01</span> Thu thập RSS</div><div><span>02</span> Biên tập</div>'
        '<div><span>03</span> Kiểm tra</div><div><span>04</span> Xuất media</div>'
        '</div></section>'
    )

    paths = [OUTPUTS / "task13_result.json", *OUTPUTS.glob("task*/news.json")]
    urls = set()
    for path in paths:
        edition = read_json(path, {})
        if not edition.get("demo"):
            urls.update(item["url"] for item in edition.get("items", []) if item.get("url"))
    columns = st.columns(3)
    with columns[0]:
        stat("Tin RSS đã xử lý", len(urls), "Tin thật đã lưu", "cyan")
    with columns[1]:
        stat("Video đã tạo", len(list(OUTPUTS.glob("task*/video.mp4"))), "File MP4 đã lưu", "violet")
    with columns[2]:
        stat("Podcast đã tạo", len(list(OUTPUTS.glob("task*/podcast.mp3"))), "File MP3 đã lưu", "green")

    section("Chọn nhiệm vụ để bắt đầu")
    cards = (
        ("13", "AI Agents", "Chọn chủ đề và xem hai agent phối hợp làm bản tin.", "cyan", ":material/rss_feed:"),
        ("14", "Automation", "Cấu hình lịch và theo dõi các lượt xử lý tin mới.", "green", ":material/schedule:"),
        ("15", "Agentic AI", "Giao mục tiêu, xem kế hoạch và từng bước thực thi.", "violet", ":material/account_tree:"),
        ("16", "Media Studio", "Xem, nghe và tải bản tin đã xuất.", "cyan", ":material/movie:"),
    )
    for column, card, page in zip(st.columns(4), cards, PAGES[1:]):
        number, title, detail, color, icon = card
        with column, st.container(border=True, key=f"panel_home_{number}"):
            st.html(
                f'<div class="studio-section studio-task {color}"><span class="studio-eyebrow">Nhiệm vụ {number}</span>'
                f"<h2>{title}</h2><p>{detail}</p></div>"
            )
            st.button(f"Mở {title}", key=f"open_{number}", icon=icon, width="stretch",
                      on_click=navigate, args=(page,))

    modes = {
        "demo": "Google News mặc định đọc tin thật. Chọn RSS hiện tại để dùng chế độ mô phỏng.",
        "rules": "Lượt tiếp theo đọc RSS thật và biên tập theo quy tắc.",
        "gemini": "Kết quả phản hồi Gemini sẽ hiện trong nhật ký của lượt chạy.",
        "ollama": "Kết quả phản hồi Ollama sẽ hiện trong nhật ký của lượt chạy.",
    }
    with st.container(border=True, key="panel_current_mode"):
        st.html(chip(mode, tone))
        st.caption(modes[provider.mode])


def digest_page(provider):
    heading("Nhiệm vụ 13", "Bản tin theo chủ đề", "News Agent chọn tin từ RSS. Editor Agent biên tập và viết lời đọc.")
    keyword, options, mode = research_controls("digest", "Trí tuệ nhân tạo", grounding=True)
    if mode == "grounding":
        ai = show_grounded_research(keyword, options)
        if ai is None:
            return
        result = task13.run(keyword, ai.log, research=options, ai=ai)
        show_research(result)
        show_news(result)
        return
    left, center, right = st.columns([1.05, 2.65, 1.15], vertical_alignment="top")
    with left, st.container(border=True, key="panel_digest_controls"):
        section("Cấu hình bản tin")
        topic = keyword if options else st.selectbox("Chủ đề", TOPICS, index=1)
        st.caption("Chọn tối đa 5 tin phù hợp.")
        if topic:
            label = "Tìm tin trên Google News" if mode == "google-news" else (
                "Chạy Research và biên tập" if options else "Chạy hai agent"
            )
            run_action("task13", label,
                       lambda log: task13.run(topic, log, research=options), ":material/refresh:")
        else:
            st.info("Nhập từ khóa để bắt đầu.")
        if topic in FEEDS and mode in {"legacy", "rss"}:
            section("Nguồn theo chủ đề")
            detail_list((source, "RSS") for source, _url in FEEDS[topic])
        if provider.mode == "demo" and not (options and options.live):
            st.caption("Chế độ mô phỏng đọc tin mẫu theo chủ đề đã chọn.")
    result = st.session_state.get("task13")
    show_demo = provider.mode == "demo" and not (options and options.live)
    if result and (bool(result["demo"]) != show_demo or (
        options and result.get("research", {}).get("mode") != options.mode
    )):
        result = None
    saved = not result
    if saved:
        result, _ = latest_saved("task13", "news.json", show_demo, source=options.mode if options else None)
    entries = st.session_state.get("log_task13", [])
    with center:
        if result:
            section("Bản tin đã lưu" if saved else "Bản tin vừa tạo", result["topic"])
            show_research(result)
            show_news(result)
        else:
            section("Bản tin")
            empty("Chưa có bản tin", "Chọn chủ đề và bấm Chạy hai agent để xem danh sách tin.")
    with right:
        with st.container(border=True, key="panel_digest_sources"):
            section("Nguồn trong bản tin")
            if result and result["items"]:
                sources = Counter(item["source"] for item in result["items"])
                detail_list(sources.items())
            else:
                st.caption("Nguồn xuất hiện sau khi chọn được tin.")
        with st.container(border=True, key="panel_digest_pipeline"):
            section("Quy trình xử lý")
            detail_list((
                ("News Agent", f"{len(result['items'])} tin" if result else "Chờ chạy"),
                ("Editor Agent", result["editor"].capitalize() if result and result["items"] else "—"),
                ("Lượt gọi LLM", result["ai_calls"] if result else "—"),
            ))
            if result:
                st.caption("Tạo lúc " + display_time(result.get("created_at")))
            log_view(entries)


def automation_page():
    heading("Nhiệm vụ 14", "Bảng điều khiển lịch chạy", "Cấu hình tác vụ định kỳ và theo dõi kết quả từ nhật ký trên máy.")
    keyword, options, _ = research_controls("schedule", "Công nghệ")
    activity = st.container()
    results, settings = st.columns([2.5, 1.15], vertical_alignment="top")
    with settings, st.container(border=True, key="panel_schedule_controls"):
        section("Cấu hình lịch")
        topic = keyword if options else st.selectbox("Chủ đề", TOPICS)
        mode = st.radio("Kiểu lịch", ("Mỗi N phút", "Mỗi ngày"), horizontal=True)
        if mode == "Mỗi N phút":
            interval = st.number_input("Số phút", min_value=1, value=1, step=1)
            timing = f"--interval {interval}"
        else:
            at = st.time_input("Giờ chạy trên máy", value="08:00")
            timing = f"--at {at:%H:%M}"
        media = st.checkbox("Tạo thêm podcast và video")
        if topic:
            run_action("task14", "Chạy ngay một lần", lambda log: task14.run_once(topic, media, log, research=options),
                       ":material/play_arrow:")
        else:
            st.info("Nhập từ khóa để bắt đầu.")
        with st.expander("Lệnh chạy định kỳ", expanded=True):
            media_option = " --media" if media else ""
            source_options = ""
            if options:
                source_options = f" --source {options.mode} --count {options.count} --days {options.days} --language {options.language}"
                if not options.crawl:
                    source_options += " --no-crawl"
            # PowerShell single quotes preserve arbitrary topics literally.
            quoted = "'" + topic.replace("'", "''") + "'"
            st.code(f".\\.venv\\Scripts\\python.exe -m scripts.task14 --topic {quoted} {timing}{media_option}{source_options}",
                    language="powershell")
            st.caption("Mở terminal tại thư mục dự án và chạy lệnh. Lịch dừng khi terminal đóng.")

    records = task14.history()
    labels = {"ok": "Có tin mới", "no_new": "Không có tin mới", "error": "Có lỗi", "busy": "Đang xử lý"}
    count = Counter(record["status"] for record in records)
    finished = count["ok"] + count["no_new"]
    with activity:
        tiles = st.columns(4)
        with tiles[0]:
            stat("Lượt đã ghi nhận", len(records), "Từ lịch sử trên máy", "cyan")
        with tiles[1]:
            stat("Hoàn tất", finished, "Gồm lượt không có tin mới", "green")
        with tiles[2]:
            stat("Tin mới đã xử lý", sum(r["count"] for r in records if r["status"] == "ok"), "Từ các lượt thành công", "violet")
        with tiles[3]:
            stat("Lượt có lỗi", count["error"], "Theo nhật ký thực thi")
    with results, st.container(border=True, key="panel_schedule_history"):
        section("Hoạt động gần đây")
        if records:
            rows = [
                {"Chủ đề": row["topic"], "Trạng thái": labels.get(row["status"], row["status"]),
                 "Tin mới": row["count"], "Bắt đầu": display_time(row.get("started")),
                 "Kết thúc": display_time(row.get("finished"))} for row in records
            ]
            st.dataframe(rows, hide_index=True, width="stretch", height=min(470, 38 + len(rows) * 35))
        else:
            empty("Chưa có lịch sử", "Chạy ngay một lần hoặc khởi chạy lịch trong terminal.")
        result = st.session_state.get("task14") or (records[0] if records else None)
        if result:
            state = result["status"]
            st.html(chip(labels.get(state, state), "warn" if state == "error" else "green" if state == "ok" else "cyan"))
            if result.get("error"):
                st.error(result["error"])
        log_view(st.session_state.get("log_task14", []))


provider = AIProvider(RunLog(display=lambda _: None))
mode_label, mode_tone = MODES[provider.mode]
if provider.mode == "demo":
    mode_label = "Google News mặc định · Có chế độ mô phỏng"
st.html(
    '<header class="studio-brand"><div class="studio-lockup"><div class="studio-mark" aria-hidden="true">NS</div>'
    '<div><strong>AI News Studio</strong><small>Không gian làm bản tin</small></div></div>'
    f'{chip(mode_label, mode_tone)}</header>'
)
page = st.radio("Điều hướng", PAGES, horizontal=True, label_visibility="collapsed", key="studio_navigation")

if page == PAGES[0]:
    overview(provider)
elif page == PAGES[1]:
    digest_page(provider)
elif page == PAGES[2]:
    automation_page()
elif page == PAGES[3]:
    agentic_page(provider)
else:
    media_page()
