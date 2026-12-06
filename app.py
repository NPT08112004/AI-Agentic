from collections import Counter
from datetime import datetime

import streamlit as st

from core.ai_provider import AIProvider
from core.rss_service import FEEDS, TOPICS
from core.storage import OUTPUTS, ROOT, RunLog, read_json
from scripts import task13, task14, task16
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
    with st.container(border=True):
        left, middle, right = st.columns(3)
        post = middle.checkbox("Tạo bài đăng", value=True, key="general_post")
        podcast = left.checkbox("Tạo podcast", value=True, key="general_audio")
        video = right.checkbox("Tạo video", value=True, key="general_video")
        shuffle = st.checkbox("Xáo thứ tự ứng viên hợp lệ", key="general_shuffle")
        output = {(True, True): "both", (True, False): "audio", (False, True): "video", (False, False): "text"}[podcast, video]
        run_action("general_run", "Tạo 5 bản tin tự động",
                   lambda log: task16.run(log=log, output=output, shuffle=shuffle, include_post=post),
                   ":material/play_arrow:")
        result = st.session_state.get("general_run")
        if result:
            folder = OUTPUTS / result["folder"]
            st.caption(result["folder"])
            if result.get("error"):
                st.warning(result["error"])
                if result["edition"]["ai_status"] == "edited":
                    retried = run_action("general_retry", "Thử lại bước xuất", lambda log: task16.retry_export(folder, None, log),
                                         ":material/refresh:")
                    if retried:
                        st.session_state.general_run = retried
                        st.rerun()
                elif result["edition"]["items"] and provider.mode in {"gemini", "ollama"}:
                    resumed = run_action("general_resume", "Thử lại bước biên tập",
                                         lambda log: task16.retry_export(folder, None, log, resume_edit=True),
                                         ":material/refresh:")
                    if resumed:
                        st.session_state.general_run = resumed
                        st.rerun()
            if result["edition"]["items"]:
                show_research(result["edition"])
            if (folder / "caption.txt").is_file():
                st.text_area("Bài đăng", (folder / "caption.txt").read_text(encoding="utf-8"), height=150)
            if output in {"audio", "both"} and (folder / "podcast.mp3").is_file():
                st.audio(str(folder / "podcast.mp3"))
            if output in {"video", "both"} and (folder / "video.mp4").is_file():
                st.video(str(folder / "video.mp4"))
            log_view(st.session_state.get("log_general_run", []))
        with st.expander("Trạng thái công cụ"):
            from services.audio_service import ffmpeg
            from services.publisher import facebook_config

            if st.button("Kiểm tra FFmpeg", key="general_check_ffmpeg"):
                try:
                    ffmpeg("-version", cwd=ROOT)
                    st.session_state.general_ffmpeg = "Đã chạy lệnh kiểm tra"
                except RuntimeError as error:
                    st.session_state.general_ffmpeg = str(error)
            st.write({
                "Google News RSS": "Không cần API Key · kết nối ghi theo lượt chạy",
                "Research Crawler": "Không cần API Key · xem nhật ký nguồn",
                "Ollama": provider.ollama_status,
                "Gemini": provider.gemini_status,
                "Edge TTS": "Không cần API Key · kiểm tra khi tạo podcast",
                "FFmpeg": st.session_state.get("general_ffmpeg", "Chưa kiểm tra"),
                "Facebook Publisher": "Đã cấu hình · yêu cầu xác nhận" if all(facebook_config()) else "Thiếu cấu hình",
            })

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
        general = st.checkbox("Tự chọn tin mới", value=True)
        topic = None if general else (keyword if options else st.selectbox("Chủ đề", TOPICS))
        mode = st.radio("Kiểu lịch", ("Mỗi N phút", "Mỗi ngày"), horizontal=True)
        if mode == "Mỗi N phút":
            interval = st.number_input("Số phút", min_value=1, value=1, step=1)
            timing = f"--interval {interval}"
        else:
            at = st.time_input("Giờ chạy trên máy", value="08:00")
            timing = f"--at {at:%H:%M}"
        output = st.selectbox("Sản phẩm", ("text", "audio", "video", "both"),
                              format_func={"text": "Bài đăng", "audio": "Bài đăng và podcast",
                                           "video": "Bài đăng và video", "both": "Bài đăng, podcast và video"}.get)
        if topic or general:
            run_action("task14", "Chạy ngay một lần",
                       lambda log: task14.run_once(topic, log=log, research=None if general else options, output=output),
                       ":material/play_arrow:")
        else:
            st.info("Nhập từ khóa để bắt đầu.")
        with st.expander("Lệnh chạy định kỳ", expanded=True):
            source_options = ""
            if options and not general:
                source_options = f" --source {options.mode} --count {options.count} --days {options.days} --language {options.language}"
                if not options.crawl:
                    source_options += " --no-crawl"
            # PowerShell single quotes preserve arbitrary topics literally.
            topic_option = " --topic '" + (topic or "").replace("'", "''") + "'" if not general else ""
            st.code(f".\\.venv\\Scripts\\python.exe -m scripts.task14{topic_option} {timing} --output {output}{source_options}",
                    language="powershell")
            st.caption("Mở terminal tại thư mục dự án và chạy lệnh. Lịch dừng khi terminal đóng.")

    records = task14.history()
    labels = {"ok": "Đã xuất", "no_new": "Không có tin mới", "error": "Có lỗi", "busy": "Đang xử lý",
              "ai_blocked": "Chưa có biên tập AI", "media_failed": "Xuất media thất bại",
              "fact_blocked": "Cần rà dữ kiện"}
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
        recent_stage = next(iter(sorted(OUTPUTS.glob("task14_*/stage_status.json"), reverse=True)), None)
        if recent_stage:
            stage = read_json(recent_stage, {})
            st.caption(f"Lần ghi trạng thái gần nhất · {stage.get('run_id', '')} · "
                       f"{stage.get('current_stage', '')} · {stage.get('status', '')}")
        last_success = next((row for row in records if row["status"] == "ok"), None)
        if last_success:
            st.caption("Lượt xuất thành công gần nhất · " + display_time(last_success.get("finished")))
        if records:
            rows = [
                {"Chủ đề": row["topic"], "Trạng thái": labels.get(row["status"], row["status"]),
                 "Run ID": row.get("run_id", "—"), "Giai đoạn": row.get("last_stage", "—"),
                 "Tin mới": row["count"], "Trigger": display_time(row.get("trigger_at", row.get("started"))),
                 "Bắt đầu": display_time(row.get("started")),
                 "Kết thúc": display_time(row.get("finished"))} for row in records
            ]
            st.dataframe(rows, hide_index=True, width="stretch", height=min(470, 38 + len(rows) * 35))
        else:
            empty("Chưa có lịch sử", "Chạy ngay một lần hoặc khởi chạy lịch trong terminal.")
        result = st.session_state.get("task14") or (records[0] if records else None)
        if result:
            state = result["status"]
            error = result.get("error") or result.get("ai_error") or result.get("media_error")
            st.html(chip(labels.get(state, state), "warn" if error else "green" if state == "ok" else "cyan"))
            if error:
                st.error(error)
            if state in {"ai_blocked", "media_failed", "fact_blocked"} and result.get("run_id"):
                folder = OUTPUTS / result["run_id"]
                if folder.parent == OUTPUTS and (folder / "news.json").is_file():
                    needs_ai = state in {"ai_blocked", "fact_blocked"}
                    if st.session_state.get("automation_retry", {}).get("folder") == folder.name:
                        st.caption(st.session_state.automation_retry["status"])
                    run_action("automation_retry", "Tiếp tục lượt đã lưu",
                               lambda log: task16.retry_export(folder, None, log, resume_edit=needs_ai),
                               ":material/refresh:")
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
