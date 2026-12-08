import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import wave
from functools import lru_cache
from importlib.util import find_spec
from threading import Lock

import aiohttp
import edge_tts
import imageio_ffmpeg

from core.ai_provider import flag
from core.storage import DATA, read_json, timestamp, write_json

VOICES = ("vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural")
ENGLISH_VOICE = "en-US-AriaNeural"
PIPER_VOICE = "piper:vi_VN-vais1000-medium"
PIPER_MODEL = DATA / "cache" / "piper" / "vi_VN-vais1000-medium.onnx"
_piper_lock = Lock()


class EdgeSpeechUnavailable(RuntimeError):
    pass


def piper_available():
    return (PIPER_MODEL.is_file() and PIPER_MODEL.with_suffix(".onnx.json").is_file()
            and find_spec("piper") is not None)


@lru_cache(maxsize=1)
def local_piper(model, modification_time):
    from piper import PiperVoice

    return PiperVoice.load(model)


def synthesize_piper(text, target):
    if not piper_available():
        raise RuntimeError("Chưa cài Piper hoặc chưa tải giọng đọc tiếng Việt.")
    wav_path = target.with_suffix(".wav")
    try:
        try:
            with _piper_lock:
                model = local_piper(str(PIPER_MODEL), PIPER_MODEL.stat().st_mtime_ns)
                with wave.open(str(wav_path), "wb") as output:
                    model.synthesize_wav(text, output)
        except Exception as error:
            raise RuntimeError(f"Piper không tạo được giọng đọc ({type(error).__name__}).") from error
        ffmpeg("-i", wav_path.name, "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame",
               "-b:a", "48k", target.name, cwd=target.parent)
    finally:
        wav_path.unlink(missing_ok=True)


def ffmpeg(*args, cwd, loglevel="error"):
    binary = os.getenv("FFMPEG_EXE") or shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()
    try:
        result = subprocess.run(
            [binary, "-hide_banner", "-loglevel", loglevel, "-y", *args],
            cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Không chạy được FFmpeg ({type(error).__name__}).") from error
    if result.returncode:
        raise RuntimeError(f"FFmpeg báo lỗi: {result.stderr.strip()[-500:]}")
    return result.stderr


def concat_list(path, names):
    path.write_text("".join(f"file '{name}'\n" for name in names), encoding="ascii")


async def synthesize(lines, targets, requested_voice):
    if requested_voice == PIPER_VOICE:
        for text, target in zip(lines, targets):
            synthesize_piper(text, target)
        return requested_voice
    transient = (TimeoutError, aiohttp.ClientConnectionError, edge_tts.exceptions.ConnectionClosedBeforeAudio)
    for index, (text, target) in enumerate(zip(lines, targets)):
        if index:
            await asyncio.sleep(2)
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, requested_voice, connect_timeout=10, receive_timeout=20,
                                          max_retries=0).save(str(target))
                break
            except Exception as error:
                retryable = isinstance(error, transient) or (
                    isinstance(error, aiohttp.ClientResponseError) and (error.status == 429 or error.status >= 500)
                )
                if not retryable or attempt == 2:
                    failure = EdgeSpeechUnavailable if retryable else RuntimeError
                    raise failure(f"Edge TTS không tạo được giọng đọc ({type(error).__name__}).") from error
                await asyncio.sleep(4 * (attempt + 1))
    return requested_voice


def audio_duration(path):
    if not path.is_file() or not path.stat().st_size:
        return 0
    try:
        info = ffmpeg("-xerror", "-i", path.name, "-map", "0:a:0", "-f", "null", "-",
                      cwd=path.parent, loglevel="info")
    except RuntimeError:
        return 0
    match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", info)
    if not match:
        return 0
    hours, minutes, seconds = map(float, match.groups())
    return hours * 3600 + minutes * 60 + seconds


