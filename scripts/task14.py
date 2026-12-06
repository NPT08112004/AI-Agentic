import argparse

from core.research_options import add_research_args, research_options
import os
import hashlib
import re
import time
from contextlib import contextmanager
from datetime import datetime, timedelta

import schedule

from agents.research_agent import article_identity
from core.ai_provider import AIProvider
from core.pipeline import general_news, run_agents
from core.research_options import published_datetime
from core.storage import OUTPUTS, RunLog, new_run, read_json, timestamp, update_stage, write_json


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


def job_state(topic, demo):
    topic_key = hashlib.sha256((topic or "").strip().casefold().encode()).hexdigest()[:20]
    return OUTPUTS / "automation" / f"{'demo' if demo else 'rss'}_{topic_key}.json"


def load_job_state(path):
    saved = read_json(path, {})
    history = saved.get("events", []) if isinstance(saved, dict) else []
    cutoff = datetime.now().astimezone() - timedelta(hours=36)
    history = [item for item in history if (date := published_datetime(item.get("published"))) and date >= cutoff]
    return set(saved.get("seen", []) if isinstance(saved, dict) else saved), history


def remember_completed(path, seen, history, result):
    events = list(history)
    for item in result["items"]:
        seen.update(article_identity(item))
        seen.update(source["url"] for source in item.get("related_sources", []))
        if item.get("published"):
            events.append({key: item[key] for key in ("title", "description", "published", "url", "source")})
    write_json(path, {"seen": sorted(seen), "events": events[-250:]})


def record_recovered_run(folder, result, log):
    record_path = folder / "automation_log.json"
    record = read_json(record_path)
    if not record or record["status"] == "ok":
        return
    requested = record.get("requested_output", result.get("media_output"))
    extras = {"both": ["podcast.mp3", "video.mp4"], "audio": ["podcast.mp3"], "video": ["video.mp4"], "text": []}
    expected = ["caption.txt", *extras.get(requested, [])]
    if not all((folder / name).is_file() and (folder / name).stat().st_size for name in expected):
        return
    state = job_state(record.get("topic_input", None if result.get("category") == "general" else record["topic"]),
                      result.get("demo", False))
    with job_lock(state.with_suffix(".lock")) as acquired:
        if not acquired:
            log("Automation", "Đã xuất tệp. Chưa ghi nhận chống trùng vì Scheduler đang chạy cùng chủ đề.")
            return
        seen, events = load_job_state(state)
        remember_completed(state, seen, events, result)
        record.update(status="ok", recovered_at=timestamp(), fact_status=result["fact_validation"]["status"],
                      resume_ai_calls=result.get("ai_calls", 0))
        for field in ("error", "ai_error", "media_error"):
            record.pop(field, None)
        write_json(record_path, record)


def run_once(topic=None, media=False, log=None, *, research=None, output=None, trigger_at=None):
    log = log or RunLog()
    started = timestamp()
    log("Automation", f"Bắt đầu | {topic or 'Tin tổng hợp'}")
    record = {"topic": topic or "Tin tổng hợp", "topic_input": topic, "trigger_at": trigger_at or started,
              "started": started, "status": "error", "count": 0, "requested_output": output or ("both" if media else "text")}
    folder = new_run("task14")
    record["run_id"] = folder.name
    update_stage(folder, "collect_research_edit")
    try:
        general = general_news(topic)
        ai = AIProvider(log, live=general or bool(research and research.live))
        state = job_state(topic, ai.mode == "demo")
        with job_lock(state.with_suffix(".lock")) as acquired:
            if acquired:
                seen, events = load_job_state(state)
                result = run_agents(topic, log, ai, seen, research=research, event_history=events)
                urls = {item["url"] for item in result["items"]}
                update_stage(folder, "collect_research_edit", "completed")
                record.update(count=len(urls), ai_calls=ai.calls, demo=result["demo"],
                              fact_status=result["fact_validation"]["status"])
                if urls:
                    result["run_id"] = folder.name
                    result["media_output"] = output or ("both" if media else "text")
                    path = folder / "news.json"
                    write_json(path, result)
                    record["file"] = str(path)
                    if general and result["ai_status"] != "edited":
                        record["ai_error"] = result["ai_error"]
                    elif general or media or output:
                        from services.publisher import export_bundle
                        try:
                            export_bundle(result, folder, log, output=result["media_output"])
                        except (RuntimeError, OSError) as error:
                            record["media_error"] = str(error)
                record["status"] = "ok" if urls else "no_new"
                if urls and general and result["ai_status"] != "edited":
                    record["status"] = "ai_blocked"
                elif record.get("media_error"):
                    record["status"] = "fact_blocked" if record["fact_status"] == "BLOCKED" else "media_failed"
                if record["status"] == "ok":
                    remember_completed(state, seen, events, result)
                elif record["status"] == "no_new":
                    record["outcome"] = "SKIPPED_NO_NEW_ARTICLES"
            else:
                record["status"] = "busy"
    except Exception as error:
        record["error"] = str(error)
        log("Lỗi", record["error"])
    record["finished"] = timestamp()
    stages = read_json(folder / "stage_status.json", {})
    record["last_stage"] = stages.get("current_stage")
    update_stage(folder, "automation", record["status"], record.get("error") or record.get("ai_error") or record.get("media_error"))
    log("Automation", f"Kết thúc | {record['status']} | {record['count']} tin mới.")
    write_json(folder / "automation_log.json", record)
    write_json(folder / "execution_log.json", log.entries)
    return record


def history():
    records = [read_json(path) for path in OUTPUTS.glob("task14_*/automation_log.json")]
    return sorted(records, key=lambda item: item["started"], reverse=True)


def main():
    from core.storage import configure_console

    configure_console()
    parser = argparse.ArgumentParser(description="Nhiệm vụ 14 — Lịch chạy bản tin")
    parser.add_argument("--topic")
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument("--once", action="store_true")
    timing.add_argument("--interval", type=int, metavar="MINUTES")
    timing.add_argument("--at", metavar="HH:MM")
    parser.add_argument("--media", action="store_true")
    parser.add_argument("--output", choices=("text", "audio", "video", "both"))
    parser.add_argument("--runs", type=int, help="Dừng lịch sau số lượt chỉ định.")
    add_research_args(parser)
    args = parser.parse_args()
    try:
        research = research_options(args)
    except ValueError as error:
        parser.error(str(error))

    if args.runs is not None and (args.once or args.runs < 1):
        parser.error("--runs phải từ 1 và chỉ dùng với lịch định kỳ.")

    def run_job():
        return run_once(args.topic, args.media, research=research, output=args.output, trigger_at=timestamp())

    if args.once:
        raise SystemExit(1 if run_job()["status"] in {"error", "ai_blocked", "media_failed", "fact_blocked"} else 0)
    completed = 0

    def job():
        nonlocal completed
        run_job()
        completed += 1
        if completed == args.runs:
            return schedule.CancelJob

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
        while schedule.jobs:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("Đã dừng lịch.")


if __name__ == "__main__":
    main()
