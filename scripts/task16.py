import argparse

from core.research_options import add_research_args, research_options

from agents.editor_agent import EditorAgent, as_headline_digest, as_video_postcard
from core.ai_provider import AIProvider
from core.pipeline import build_edition
from core.quality_checker import can_export_headline_digest, evaluate
from core.storage import OUTPUTS, RunLog, new_run, read_json
from services.publisher import INCOMPLETE, READY, export_bundle, publish_facebook


def run(topic=None, voice=None, log=None, *, research=None, output="both", headline_digest=False, shuffle=False,
        include_post=True, postcard=False, video_title=None):
    log = log or RunLog()
    edition = build_edition(topic, log, research=research, shuffle=shuffle)
    edition["include_post"] = include_post
    return export_edition(edition, voice, log, output=output, headline_digest=headline_digest,
                          postcard=postcard, video_title=video_title)


def export_edition(edition, voice, log, *, output="both", headline_digest=False, folder=None, resume_media=False,
                   postcard=False, video_title=None):
    folder = folder or new_run("task16")
    result = {**edition, "run_id": folder.name, "media_output": output}
    if headline_digest and output != "text" and can_export_headline_digest(result):
        result = as_headline_digest(result)
    if postcard or result.get("video_style") == "postcard":
        result = as_video_postcard(result, video_title or result.get("postcard_title"))
    try:
        export_bundle(result, folder, log, voice, output=output, resume=resume_media)
    except (RuntimeError, OSError) as error:
        return {"folder": folder.name, "edition": result, "status": INCOMPLETE, "error": str(error)}
    status = {"audio": "Podcast đã xuất", "text": "Đã xuất bản tin văn bản"}.get(output, READY)
    return {"folder": folder.name, "edition": result, "status": status}


def retry_export(folder, voice, log, output=None, *, resume_edit=False):
    from scripts.task14 import job_lock, record_recovered_run

    if not (folder / "news.json").is_file():
        raise ValueError("Lượt chạy chưa có dữ liệu Research đã lưu.")
    with job_lock(folder / "export.lock") as acquired:
        if not acquired:
            raise ValueError("Lượt chạy đang được xuất ở một tiến trình khác.")
        edition = read_json(folder / "news.json")
        if voice is None:
            audio = read_json(folder / "audio_segments" / "manifest.json", {}) or read_json(folder / "audio_metadata.json", {})
            voice = audio.get("requested_voice")
        log.entries[:0] = read_json(folder / "execution_log.json", [])
        log("Retry", f"Dùng bản tin đã lưu từ {folder.name}.")
        fact_blocked = edition.get("fact_validation", {}).get("status") == "BLOCKED"
        revised = False
        if resume_edit and edition["items"] and (edition.get("ai_status") != "edited" or fact_blocked):
            ai = AIProvider(log, live=True)
            research = edition.get("research", {})
            problem_claims = [row["claim"] for row in edition.get("fact_validation", {}).get("claims", [])
                              if row["severity"] == "high"]
            feedback = "Đối chiếu lại dữ kiện này với đoạn nguồn: " + ", ".join(problem_claims) if problem_claims else ""
            edit = EditorAgent(ai, log).edit(edition["topic"], edition["items"], feedback,
                                            language=research.get("language", "vi"))
            if edit["editor"] == "AI" or not fact_blocked:
                edition.update(edit, ai_status="edited" if edit["editor"] == "AI" else "limited",
                               ai_error=ai.last_error, ai_calls=ai.calls, ai_origins=sorted(ai.origins))
                revised = True
            else:
                log("Retry", "Biên tập AI chưa khả dụng. Giữ bản nháp và kết quả kiểm tra cũ.")
            if research:
                research["quality"] = evaluate(edition, research.get("expected", len(edition["items"])))
        configured = edition.get("media_output", "both")
        result = export_edition(edition, voice, log, output=output or configured, folder=folder,
                                resume_media=not revised)
        if not result.get("error") and (output is None or output == configured):
            record_recovered_run(folder, result["edition"], log)
        return result


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 16 — Xuất bản tin video và podcast")
    parser.add_argument("--topic")
    parser.add_argument("--voice")
    parser.add_argument("--headline-digest", action="store_true",
                        help="Xuất dạng điểm tiêu đề khi RSS chỉ cung cấp tiêu đề và nguồn.")
    parser.add_argument("--output", choices=("both", "audio", "video", "text"))
    parser.add_argument("--postcard", action="store_true", help="Video tóm tắt có tựa đề mở đầu.")
    parser.add_argument("--video-title", help="Tựa đề của video postcard.")
    parser.add_argument("--shuffle", action="store_true", help="Xáo thứ tự các ứng viên mới hợp lệ.")
    parser.add_argument("--no-post", action="store_true", help="Không tạo tệp bài đăng.")
    parser.add_argument("--retry-run", help="Tên lượt task14_* hoặc task16_* cần xuất lại.")
    parser.add_argument("--resume-edit", action="store_true", help="Biên tập AI lại từ dữ liệu Research đã lưu.")
    parser.add_argument("--publish-run", help="Tên thư mục task16_* đã tạo")
    add_research_args(parser)
    args = parser.parse_args()
    if (args.postcard or args.video_title) and (args.retry_run or args.publish_run or args.output in {"audio", "text"}):
        parser.error("Tựa đề và video postcard chỉ dùng khi tạo lượt xuất video mới.")
    if args.video_title and not args.postcard:
        parser.error("--video-title cần --postcard.")
    if args.resume_edit and not args.retry_run:
        parser.error("--resume-edit cần --retry-run.")
    try:
        research = research_options(args)
    except ValueError as error:
        parser.error(str(error))
    log = RunLog()
    if args.publish_run:
        import re

        if not re.fullmatch(r"task16_\d{8}_\d{6}_[a-f0-9]{8}", args.publish_run):
            parser.error("--publish-run phải là tên thư mục task16_* hợp lệ.")
        folder = OUTPUTS / args.publish_run
        if not (folder / "video.mp4").is_file():
            parser.error("Không tìm thấy video trong lượt chạy này.")
        print(folder / "video.mp4")
        print((folder / "caption.txt").read_text(encoding="utf-8"))
        if input("Gõ DANG để xác nhận gửi video lên Facebook Page: ").strip() != "DANG":
            print("Chưa xác nhận xuất bản.")
            return
        try:
            publish_facebook(folder, confirmed=True, log=log)
        except (RuntimeError, ValueError) as error:
            parser.exit(1, f"{error}\n")
        return
    if args.retry_run:
        import re

        if not re.fullmatch(r"task(?:14|16)_\d{8}_\d{6}_[a-f0-9]{8}", args.retry_run):
            parser.error("--retry-run phải là tên lượt task14_* hoặc task16_* hợp lệ.")
        try:
            result = retry_export(OUTPUTS / args.retry_run, args.voice, log, args.output, resume_edit=args.resume_edit)
        except ValueError as error:
            parser.error(str(error))
    else:
        result = run(args.topic, args.voice, log, research=research, output=args.output or ("video" if args.postcard else "both"),
                     headline_digest=args.headline_digest, shuffle=args.shuffle, include_post=not args.no_post,
                     postcard=args.postcard, video_title=args.video_title)
    print(f"{OUTPUTS / result['folder']} | {result['status']}")
    raise SystemExit(1 if result.get("error") else 0)


if __name__ == "__main__":
    main()
