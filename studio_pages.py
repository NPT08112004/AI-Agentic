import streamlit as st

from agents.editor_agent import as_headline_digest, postcard_title
from core.agentic_controller import run_controller
from core.rss_service import TOPICS, canonical_url
from core.pipeline import build_edition
from core.quality_checker import can_export_headline_digest
from core.storage import OUTPUTS, RunLog, read_json
from scripts import task16
from services.audio_service import ENGLISH_VOICE, PIPER_VOICE, VOICES, piper_available
from services.publisher import INCOMPLETE, READY, facebook_config, publish_facebook
from studio_ui import (
    CHECKS, TOOLS, chip, detail_list, display_time, empty, heading, latest_saved, log_view,
    run_action, safe, section, show_news, stat, trace_html,
)

from studio_research import OUTPUTS as MEDIA_FORMATS, research_controls, show_research

VOICE_LABELS = {"vi-VN-NamMinhNeural": "Nam Minh", "vi-VN-HoaiMyNeural": "Hoài My", ENGLISH_VOICE: "Aria",
                PIPER_VOICE: "Tiếng Việt cục bộ (Piper)"}


def agentic_page(provider):
    heading("Nhiệm vụ 15", "Theo dõi thực thi agent", "Nhập mục tiêu để xem công cụ được chọn, dòng thời gian và kết quả đánh giá.")
    keyword, options, _ = research_controls("agentic", auto=True, collect_keyword=False)
    if options:
        keyword = st.text_input("Từ khóa nghiên cứu (tùy chọn)", max_chars=120,
                                placeholder="Lấy từ mục tiêu nếu để trống").strip()
    destination = st.selectbox("Định dạng đầu ra", [None, *MEDIA_FORMATS],
                               format_func=lambda item: MEDIA_FORMATS.get(item, "Theo mục tiêu")) if options else None
    with st.container(border=True, key="panel_goal"):
        goal_col, action_col = st.columns([2.8, 1], vertical_alignment="center")
        with goal_col:
            goal = st.text_area("Mục tiêu", "Thu thập 5 tin AI và tạo bản tin văn bản", max_chars=800, height=80)
        with action_col:
            trigger = st.container()
            st.caption("Thử đổi “bản tin văn bản” thành “podcast” để so sánh các bước.")

    main, details = st.columns([2.25, 1], vertical_alignment="top")
    with main, st.container(border=True, key="panel_trace"):
        section("Dòng thời gian thực thi")
        plan_area = st.empty()
        timeline = st.empty()
    with trigger:
        run_action("task15", "Thực hiện mục tiêu",
                   lambda log: run_controller(goal, log, research=options, keyword=keyword or None,
                                              output=destination, preview=bool(options)),
                   ":material/play_arrow:", on_update=lambda entries: show_trace(timeline, entries, running=True))

    result = st.session_state.get("task15")
    entries = st.session_state.get("log_task15", [])
    show_demo = provider.mode == "demo" and not (options and options.live)
    source = options.mode if options and options.mode != "auto" else None
    if result and (bool(result["edition"].get("demo")) != show_demo or (
        source and result["edition"].get("research", {}).get("mode") != source
    )):
        result, entries = None, []
    saved = not result
    if saved:
        result, folder = latest_saved("task15", "result.json", show_demo, source=source)
        if folder:
            entries = read_json(folder / "execution_log.json", [])
    with details:
        with st.container(border=True, key="panel_evaluation"):
            section("Đánh giá kết quả")
            if result:
                quality = result["quality"]
                stat("Điểm chất lượng", f"{quality['score']}/100", f"Ngưỡng {quality['threshold']}", "cyan")
                detail_list((("Lượt gọi LLM", result["ai_calls"]), ("Vòng sửa", result["repairs"])))
                st.html('<div class="studio-tiles">' + "".join(
                    f"<div><strong>{'Đạt' if passed else 'Cần xem lại'}</strong>{safe(CHECKS.get(name, name))}</div>"
                    for name, passed in quality["checks"].items()
                ) + "</div>")
                for warning in result["warnings"]:
                    st.warning(warning)
            else:
                st.caption("Điểm và các tiêu chí xuất hiện khi đã chạy mục tiêu.")
        with st.container(border=True, key="panel_execution_log"):
            section("Nhật ký")
            if entries:
                st.caption(f"{len(entries)} sự kiện đã ghi")
                log_view(entries, "Xem chi tiết")
            else:
                st.caption("Chưa có sự kiện.")

    if not result:
        with timeline:
            empty("Chưa có lượt thực thi", "Nhập mục tiêu và bấm Thực hiện mục tiêu để theo dõi từng bước.")
        return

    plan = result["plan"]
    with plan_area.container():
        st.caption(("Lượt đã lưu · " if saved else "Lượt vừa chạy · ") + result["goal"])
        st.html(chip(f"Kế hoạch theo {plan['origin']}", "violet") + " " + chip(f"{plan['count']} tin dự kiến"))
        with st.expander("Xem các bước trong kế hoạch"):
            st.text(" → ".join(TOOLS.get(tool, tool) for tool in plan["tools"]))
    show_trace(timeline, entries, plan=plan, warnings=result["warnings"])
    folder = OUTPUTS / result["folder"]
    with main, st.container(border=True, key="panel_agentic_result"):
        section("Bản tin đầu ra")
        if "generate_audio" in result["files"] and (folder / "podcast.mp3").is_file():
            st.audio(str(folder / "podcast.mp3"))
        if "generate_video" in result["files"] and (folder / "video.mp4").is_file():
            st.video(str(folder / "video.mp4"))
        show_research(result["edition"])
        show_news(result["edition"])
        requested = result.get("preview_media", [])
        if requested and result["edition"]["items"] and not saved:
            formats = {"generate_audio": "audio", "generate_video": "video"}
            output = "both" if len(requested) == 2 else formats[requested[0]]
            exported = reviewed_export("task15_export", result["edition"], None, output,
                                       "Tạo media từ các nguồn trên")
            if exported and not exported.get("error"):
                st.success("Đã xuất media. Mở Media Studio để xem và tải.")


