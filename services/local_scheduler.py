from threading import Event, Lock, Thread

import schedule


class LocalScheduler:
    def __init__(self):
        self._lock = Lock()
        self._thread = None
        self._stop = None
        self._scheduler = None
        self._topic = ""
        self._running = False
        self._error = ""

    def start(self, topic, action, *, interval=None, at=None):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            scheduler = schedule.Scheduler()
            job = scheduler.every(interval).minutes if interval else scheduler.every().day.at(at)
            job.do(self._execute, action)
            stop = Event()
            self._scheduler = scheduler
            self._stop = stop
            self._topic = topic
            self._error = ""
            self._thread = Thread(target=self._run, args=(scheduler, stop), daemon=True)
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            if self._stop:
                self._stop.set()

    def status(self):
        with self._lock:
            active = bool(self._thread and self._thread.is_alive())
            stopping = bool(active and self._stop.is_set())
            return {
                "active": active, "stopping": stopping, "running": self._running,
                "topic": self._topic, "error": self._error,
                "next_run": self._scheduler.next_run if active and not stopping else None,
            }

    def _run(self, scheduler, stop):
        while not stop.wait(1):
            scheduler.run_pending()

    def _execute(self, action):
        with self._lock:
            self._running = True
        error = ""
        try:
            result = action()
            error = "Lượt gần nhất cần xử lý lại. Xem lịch sử để biết thêm." if result.get("error") else ""
        except Exception:
            error = "Lịch chưa thể hoàn tất lượt gần nhất. Kiểm tra quyền ghi hoặc thử chạy ngay."
        finally:
            with self._lock:
                self._running = False
                self._error = error
