import streamlit as st

from core.ai_provider import AIProvider
from core.storage import ROOT, RunLog
from scripts import task13, task14
from services.local_scheduler import LocalScheduler
from studio_pages import agentic_page, media_page
from studio_research import research_controls, show_grounded_research, show_research
from studio_ui import (
    PAGES, chip, display_time, empty, heading, latest_saved, log_view,
    run_action, safe, section, show_news,
)

st.set_page_config(page_title="AI News Studio", page_icon=":material/podcasts:", layout="wide")
st.html(ROOT / "assets" / "studio.css")


def navigate(page):
    st.session_state.studio_navigation = page


def open_media(edition):
    st.session_state.task16_preview = edition
    st.session_state.media_keyword = edition["topic"]
    st.session_state.media_source = edition["research"]["mode"]
    st.session_state.media_require_content = edition["research"].get("require_content", False)
    navigate(PAGES[4])


def overview():
    st.html(
        '<section class="studio-hero"><div><h1>Bản tin theo chủ đề của bạn</h1>'
        '<p>Tìm tin mới, đọc bản tóm tắt hoặc tạo video và podcast từ các tin bạn chọn.</p></div></section>'
    )
    section("Bạn muốn làm gì?")
    cards = (
        ("read", "Đọc tin theo chủ đề", "Tìm tới 5 tin và mở bài gốc.", "Tìm tin", ":material/search:", PAGES[1]),
        ("make", "Tạo video và podcast", "Xem trước nội dung, chọn giọng đọc rồi tải tệp.", "Tạo bản tin", ":material/movie:", PAGES[4]),
        ("schedule", "Lên lịch bản tin", "Chọn giờ để ứng dụng tự tìm tin mới.", "Đặt lịch", ":material/calendar_today:", PAGES[2]),
        ("ask", "Giao việc cho trợ lý", "Mô tả bản tin bạn cần bằng lời của bạn.", "Giao việc", ":material/chat:", PAGES[3]),
    )
    for offset in (0, 2):
        for column, (key, title, text, button, icon, page) in zip(st.columns(2), cards[offset:offset + 2]):
            with column, st.container(border=True, key=f"panel_home_{key}"):
                section(title, text, extra="studio-task")
                st.button(button, key=f"open_{key}", type="primary" if key == "read" else "secondary",
                          icon=icon, width="stretch", on_click=navigate, args=(page,))


def digest_page(provider):
    heading("", "Đọc tin theo chủ đề", "Nhập chủ đề để xem tin mới và đường dẫn đến bài gốc.")
    with st.container(border=True, key="panel_digest_controls"):
        keyword, options, mode = research_controls("digest", "Trí tuệ nhân tạo", grounding=True)
        if mode == "grounding":
            ai = show_grounded_research(keyword, options)
            if ai is not None:
                result = task13.run(keyword, ai.log, research=options, ai=ai)
                show_news(result)
                show_research(result)
            return
        run_action("task13", "Tìm tin", lambda log: task13.run(keyword, log, research=options),
                   ":material/search:", progress="Đang tìm và tóm tắt tin…", disabled=not keyword)

    result = st.session_state.get("task13")
    show_demo = provider.mode == "demo" and not (options and options.live)
    if result and (bool(result["demo"]) != show_demo or (
        options and (
            result.get("research", {}).get("mode") != options.mode
            or (options.require_content and not result.get("research", {}).get("require_content"))
        )
    )):
        result = None
    saved = not result
    if saved:
        result, _ = latest_saved("task13", "news.json", show_demo, source=options.mode if options else None,
                                 require_content=bool(options and options.require_content))
    if not result:
        empty("Chưa có bản tin", "Chọn chủ đề và bấm Tìm tin để bắt đầu.")
        return
    items = result["items"]
    title = "Bản tin đã lưu" if saved else "Kết quả tìm tin"
    section(title, f"{result['topic']} · {len(items)} tin")
    if items and result.get("research", {}).get("mode") in {"google-news", "hybrid", "rss"}:
        st.button("Tạo video hoặc podcast từ các tin này", icon=":material/movie:", on_click=open_media, args=(result,))
    show_news(result)
    show_research(result)
    if not saved:
        log_view(st.session_state.get("log_task13", []), "Nhật ký tìm tin")


@st.cache_resource
def schedule_service():
    return LocalScheduler()


def schedule_state_label(row):
    if row.get("media_retry") and row["status"] == "ok":
        return "Đã xuất lại video và podcast"
    if row.get("media_status") == "pending":
        return "Đã lưu tin, chờ xuất lại"
    if row.get("media_status") == "ready":
        return "Đã lưu tin và xuất tệp"
    if row.get("media_status") == "skipped":
        return "Đã lưu bản tin văn bản"
    return {"ok": "Đã lưu tin mới", "no_new": "Chưa có tin mới", "error": "Chưa hoàn tất",
            "busy": "Đang xử lý"}.get(row["status"], row["status"])


