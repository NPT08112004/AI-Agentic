import argparse
import hashlib
import os
import re
import time
from contextlib import contextmanager
from datetime import datetime

import schedule

from agents.editor_agent import as_headline_digest
from agents.research_agent import article_identity
from core.ai_provider import AIProvider
from core.pipeline import run_agents
from core.quality_checker import can_export_headline_digest, has_media_evidence
from core.research_options import add_research_args, research_options
from core.storage import OUTPUTS, RunLog, new_run, read_json, timestamp, write_json


@contextmanager
def job_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        # Closing the handle releases the lock, including after process exit.
        yield True


def complete_pending_media(state_path, state, record, log):
    from services.publisher import export_bundle

    run_name = state["pending_media"]
    if not isinstance(run_name, str) or not re.fullmatch(r"task14_\d{8}_\d{6}_[0-9a-f]{8}", run_name):
        raise RuntimeError("Mã lượt xuất media đang chờ không hợp lệ.")
    folder = OUTPUTS / run_name
    path = folder / "news.json"
    edition = read_json(path)
    if not edition:
        raise RuntimeError(f"Không tìm thấy bản tin đã lưu cho lượt {run_name}.")
    record.update(file=str(path), media_status="pending", media_run=run_name)
    required = [folder / name for name in ("podcast.mp3", "video.mp4", "caption.txt", "sources.txt")]
    if not all(file.is_file() and file.stat().st_size > 0 for file in required):
        export_bundle(edition, folder, log)
    state["pending_media"] = None
    write_json(state_path, state)
    record["media_status"] = "ready"


def run_once(topic, media=False, log=None, *, research=None):
    log = log or RunLog()
    started = timestamp()
    log("Automation", f"Bắt đầu | {topic}")
    record = {"topic": topic, "started": started, "status": "error", "count": 0}
    folder = new_run("task14")
    try:
        ai = AIProvider(log, live=bool(research and research.live))
        topic_key = hashlib.sha256(topic.strip().casefold().encode()).hexdigest()[:20]
        source_mode = "demo" if ai.mode == "demo" else "rss"
        state_path = OUTPUTS / "automation" / f"{source_mode}_{topic_key}.json"
        with job_lock(state_path.with_suffix(".lock")) as acquired:
            if not acquired:
                record["status"] = "busy"
            else:
                state = read_json(state_path, {})
                # Older releases stored only the list of processed URLs and titles.
                if isinstance(state, list):
                    state = {"seen": state}
                if media and state.get("pending_media"):
                    record.update(ai_calls=0, demo=ai.mode == "demo", news_status="reused", media_retry=True)
                    log("Automation", "Thử xuất lại media từ bản tin đã lưu.")
                    complete_pending_media(state_path, state, record, log)
                    record["status"] = "ok"
                else:
                    seen = set(state.get("seen", []))
                    edition = run_agents(topic, log, ai, seen, research=research)
                    items = edition["items"]
                    record.update(count=len(items), ai_calls=ai.calls, demo=edition["demo"],
                                  news_status="saved" if items else "no_new")
                    if items:
                        if media and can_export_headline_digest(edition):
                            edition = as_headline_digest(edition)
                        path = folder / "news.json"
                        if media:
                            edition["media_output"] = "both"
                        write_json(path, edition)
                        record["file"] = str(path)
                        state["seen"] = sorted(seen.union(*(article_identity(item) for item in items)))
                        can_render = media and (
                            has_media_evidence(edition) or edition.get("media_kind") == "headline_digest"
                        )
                        if can_render:
                            state["pending_media"] = folder.name
                        write_json(state_path, state)
                        if can_render:
                            complete_pending_media(state_path, state, record, log)
                        elif media:
                            record["media_status"] = "skipped"
                            log("Automation", "Đã lưu bản tin văn bản. Dữ liệu nguồn chưa đủ để tạo media.")
                    record["status"] = "ok" if items else "no_new"
    except Exception as error:
        record["error"] = str(error)
        log("Lỗi", record["error"])
    record["finished"] = timestamp()
    log("Automation", f"Kết thúc | {record['status']} | {record['count']} tin mới.")
    write_json(folder / "automation_log.json", record)
    return record


def history():
    records = [read_json(path) for path in OUTPUTS.glob("task14_*/automation_log.json")]
    return sorted(records, key=lambda item: item["started"], reverse=True)


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 14 — Lịch chạy bản tin")
    parser.add_argument("--topic", default="Công nghệ")
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument("--once", action="store_true")
    timing.add_argument("--interval", type=int, metavar="MINUTES")
    timing.add_argument("--at", metavar="HH:MM")
    parser.add_argument("--media", action="store_true")
    add_research_args(parser)
    args = parser.parse_args()

    try:
        research = research_options(args)
    except ValueError as error:
        parser.error(str(error))

    def job():
        return run_once(args.topic, args.media, research=research)

    if args.once:
        raise SystemExit(1 if job()["status"] == "error" else 0)
    if args.interval is not None:
        if args.interval < 1:
            parser.error("--interval phải từ 1 phút.")
        schedule.every(args.interval).minutes.do(job)
    else:
        at = args.at or "08:00"
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", at):
            parser.error("--at cần theo định dạng HH:MM (giờ máy).")
        schedule.every().day.at(at).do(job)
    print(f"Lịch đang chạy | Lần tới {schedule.next_run():%Y-%m-%d %H:%M} | Giờ máy {datetime.now():%H:%M}")
    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("Đã dừng lịch.")


if __name__ == "__main__":
    main()
