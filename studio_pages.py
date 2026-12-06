import streamlit as st

from core.agentic_controller import run_controller
from core.pipeline import build_edition
from core.quality_checker import can_export_headline_digest
from core.storage import OUTPUTS, RunLog, read_json
from scripts import task16
from services.audio_service import ENGLISH_VOICE, VOICES
from services.publisher import facebook_config, publish_facebook
from studio_research import OUTPUTS as MEDIA_FORMATS, research_controls, show_research
from studio_ui import (
    CHECKS, chip, detail_list, display_time, empty, heading, latest_saved, log_view,
    run_action, section, show_news, trace_html,
)

VOICE_LABELS = {"vi-VN-NamMinhNeural": "Nam Minh", "vi-VN-HoaiMyNeural": "Hoài My", ENGLISH_VOICE: "Aria"}


def agentic_page(provider):
    heading("", "Giao việc cho trợ lý", "Nói cho trợ lý biết bạn muốn nhận bản tin dưới dạng nào.")
    with st.container(border=True, key="panel_goal"):
        goal = st.text_area("Bạn muốn trợ lý làm gì?", "Tìm 5 tin mới về trí tuệ nhân tạo và tóm tắt",
                            max_chars=800, height=100)
        keyword, options, _ = research_controls("agentic", auto=True, collect_keyword=False)
        destination = st.selectbox("Tôi muốn nhận", [None, *MEDIA_FORMATS],
                                   format_func=lambda item: MEDIA_FORMATS.get(item, "Theo yêu cầu đã nhập"))
        run_action("task15", "Nhờ trợ lý làm", lambda log: run_controller(
            goal, log, research=options, keyword=keyword or None, output=destination, preview=bool(options)
        ), ":material/play_arrow:", disabled=not goal.strip(), progress="Trợ lý đang chuẩn bị bản tin…")

    result = st.session_state.get("task15")
    entries = st.session_state.get("log_task15", [])
    show_demo = provider.mode == "demo" and not (options and options.live)
    source = options.mode if options and options.mode != "auto" else None
    require_content = bool(options and options.require_content)
    saved_research = result["edition"].get("research", {}) if result else {}
    if result and (
        bool(result["edition"].get("demo")) != show_demo
        or (source and saved_research.get("mode") != source)
        or (require_content and not saved_research.get("require_content"))
    ):
        result, entries = None, []
    saved = not result
    if saved:
        result, folder = latest_saved("task15", "result.json", show_demo, source=source,
                                      require_content=require_content)
        if folder:
            entries = read_json(folder / "execution_log.json", [])
    if not result:
        empty("Chưa có kết quả", "Nhập yêu cầu và bấm Nhờ trợ lý làm để bắt đầu.")
        return

    edition = result["edition"]
    requested = result.get("preview_media", [])
    section("Kết quả đã lưu" if saved else "Kết quả của trợ lý", f"{edition['topic']} · {len(edition['items'])} tin")
    folder = OUTPUTS / result["folder"]
    if "generate_video" in result["files"] and (folder / "video.mp4").is_file():
        st.video(str(folder / "video.mp4"))
    if "generate_audio" in result["files"] and (folder / "podcast.mp3").is_file():
        st.audio(str(folder / "podcast.mp3"))
    show_news(edition)
    if requested and edition["items"]:
        formats = {"generate_audio": "audio", "generate_video": "video"}
        output = "both" if len(requested) == 2 else formats[requested[0]]
        exported = reviewed_export("task15_export", edition, None, output,
                                   f"Tạo {MEDIA_FORMATS[output].lower()}")
        if exported and not exported.get("error"):
            st.success("Đã xuất tệp. Mở Video & podcast để xem và tải.")

    with st.expander("Cách trợ lý thực hiện"):
        st.text(result["goal"])
        quality = result["quality"]
        detail_list((
            ("Cách lập kế hoạch", result["plan"]["origin"]),
            ("Điểm kiểm tra", f"{quality['score']}/100"),
            ("Số lần chỉnh lại", result["repairs"]),
            ("Số lần gọi mô hình", result["ai_calls"]),
        ))
        detail_list((CHECKS.get(name, name), "Đạt" if passed else "Cần xem lại")
                    for name, passed in quality["checks"].items())
        timeline = trace_html(entries, plan=result["plan"], warnings=result["warnings"])
        if timeline:
            st.html(timeline)
        for warning in result["warnings"]:
            st.text(warning)
    show_research(edition)
    log_view(entries, "Nhật ký trợ lý")


