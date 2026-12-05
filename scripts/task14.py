import argparse

from core.research_options import add_research_args, research_options
import os
import hashlib
import re
import time
from contextlib import contextmanager
from datetime import datetime

import schedule

from agents.research_agent import article_identity
from core.ai_provider import AIProvider
from core.pipeline import run_agents
from core.storage import OUTPUTS, RunLog, new_run, read_json, timestamp, write_json


@contextmanager
def job_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        if stream.read(1) == b"":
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


def run_once(topic, media=False, log=None, *, research=None):
    log = log or RunLog()
    started = timestamp()
    log("Automation", f"Bắt đầu | {topic}")
    record = {"topic": topic, "started": started, "status": "error", "count": 0}
    folder = new_run("task14")
    try:
        ai = AIProvider(log, live=bool(research and research.live))
        topic_key = hashlib.sha256(topic.strip().casefold().encode()).hexdigest()[:20]
        state_dir = OUTPUTS / "automation"
        source_mode = "demo" if ai.mode == "demo" else "rss"
        state = state_dir / f"{source_mode}_{topic_key}.json"
        with job_lock(state.with_suffix(".lock")) as acquired:
            if acquired:
                seen = set(read_json(state, []))
                result = run_agents(topic, log, ai, seen, research=research)
                urls = {item["url"] for item in result["items"]}
                record.update(count=len(urls), ai_calls=ai.calls, demo=result["demo"])
                if urls:
                    path = folder / "news.json"
                    write_json(path, result)
                    record["file"] = str(path)
                    if media:
                        from services.publisher import export_bundle
                        export_bundle(result, folder, log)
                    aliases = set().union(*(article_identity(item) for item in result["items"]))
                    write_json(state, sorted(seen | urls | aliases))
                record["status"] = "ok" if urls else "no_new"
            else:
                record["status"] = "busy"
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