def checkpoint_audio(lines, folder, speaker):
    segments = folder / "audio_segments"
    manifest_path = segments / "manifest.json"
    try:
        previous = read_json(manifest_path, {})
    except ValueError:
        previous = {}
    if not isinstance(previous, dict) or previous.get("run_id") != folder.name:
        previous = {}
    legacy = read_json(folder / "audio_metadata.json", {})
    legacy_lines = legacy.get("lines", []) if legacy.get("requested_voice") == speaker else []
    prior = {entry["sequence"]: entry for entry in previous.get("segments", [])}
    effective = previous.get("voice") if previous.get("requested_voice") == speaker else None
    effective = effective or (legacy.get("voice") if legacy_lines else None)
    records = []
    paths = []
    for index, line in enumerate(lines):
        text_hash = hashlib.sha256(" ".join(line.split()).encode()).hexdigest()
        settings = {"text_hash": text_hash, "requested_voice": speaker, "rate": "+0%", "pitch": "+0Hz",
                    "audio_format": "mp3"}
        if speaker == PIPER_VOICE and piper_available():
            settings["model_version"] = [PIPER_MODEL.stat().st_mtime_ns,
                                         PIPER_MODEL.with_suffix(".onnx.json").stat().st_mtime_ns]
        kind = "intro" if index == 0 else "outro" if index == len(lines) - 1 else "news"
        fingerprint = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:16]
        path = segments / f"{index:02d}_{kind}_{fingerprint}.mp3"
        old = prior.get(index, {})
        record = {"segment_id": f"{index:02d}_{kind}", "sequence": index, **settings,
                  "voice": effective or speaker, "status": "pending", "file_path": path.name,
                  "file_size": 0, "duration": None, "attempts": 0, "created_at": timestamp(),
                  "completed_at": None, "error": None}
        if old.get("file_path") == path.name:
            record.update(old)
        records.append(record)
        paths.append(path)
    manifest = {"run_id": folder.name, "requested_voice": speaker, "voice": effective or speaker, "segments": records}
    last_render = 0.0

    for line, path, record in zip(lines, paths, records):
        index = record["sequence"]
        legacy_path = folder / f"track_{index:02d}.mp3"
        duration = audio_duration(path) if record["status"] in {"completed", "reused", "running"} else 0
        if duration and record.get("file_hash") and hashlib.sha256(path.read_bytes()).hexdigest() != record["file_hash"]:
            duration = 0
        temp = path.with_suffix(".tmp.mp3")
        if not duration and not previous and index < len(legacy_lines) and legacy_lines[index] == line:
            duration = audio_duration(legacy_path)
            if duration:
                segments.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(legacy_path, temp)
                temp.replace(path)
        if duration:
            record.update(status="reused", file_size=path.stat().st_size, duration=duration,
                          file_hash=hashlib.sha256(path.read_bytes()).hexdigest(),
                          completed_at=record["completed_at"] or timestamp(), error=None)
            write_json(manifest_path, manifest)
            continue
        record.update(status="running", attempts=record["attempts"] + 1, duration=None, completed_at=None, error=None)
        write_json(manifest_path, manifest)
        try:
            if speaker != PIPER_VOICE:
                time.sleep(max(0, 2 - (time.monotonic() - last_render)))
            actual = asyncio.run(asyncio.wait_for(synthesize([line], [temp], effective or speaker), timeout=100))
            last_render = time.monotonic()
            if effective and actual != effective:
                raise RuntimeError("Giọng dự phòng khác giọng của các đoạn đã lưu.")
            duration = audio_duration(temp)
            if not duration:
                raise RuntimeError("Đoạn MP3 rỗng hoặc FFmpeg không giải mã được.")
            temp.replace(path)
            effective = actual
            manifest["voice"] = actual
            record.update(status="completed", duration=duration, voice=actual, file_size=path.stat().st_size,
                          file_hash=hashlib.sha256(path.read_bytes()).hexdigest(),
                          completed_at=timestamp())
        except BaseException as error:
            record.update(status="failed", error=str(error) or type(error).__name__)
            if isinstance(error, TimeoutError):
                raise RuntimeError("Edge TTS quá thời gian chờ ở đoạn hiện tại.") from error
            raise
        finally:
            temp.unlink(missing_ok=True)
            write_json(manifest_path, manifest)
    return paths, manifest["voice"]