def reviewed_export(key, edition, voice, output, label):
    headline_digest = output != "text" and can_export_headline_digest(edition)
    if headline_digest:
        st.caption("Nguồn chỉ cung cấp tiêu đề. Tệp sẽ đọc tiêu đề và nêu tên nguồn.")
    return run_action(key, label, lambda log: task16.export_edition(
        edition, voice, log, output=output, headline_digest=headline_digest
    ), ":material/download:", progress="Đang tạo tệp. Việc này có thể mất vài phút…")


def media_page():
    heading("", "Tạo video và podcast", "1. Chọn chủ đề   ·   2. Xem bản tin   ·   3. Tạo và tải tệp")
    with st.container(border=True, key="panel_media_controls"):
        topic, options, _ = research_controls("media", "Trí tuệ nhân tạo")
        output = st.radio("Bạn muốn tạo gì?", ["both", "audio", "video", "text"],
                          format_func=MEDIA_FORMATS.get, horizontal=True)
        with st.expander("Đổi giọng đọc"):
            voices = (ENGLISH_VOICE,) if options and options.language == "en" else VOICES
            voice = st.selectbox("Giọng đọc", voices, format_func=VOICE_LABELS.get)
        run_action("task16_preview", "Xem bản tin trước khi tạo",
                   lambda log: build_edition(topic, log, research=options),
                   ":material/search:", disabled=not topic, progress="Đang tìm tin cho bản tin…")

    created = None
    draft = st.session_state.get("task16_preview")
    expected = options.mode if options else None
    draft_research = draft.get("research", {}) if draft else {}
    if draft and draft_research.get("mode") == expected and not (
        options and (
            (options.live and draft.get("demo"))
            or (options.require_content and not draft_research.get("require_content"))
        )
    ):
        with st.container(border=True, key="panel_research_preview"):
            section("Bản tin để xem trước", f"{draft['topic']} · {len(draft['items'])} tin")
            show_news(draft)
            show_research(draft)
            if draft["items"]:
                language = draft.get("research", {}).get("language")
                export_voice = ENGLISH_VOICE if language == "en" else voice if voice in VOICES else VOICES[0]
                label = "Lưu bản tin văn bản" if output == "text" else f"Tạo {MEDIA_FORMATS[output].lower()}"
                created = reviewed_export("task16", draft, export_voice, output, label)
                if created and not created.get("error"):
                    st.success("Tệp đã sẵn sàng trong thư viện bên dưới.")

    media_library(created)


