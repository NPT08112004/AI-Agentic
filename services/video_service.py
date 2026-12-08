import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from core.ai_provider import flag
from services.audio_service import concat_list, ffmpeg


def load_font(size, bold=False):
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = (
        windows / ("segoeuib.ttf" if bold else "segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf"),
    )
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    raise RuntimeError("Cần font Segoe UI, DejaVu Sans hoặc Arial hỗ trợ tiếng Việt.")


def draw_lines(draw, text, origin, width, font, color, max_lines):
    lines, line = [], ""
    for word in text.split():
        while draw.textlength(word, font=font) > width:
            split = len(word) - 1
            while draw.textlength(word[:split], font=font) > width:
                split -= 1
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:split])
            word = word[split:]
        candidate = f"{line} {word}".strip()
        if line and draw.textlength(candidate, font=font) > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while draw.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    x, y = origin
    for line in lines:
        draw.text((x, y), line, fill=color, font=font)
        y += round(font.size * 1.3)
    return y


def make_slide(article, number, count, path, width, height):
    scale = width / 720
    image = Image.new("RGB", (width, height), "#101a2c")
    draw = ImageDraw.Draw(image)
    margin = round(55 * scale)
    draw.rectangle((0, 0, width, round(12 * scale)), fill="#45e1c5")
    small = load_font(round(25 * scale), True)
    title = load_font(round(46 * scale), True)
    body = load_font(round(34 * scale))
    draw.text((margin, round(71 * scale)), "AI NEWS STUDIO", fill="#45e1c5", font=small)
    label = "ĐIỂM TIÊU ĐỀ" if article.get("verification_status") == "headline_only" else "BẢN TIN"
    draw.text((margin, round(183 * scale)), f"{label} {number:02}/{count:02}", fill="#a7bdde", font=small)
    content_width = width - 2 * margin
    y = draw_lines(draw, article["headline"], (margin, round(252 * scale)), content_width, title, "#f7faff", 5)
    y += round(45 * scale)
    draw_lines(draw, article["slide"], (margin, y), content_width, body, "#dbe7ff", 8)
    draw.line((margin, height - round(152 * scale), width - margin, height - round(152 * scale)), fill="#42607d", width=2)
    label = "MÔ PHỎNG" if article.get("demo") else f"Nguồn · {article['source']}"
    draw_lines(draw, label, (margin, height - round(112 * scale)), content_width, small, "#45e1c5", 2)
    image.save(path)


def make_postcard_cover(edition, path, width, height):
    scale = width / 720
    image = Image.new("RGB", (width, height), "#101a2c")
    draw = ImageDraw.Draw(image)
    margin = round(55 * scale)
    draw.rectangle((0, 0, width, round(12 * scale)), fill="#45e1c5")
    draw.text((margin, round(108 * scale)), "AI NEWS STUDIO", fill="#45e1c5",
              font=load_font(round(28 * scale), True))
    draw_lines(draw, edition["postcard_title"], (margin, round(375 * scale)), width - 2 * margin,
               load_font(round(66 * scale), True), "#f7faff", 6)
    image.save(path)


def make_video(edition, folder, tracks):
    width, height = (540, 960) if flag("VIDEO_SMALL") else (720, 1280)
    articles = edition["items"]
    if not articles or len(tracks) != len(articles) + 2:
        raise RuntimeError("Thiếu slide hoặc audio tương ứng.")
    slides = [f"slide_{number:02}.png" for number in range(1, len(articles) + 1)]
    for number, (article, slide) in enumerate(zip(articles, slides), 1):
        make_slide(article, number, len(articles), folder / slide, width, height)
    opening = slides[0]
    if edition.get("video_style") == "postcard":
        opening = "postcard_cover.png"
        make_postcard_cover(edition, folder / opening, width, height)
    parts = []
    elapsed, rendered = 0.0, 0
    for number, (slide, track) in enumerate(zip([opening, *slides, slides[-1]], tracks)):
        info = ffmpeg("-i", track.relative_to(folder).as_posix(), "-f", "null", "-", cwd=folder, loglevel="info")
        duration = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", info)
        if not duration:
            raise RuntimeError(f"Không xác định được thời lượng {track.name}.")
        hours, minutes, seconds = map(float, duration.groups())
        elapsed += hours * 3600 + minutes * 60 + seconds
        frames = max(1, round(elapsed * 24) - rendered)
        rendered += frames
        part = f"segment_{number:02}.mp4"
        ffmpeg("-loop", "1", "-framerate", "24", "-i", slide, "-frames:v", str(frames),
               "-c:v", "libx264", "-preset", "ultrafast", "-tune", "stillimage", "-pix_fmt", "yuv420p",
               part, cwd=folder)
        parts.append(part)
    concat_list(folder / "video_parts.txt", parts)
    ffmpeg("-f", "concat", "-safe", "1", "-i", "video_parts.txt", "-i", "podcast.mp3",
           "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-shortest",
           "-movflags", "+faststart", "video.tmp.mp4", cwd=folder)
    path = folder / "video.mp4"
    (folder / "video.tmp.mp4").replace(path)
    return path