@st.fragment(run_every=5)
def schedule_history(scheduler):
    state = scheduler.status()
    if st.session_state.get("schedule_button_active") != state["active"]:
        st.rerun()
    with st.container(border=True, key="panel_schedule_status"):
        section("Lịch đang dùng")
        if state["active"]:
            st.text(state["topic"])
            if state["stopping"]:
                st.info("Lịch sẽ dừng sau khi hoàn tất lượt đang chạy.")
            elif state["running"]:
                st.info("Đang chuẩn bị bản tin.")
            else:
                st.caption("Lần chạy tiếp theo · " + display_time(state["next_run"].isoformat()))
            if not state["stopping"] and st.button("Dừng lịch", icon=":material/stop:"):
                scheduler.stop()
                st.rerun()
        else:
            st.caption("Chưa có lịch đang chạy.")
        if state["error"]:
            st.warning(state["error"])

    with st.container(border=True, key="panel_schedule_history"):
        section("Lịch sử gần đây")
        records = task14.history()
        if not records:
            st.caption("Kết quả xuất hiện sau lượt chạy đầu tiên.")
            return
        for row in records[:4]:
            label = schedule_state_label(row)
            st.html(
                f'<article class="studio-history"><strong>{safe(row["topic"])}</strong>'
                f'<span>{safe(display_time(row.get("started")))} · {safe(row["count"])} tin mới</span>'
                f'{chip(label, "warn" if row["status"] == "error" else "green")}</article>'
            )
        with st.expander("Xem thêm lượt chạy"):
            st.dataframe([{
                "Chủ đề": row["topic"], "Kết quả": schedule_state_label(row), "Tin mới": row["count"],
                "Bắt đầu": display_time(row.get("started")), "Kết thúc": display_time(row.get("finished")),
            } for row in records], hide_index=True)

        log_view(st.session_state.get("log_task14", []), "Nhật ký của lượt vừa chạy")


def automation_page():
    heading("", "Lên lịch bản tin", "Chọn thời gian để ứng dụng tự tìm tin mới và chuẩn bị bản tin.")
    scheduler = schedule_service()
    settings, activity = st.columns([1.15, 1], vertical_alignment="top")
    with settings, st.container(border=True, key="panel_schedule_controls"):
        topic, options, _ = research_controls("schedule", "Công nghệ")
        cadence = st.radio("Tần suất", ("Mỗi ngày", "Cách vài phút"), horizontal=True)
        if cadence == "Mỗi ngày":
            at = st.time_input("Giờ chạy", value="08:00")
            clock_time, interval = f"{at:%H:%M}", None
            timing = f"--at {clock_time}"
        else:
            interval = st.number_input("Số phút giữa các lượt", min_value=1, value=15, step=1)
            clock_time = None
            timing = f"--interval {interval}"
        media = st.checkbox("Tạo thêm video và podcast")
        state = scheduler.status()
        st.session_state.schedule_button_active = state["active"]
        actions = st.columns(2)
        with actions[0]:
            if st.button("Bật lịch", key="enable_schedule", type="primary", icon=":material/calendar_today:",
                         width="stretch", disabled=not topic or state["active"]):
                def scheduled_job():
                    return task14.run_once(topic, media, RunLog(display=lambda _: None), research=options)

                if scheduler.start(topic, scheduled_job, interval=interval, at=clock_time):
                    st.rerun()
        with actions[1]:
            run_action("task14", "Chạy thử ngay", lambda log: task14.run_once(topic, media, log, research=options),
                       ":material/play_arrow:", disabled=not topic, progress="Đang chuẩn bị bản tin…",
                       button_type="secondary")
        st.caption("Giữ ứng dụng chạy trên máy để lịch tiếp tục hoạt động.")
        with st.expander("Tùy chọn chạy độc lập"):
            flags = " --media" if media else ""
            if options:
                flags += f" --source {options.mode} --count {options.count} --days {options.days} --language {options.language}"
                if not options.crawl:
                    flags += " --no-crawl"
                if options.require_content:
                    flags += " --require-content"
            quoted = "'" + topic.replace("'", "''") + "'"
            st.code(f".\\.venv\\Scripts\\python.exe -m scripts.task14 --topic {quoted} {timing}{flags}",
                    language="powershell")
    with activity:
        schedule_history(scheduler)


provider = AIProvider(RunLog(display=lambda _: None))
st.html(
    '<header class="studio-brand"><div class="studio-lockup"><div class="studio-mark" aria-hidden="true">NS</div>'
    '<strong>AI News Studio</strong></div></header>'
)
page = st.radio("Điều hướng", PAGES, horizontal=True, label_visibility="collapsed", key="studio_navigation")

if page == PAGES[0]:
    overview()
elif page == PAGES[1]:
    digest_page(provider)
elif page == PAGES[2]:
    automation_page()
elif page == PAGES[3]:
    agentic_page(provider)
else:
    media_page()
