import argparse

from core.research_options import add_research_args, research_options

from agents.editor_agent import as_headline_digest
from core.pipeline import build_edition
from core.quality_checker import can_export_headline_digest
from core.storage import OUTPUTS, RunLog, new_run
from services.publisher import INCOMPLETE, READY, export_bundle, publish_facebook


def run(topic, voice=None, log=None, *, research=None, output="both", headline_digest=False):
    log = log or RunLog()
    edition = build_edition(topic, log, research=research)
    return export_edition(edition, voice, log, output=output, headline_digest=headline_digest)


def export_edition(edition, voice, log, *, output="both", headline_digest=False):
    folder = new_run("task16")
    result = {**edition, "media_output": output}
    if headline_digest and output != "text" and can_export_headline_digest(result):
        result = as_headline_digest(result)
    try:
        export_bundle(result, folder, log, voice, output=output)
    except (RuntimeError, OSError) as error:
        return {"folder": folder.name, "edition": result, "status": INCOMPLETE, "error": str(error)}
    status = {"audio": "Podcast đã xuất", "text": "Đã xuất bản tin văn bản"}.get(output, READY)
    return {"folder": folder.name, "edition": result, "status": status}


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 16 — Xuất bản tin video và podcast")
    parser.add_argument("--topic", default="Trí tuệ nhân tạo")
    parser.add_argument("--voice")
    parser.add_argument("--headline-digest", action="store_true",
                        help="Xuất dạng điểm tiêu đề khi RSS chỉ cung cấp tiêu đề và nguồn.")
    parser.add_argument("--output", choices=("both", "audio", "video", "text"), default="both")
    parser.add_argument("--publish-run", help="Tên thư mục task16_* đã tạo")
    add_research_args(parser)
    args = parser.parse_args()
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
    result = run(args.topic, args.voice, log, research=research, output=args.output,
                 headline_digest=args.headline_digest)
    print(f"{OUTPUTS / result['folder']} | {result['status']}")
    raise SystemExit(1 if result.get("error") else 0)


if __name__ == "__main__":
    main()