def show_trace(placeholder, entries, **options):
    timeline = trace_html(entries, **options)
    if timeline:
        placeholder.html(timeline)


def reviewed_export(key, edition, voice, output, label, *, video_title=None):
    postcard = output == "postcard"
    headline_digest = output != "text" and can_export_headline_digest(edition)
    if headline_digest:
        st.info("Nguồn cung cấp tiêu đề và liên kết. Video và lời đọc sẽ điểm tiêu đề kèm tên nguồn.")
        if not postcard:
            label = "Xuất dạng điểm tiêu đề"
    return run_action(key, label, lambda log: task16.export_edition(
        edition, voice, log, output="video" if postcard else output, headline_digest=headline_digest,
        postcard=postcard, video_title=video_title,
    ), ":material/download:")


def media_page():
    heading("Nhiệm vụ 16", "Media Studio", "Tạo bản tin đa phương tiện, xem trước và tải file để đăng.")
    keyword, options, _ = research_controls("media", "Trí tuệ nhân tạo")
    if options:
        formats = {**MEDIA_FORMATS, "postcard": "Video postcard · Tóm tắt tin"}
        output = st.selectbox("Định dạng xuất", ["both", "audio", "video", "postcard", "text"], format_func=formats.get)
    with st.container(border=True, key="panel_media_controls"):
        topic_col, voice_col, action_col = st.columns([1.15, 1.15, 1], vertical_alignment="bottom")
        with topic_col:
            topic = keyword if options else st.selectbox("Chủ đề", TOPICS, index=1)
            if options:
                st.text(topic or "Nhập từ khóa")
        with voice_col:
            vietnamese = (*VOICES, PIPER_VOICE) if piper_available() else VOICES
            voices = (ENGLISH_VOICE,) if options and options.language == "en" else vietnamese
            voice = st.selectbox("Giọng đọc", voices, format_func=VOICE_LABELS.get)
        with action_col:
            created = None
            if options and topic:
                if run_action("task16_preview", "Nghiên cứu và xem nguồn",
                              lambda log: build_edition(topic, log, research=options), ":material/search:") is not None:
                    st.session_state.task16_preview_request = (topic, options)
            elif not options:
                created = run_action("task16", "Tạo bản tin đa phương tiện",
                                     lambda log: task16.run(topic, voice, log), ":material/auto_awesome:")
    draft = st.session_state.get("task16_preview")
    if options and draft and st.session_state.get("task16_preview_request") == (topic, options) and not (
        options.live and draft.get("demo")
    ):
        with st.container(border=True, key="panel_research_preview"):
            section("Xem nguồn trước khi xuất", draft["topic"])
            show_research(draft)
            show_news(draft)
            if draft["items"]:
                if output != "text":
                    st.info("Đã thu thập tin. Chọn nút xuất bên dưới để tạo tệp media, rồi xem kết quả trong Thư viện bản tin.")
                export_voice = voice
                video_title = None
                label = "Xuất bản tin đã duyệt"
                if output == "postcard":
                    preview_edition = as_headline_digest(draft) if can_export_headline_digest(draft) else draft
                    video_title = st.text_input("Tựa đề video", value=postcard_title(preview_edition), max_chars=100,
                                                key=f"postcard_title_{draft.get('created_at')}_{draft['topic']}")
                    label = "Tạo video postcard"
                created = reviewed_export("task16", draft, export_voice, output, label, video_title=video_title)
            else:
                st.warning("Không có tin khớp từ khóa và bộ lọc hiện tại.")
    elif options and draft:
        st.info("Từ khóa hoặc bộ lọc đã đổi. Bấm Nghiên cứu và xem nguồn để tạo bản xem trước mới.")
    runs = {}
    for folder in sorted(OUTPUTS.glob("task16_*"), reverse=True):
        edition = read_json(folder / "news.json", {})
        if edition:
            runs[folder.name] = (folder, edition)
    next_run = created["folder"] if created else st.session_state.pop("studio_media_next_run", None)
    if next_run in runs:
        st.session_state.studio_media_run = next_run

    library, preview, exports = st.columns([1.05, 1.7, 1.13], vertical_alignment="top")
    with library, st.container(border=True, key="panel_library"):
        section("Thư viện bản tin")
        if runs:
            real_runs = [name for name, (_, edition) in runs.items() if not edition.get("demo")]
            preferred = real_runs if options and options.live and real_runs else list(runs)
            default = next((name for name in preferred if (runs[name][0] / "video.mp4").is_file()), preferred[0])
            if st.session_state.get("studio_media_run") not in runs:
                st.session_state.studio_media_run = default

            def run_label(name):
                path, edition = runs[name]
                status = "MP4" if (path / "video.mp4").is_file() else "MP3" if (path / "podcast.mp3").is_file() else "Văn bản"
                return f"{edition.get('postcard_title') or edition['topic']} · {display_time(edition.get('created_at'), '%d/%m %H:%M')} · {status}"

            selected = st.selectbox("Lượt xuất đã lưu", list(runs), key="studio_media_run", format_func=run_label)
            folder, edition = runs[selected]
            st.html(chip("Tin mô phỏng", "violet") if edition.get("demo") else chip("RSS công khai"))
            if edition.get("media_kind") == "headline_digest":
                st.html(chip("Điểm tiêu đề", "violet"))
            metadata = read_json(folder / "audio_metadata.json", {})
            detail_list((("Số tin", len(edition["items"])), ("Giọng đọc", VOICE_LABELS.get(metadata.get("voice"), "—"))))
            cover = folder / "postcard_cover.png"
            slides = ([cover] if cover.is_file() else []) + sorted(folder.glob("slide_*.png"))
            if slides:
                number = st.selectbox("Slide bản tin", range(len(slides)), key=f"slide_{selected}",
                                      format_func=lambda index: "Tựa đề" if slides[index] == cover
                                      else f"Tin {index + (0 if cover.is_file() else 1)}")
                st.image(str(slides[number]), width="stretch")
        else:
            st.caption("Lượt xuất xuất hiện ở đây sau khi tạo bản tin.")

    with preview, st.container(border=True, key="panel_preview"):
        section("Xem trước")
        if not runs:
            st.html('<div class="studio-media-empty">Chọn chủ đề để tạo bản tin</div>')
        else:
            video = folder / "video.mp4"
            podcast = folder / "podcast.mp3"
            if video.is_file():
                st.video(str(video))
            elif slides:
                st.image(str(slides[number]), width="stretch")
            else:
                st.html('<div class="studio-media-empty">Lượt này chưa có video</div>')
            if podcast.is_file():
                st.audio(str(podcast))
            if not video.is_file() and not podcast.is_file():
                st.caption("Bạn vẫn có thể tải kịch bản và caption.")

    with exports, st.container(border=True, key="panel_exports"):
        section("Xuất & chia sẻ")
        if not runs:
            st.caption("Tệp tải hiện ra sau khi tạo bản tin.")
        else:
            receipt = read_json(folder / "publish_result.json", {})
            if receipt.get("video_id"):
                st.html(chip(f"Meta đã nhận · Video ID {receipt['video_id']}", "green"))
            elif receipt:
                st.warning(f"Lượt gửi cần đối chiếu · {receipt['status']}")
            else:
                fact_status = edition.get("fact_validation", {}).get("status")
                if fact_status == "BLOCKED":
                    st.warning("Bản nháp cần sửa dữ kiện trước khi xuất.")
                elif fact_status == "WARNING":
                    st.warning("Bản nháp có dữ kiện cần duyệt trước khi chia sẻ.")
                elif video.is_file():
                    st.html(chip(READY, "green"))
                elif podcast.is_file():
                    st.html(chip("Podcast đã xuất", "green"))
                elif edition.get("media_output") == "text":
                    st.html(chip("Đã xuất bản tin văn bản", "green"))
                else:
                    st.html(chip(INCOMPLETE, "warn"))
            current = st.session_state.get("task16", {})
            stage = read_json(folder / "stage_status.json", {})
            if current.get("folder") == selected and current.get("error") and stage.get("status") != "completed":
                st.error(current["error"])
            requested = edition.get("media_output", "text")
            if edition.get("fact_validation", {}).get("status") == "BLOCKED":
                repaired = run_action("task16_fact_revision", "Yêu cầu AI rà lại dữ kiện",
                                      lambda log: task16.retry_export(folder, None, log, resume_edit=True),
                                      ":material/fact_check:")
                if repaired:
                    st.session_state.task16 = repaired
                    st.rerun()
            missing_media = ((requested in {"audio", "both"} and not podcast.is_file())
                             or (requested in {"video", "both"} and not video.is_file()))
            if missing_media and (edition.get("ai_status") == "edited" or edition.get("media_kind") == "headline_digest"):
                manifest = read_json(folder / "audio_segments" / "manifest.json", {})
                segments = manifest.get("segments", [])
                valid_audio = bool(segments) and all(row["status"] in {"completed", "reused"} for row in segments)
                if segments:
                    st.caption(f"{sum(row['status'] in {'completed', 'reused'} for row in segments)}/{len(segments)} đoạn audio đã lưu · "
                               f"{sum(row['status'] == 'reused' for row in segments)} đã dùng lại")
                    for row in segments:
                        if row["status"] in {"failed", "running"}:
                            st.text(f"{row['segment_id']} · {row['status']} · {row.get('error') or ''}")
                label = "Thử lại video" if valid_audio and requested in {"video", "both"} else "Tiếp tục tạo audio"
                retry = run_action("task16_retry_stage", label,
                                   lambda log: task16.retry_export(folder, None, log), ":material/refresh:")
                if retry:
                    st.session_state.task16 = retry
                    st.rerun()
                if (piper_available() and edition.get("research", {}).get("language", "vi") == "vi"
                        and manifest.get("requested_voice") != PIPER_VOICE):
                    st.caption("Đổi sang Piper sẽ tạo lại toàn bộ giọng đọc để giữ giọng nhất quán.")
                    local = run_action("task16_retry_piper", "Tạo giọng đọc bằng Piper",
                                       lambda log: task16.retry_export(folder, PIPER_VOICE, log), ":material/mic:")
                    if local:
                        st.session_state.task16 = local
                        st.rerun()
            elif not video.is_file() and not podcast.is_file() and can_export_headline_digest(edition):
                saved_output = edition.get("media_output", "both")
                if saved_output != "text":
                    retry = reviewed_export("task16_retry", edition, None, saved_output, "Xuất lại")
                    if retry and not retry.get("error"):
                        st.session_state.studio_media_next_run = retry["folder"]
                        st.rerun()
            for name, label, mime in [
                ("video.mp4", "Tải MP4", "video/mp4"), ("podcast.mp3", "Tải MP3", "audio/mpeg"),
                ("caption.txt", "Tải caption", "text/plain"), ("sources.txt", "Tải nguồn", "text/plain"),
            ]:
                path = folder / name
                if path.is_file():
                    st.download_button(label, path.read_bytes(), file_name=name, mime=mime,
                                       icon=":material/download:", width="stretch", key=f"download_{name}",
                                       on_click="ignore")
            if all(facebook_config()) and video.is_file() and (folder / "caption.txt").is_file() and not receipt:
                with st.expander("Xem trước và đăng lên Facebook Page"):
                    st.text((folder / "caption.txt").read_text(encoding="utf-8"))
                    confirmed = st.checkbox("Tôi xác nhận đăng video và caption này", key=f"publish_{selected}")
                    if st.button("Đăng lên Facebook Page", disabled=not confirmed):
                        try:
                            publish_facebook(folder, confirmed, RunLog(display=st.text))
                        except (RuntimeError, ValueError) as error:
                            st.error(str(error))
                        else:
                            st.rerun()

    if runs:
        with st.container(border=True, key="panel_media_timeline"):
            section("Các đoạn của bản tin", "Lời mở đầu, từng tin và lời kết theo thứ tự phát.")
            parts = [("Mở đầu", "Giới thiệu chủ đề")]
            parts.extend((f"Tin {index}", item["headline"]) for index, item in enumerate(edition["items"], 1))
            parts.append(("Kết thúc", "Lời chào"))
            st.html('<div class="studio-timeline">' + "".join(
                f"<article><strong>{safe(label)}</strong><span>{safe(title)}</span></article>" for label, title in parts
            ) + "</div>")
            show_research(edition)
            with st.expander("Xem kịch bản, bản tin và nguồn"):
                show_news(edition)
                for item in edition["items"]:
                    url = canonical_url(item.get("url", ""))
                    if url and not item.get("demo"):
                        st.link_button(item["source"], url)
            log_view(read_json(folder / "execution_log.json", []))
