import json
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"
load_dotenv(ROOT / ".env")


def configure_console():
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def timestamp():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def new_run(prefix):
    name = f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}_{uuid4().hex[:8]}"
    path = OUTPUTS / name
    path.mkdir(parents=True, exist_ok=False)
    return path


def update_stage(folder, stage, status="running", error=None):
    path = folder / "stage_status.json"
    state = read_json(path, {"run_id": folder.name, "stages": {}})
    current = {"status": status, "updated_at": timestamp()}
    if error:
        current["error"] = str(error)
    state.update(current_stage=stage, status=status)
    state["stages"][stage] = current
    write_json(path, state)


class RunLog:
    def __init__(self, display=print):
        self.entries = []
        self.display = display

    def __call__(self, event, message):
        self.entries.append({"time": timestamp(), "event": event, "message": str(message)})
        self.display(f"[{event}] {message}")