def media_library(created):
    runs = {}
    folders = [*OUTPUTS.glob("task16_*"), *OUTPUTS.glob("task14_*")]
    for folder in sorted(folders, key=lambda path: path.name.split("_", 1)[-1], reverse=True):
        edition = read_json(folder / "news.json", {})
        if edition and (folder.name.startswith("task16_") or edition.get("media_output") == "both"):
            runs[folder.name] = (folder, edition)
    section("Thư viện bản tin")
    if not runs:
        empty("Chưa có tệp đã lưu", "Tạo bản tin đầu tiên để xem và tải ở đây.")
        return

    next_run = created["folder"] if created else st.session_state.pop("studio_media_next_run", None)
    if next_run in runs:
        st.session_state.studio_media_run = next_run
    if st.session_state.get("studio_media_run") not in runs:
        preferred = [name for name, (_, edition) in runs.items() if not edition.get("demo")] or list(runs)
        default = next((name for name in preferred if (runs[name][0] / "video.mp4").is_file()), preferred[0])
        st.session_state.studio_media_run = default

    def run_label(name):
        path, edition = runs[name]
        filename = "Video" if (path / "video.mp4").is_file() else "Podcast" if (path / "podcast.mp3").is_file() else "Văn bản"
        origin = "Theo lịch · " if name.startswith("task14_") else ""
        return f"{origin}{edition['topic']} · {display_time(edition.get('created_at'), '%d/%m %H:%M')} · {filename}"

    selected = st.selectbox("Chọn bản tin đã lưu", list(runs), key="studio_media_run", format_func=run_label)
    folder, edition = runs[selected]
    video, podcast = folder / "video.mp4", folder / "podcast.mp3"
    preview, downloads = st.columns([1.4, 1], vertical_alignment="top")
    with preview, st.container(border=True, key="panel_preview"):
        section("Xem và nghe")
        if video.is_file():
            st.video(str(video))
        if podcast.is_file():
            st.audio(str(podcast))
        if not video.is_file() and not podcast.is_file():
            st.caption("Lượt này hiện có bản tin văn bản và danh sách nguồn.")
    with downloads, st.container(border=True, key="panel_exports"):
        section("Tải bản tin")
        if edition.get("demo"):
            st.html(chip("Tin mô phỏng", "violet"))
        if edition.get("media_kind") == "headline_digest":
            st.html(chip("Điểm tiêu đề", "violet"))
        current = st.session_state.get("task16", {})
        if current.get("folder") == selected and current.get("error"):
            st.warning("Chưa tạo xong tệp. Bạn có thể xem bản tin văn bản hoặc thử lại.")
        files = (
            ("video.mp4", "Tải video", "video/mp4"), ("podcast.mp3", "Tải podcast", "audio/mpeg"),
            ("caption.txt", "Tải nội dung bài đăng", "text/plain"), ("sources.txt", "Tải danh sách nguồn", "text/plain"),
        )
        for name, label, mime in files:
            path = folder / name
            if path.is_file():
                st.download_button(label, path.read_bytes(), file_name=name, mime=mime,
                                   icon=":material/download:", width="stretch", key=f"download_{name}",
                                   on_click="ignore")
        output = edition.get("media_output", "both")
        incomplete = (output in {"both", "video"} and not video.is_file()) or (
            output in {"both", "audio"} and not podcast.is_file()
        )
        if selected.startswith("task16_") and incomplete and edition["items"]:
            retry = reviewed_export("task16_retry", edition, None, output, "Thử tạo lại tệp")
            if retry and not retry.get("error"):
                st.session_state.studio_media_next_run = retry["folder"]
                st.rerun()
        if video.is_file():
            facebook_share(folder, selected)

    section("Nội dung bản tin", f"{len(edition['items'])} tin")
    show_news(edition)
    show_research(edition)
    log_view(read_json(folder / "execution_log.json", []), "Nhật ký tạo tệp")


def facebook_share(folder, selected):
    receipt = read_json(folder / "publish_result.json", {})
    if receipt.get("video_id"):
        st.success("Đã gửi lên Facebook.")
    elif receipt:
        st.warning("Kiểm tra Facebook để biết bài đã xuất hiện chưa.")
    elif all(facebook_config()) and (folder / "caption.txt").is_file():
        with st.expander("Đăng lên Facebook"):
            st.text((folder / "caption.txt").read_text(encoding="utf-8"))
            confirmed = st.checkbox("Tôi xác nhận đăng video và nội dung này", key=f"publish_{selected}")
            if st.button("Đăng lên Facebook Page", disabled=not confirmed):
                try:
                    publish_facebook(folder, confirmed, RunLog(display=st.text))
                except (RuntimeError, ValueError) as error:
                    st.error(str(error))
                else:
                    st.rerun()
