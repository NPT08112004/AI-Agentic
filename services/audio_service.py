import asyncio
import os
import shutil
import subprocess

import edge_tts
import imageio_ffmpeg

VOICES = ("vi-VN-NamMinhNeural", "vi-VN-HoaiMyNeural")
ENGLISH_VOICE = "en-US-AriaNeural"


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
    async def render(voice):
        for index, (text, target) in enumerate(zip(lines, targets)):
            if index:
                await asyncio.sleep(2)
            for attempt in range(3):
                try:
                    await edge_tts.Communicate(
                        text, voice, connect_timeout=10, receive_timeout=20, max_retries=0,
                    ).save(str(target))
                    break
                except edge_tts.exceptions.ConnectionClosedBeforeAudio:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(4 * (attempt + 1))

    try:
        await render(requested_voice)
        return requested_voice
    except Exception as initial_error:
        try:
            available = await asyncio.wait_for(edge_tts.list_voices(), timeout=15)
            locale = "-".join(requested_voice.split("-")[:2])
            matching = {item["ShortName"] for item in available if item["Locale"] == locale}
            options = [voice for voice in dict.fromkeys((*VOICES, *sorted(matching)))
                       if voice in matching and voice != requested_voice]
            if options:
                await render(options[0])
                return options[0]
        except Exception as error:
            raise RuntimeError(f"Edge TTS không tạo được giọng đọc ({type(error).__name__}). Kiểm tra Internet.") from error
        raise RuntimeError(f"Edge TTS không hoạt động ({type(initial_error).__name__}). Kiểm tra Internet và cấu hình giọng.") from initial_error


def make_audio(edition, folder, voice=None):
    if not edition["items"]:
        raise RuntimeError("Cần ít nhất một tin để tạo podcast.")
    from core.storage import read_json, write_json

    default_voice = ENGLISH_VOICE if edition.get("research", {}).get("language") == "en" else os.getenv("TTS_VOICE", VOICES[0])
    speaker = voice or default_voice
    lines = edition["podcast_script"]
    tracks = [folder / f"track_{number:02}.mp3" for number in range(len(lines))]
    podcast = folder / "podcast.mp3"
    metadata = folder / "audio_metadata.json"
    cache = read_json(metadata, {})
    if cache.get("requested_voice") == speaker and cache.get("lines") == lines and all(
        path.is_file() and path.stat().st_size for path in [podcast, *tracks]
    ):
        return podcast, tracks
    metadata.unlink(missing_ok=True)
    podcast.unlink(missing_ok=True)
    try:
        actual_voice = asyncio.run(asyncio.wait_for(synthesize(lines, tracks, speaker), timeout=150))
        concat_list(folder / "audio_parts.txt", [track.name for track in tracks])
        ffmpeg("-f", "concat", "-safe", "1", "-i", "audio_parts.txt",
               "-c:a", "libmp3lame", "-b:a", "96k", "podcast.tmp.mp3", cwd=folder)
        (folder / "podcast.tmp.mp3").replace(podcast)
        write_json(metadata, {"requested_voice": speaker, "voice": actual_voice, "lines": lines})
    except BaseException as error:
        for path in [*tracks, folder / "podcast.tmp.mp3"]:
            path.unlink(missing_ok=True)
        if isinstance(error, TimeoutError):
            raise RuntimeError("Edge TTS quá thời gian chờ. Kiểm tra Internet.") from error
        raise
    return podcast, tracks