def make_audio(edition, folder, voice=None):
    if not edition["items"]:
        raise RuntimeError("Cần ít nhất một tin để tạo podcast.")
    default_voice = ENGLISH_VOICE if edition.get("research", {}).get("language") == "en" else os.getenv("TTS_VOICE", VOICES[0])
    speaker = voice or default_voice
    lines = edition["podcast_script"]
    tracks = [folder / f"track_{number:02}.mp3" for number in range(len(lines))]
    podcast = folder / "podcast.mp3"
    metadata = folder / "audio_metadata.json"
    cache = read_json(metadata, {})
    if flag("ENABLE_AUDIO_RESUME", "true"):
        checkpoint_voice = speaker
        if cache.get("requested_voice") == speaker and cache.get("voice") == PIPER_VOICE and piper_available():
            checkpoint_voice = PIPER_VOICE
        try:
            tracks, actual_voice = checkpoint_audio(lines, folder, checkpoint_voice)
        except EdgeSpeechUnavailable:
            manifest = read_json(folder / "audio_segments" / "manifest.json", {})
            if (not speaker.startswith("vi-VN-") or not piper_available()
                    or any(row["status"] in {"completed", "reused"} for row in manifest.get("segments", []))):
                raise
            tracks, actual_voice = checkpoint_audio(lines, folder, PIPER_VOICE)
        track_names = [track.relative_to(folder).as_posix() for track in tracks]
        signatures = [[track.name, track.stat().st_mtime_ns, track.stat().st_size] for track in tracks]
        if cache.get("segments") == signatures and audio_duration(podcast):
            return podcast, tracks
        concat_list(folder / "audio_parts.txt", track_names)
        try:
            ffmpeg("-f", "concat", "-safe", "1", "-i", "audio_parts.txt",
                   "-c:a", "libmp3lame", "-b:a", "96k", "podcast.tmp.mp3", cwd=folder)
            (folder / "podcast.tmp.mp3").replace(podcast)
            write_json(metadata, {"requested_voice": speaker, "voice": actual_voice, "lines": lines, "segments": signatures})
        finally:
            (folder / "podcast.tmp.mp3").unlink(missing_ok=True)
        return podcast, tracks
    reusable = cache.get("requested_voice") == speaker and cache.get("lines") == lines and all(
        path.is_file() and path.stat().st_size for path in tracks
    )
    if reusable and podcast.is_file() and podcast.stat().st_size:
        return podcast, tracks
    podcast.unlink(missing_ok=True)
    if not reusable:
        metadata.unlink(missing_ok=True)
        try:
            actual_voice = asyncio.run(asyncio.wait_for(synthesize(lines, tracks, speaker), timeout=150))
            write_json(metadata, {"requested_voice": speaker, "voice": actual_voice, "lines": lines})
        except BaseException as error:
            for track in tracks:
                track.unlink(missing_ok=True)
            if isinstance(error, TimeoutError):
                raise RuntimeError("Edge TTS quá thời gian chờ. Kiểm tra Internet.") from error
            raise
    try:
        concat_list(folder / "audio_parts.txt", [track.name for track in tracks])
        ffmpeg("-f", "concat", "-safe", "1", "-i", "audio_parts.txt",
               "-c:a", "libmp3lame", "-b:a", "96k", "podcast.tmp.mp3", cwd=folder)
        (folder / "podcast.tmp.mp3").replace(podcast)
    finally:
        (folder / "podcast.tmp.mp3").unlink(missing_ok=True)
    return podcast, tracks
