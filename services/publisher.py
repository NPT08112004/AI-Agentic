import os
import re

import requests

from core.quality_checker import can_export_headline_digest, has_media_evidence
from core.fact_validator import validate_facts
from core.storage import read_json, timestamp, update_stage, write_json
from services.audio_service import make_audio
from services.video_service import make_video

READY = "Sẵn sàng đăng — chưa xuất bản"
INCOMPLETE = "Chưa có đủ media — chưa xuất bản"


def export_bundle(edition, folder, log, voice=None, *, output="both", resume=False):
    if output not in {"audio", "video", "both", "text"}:
        raise ValueError("Định dạng xuất không hợp lệ.")
    stage = "fact_validation"
    update_stage(folder, stage)
    edition["fact_validation"] = validate_facts(edition)
    write_json(folder / "news.json", edition)
    write_json(folder / "fact_validation.json", edition["fact_validation"])
    references = [
        (source["name"], item["title"], source["url"])
        for item in edition["items"]
        for source in [{"name": item["source"], "url": item["url"]}, *item.get("related_sources", [])]
    ]
    (folder / "sources.txt").write_text(
        "\n".join(f"{name} | {title} | {url}" for name, title, url in references),
        encoding="utf-8",
    )
    try:
        if edition.get("category") == "general" and edition.get("ai_status") != "edited":
            raise RuntimeError(edition.get("ai_error") or "Không có tin mới đủ dữ liệu để biên tập.")
        update_stage(folder, stage, edition["fact_validation"]["status"].lower())
        stage = "post"
        update_stage(folder, stage)
        (folder / "script.txt").write_text("\n\n".join(edition["podcast_script"]), encoding="utf-8")
        if edition.get("include_post", True):
            caption = (edition["caption"] + "\n\n" + " ".join(edition["hashtags"]) + "\n\n"
                       + "\n".join(f"{name}: {url}" for name, _, url in references) + "\n")
            path = folder / "caption.txt"
            if not resume or not path.is_file():
                path.write_text(caption, encoding="utf-8")
        fact_status = edition["fact_validation"]["status"]
        log("Kiểm tra dữ kiện", fact_status)
        if fact_status == "BLOCKED":
            stage = "fact_validation"
            raise RuntimeError("Bản nháp được giữ lại. Cần xử lý dữ kiện nghiêm trọng trước khi xuất.")
        update_stage(folder, stage, "completed")
        if output == "text":
            log("Media", "Đã xuất bản tin và nguồn tham khảo.")
            update_stage(folder, "export", "completed")
            return
        if edition.get("research") and not has_media_evidence(edition):
            if edition.get("media_kind") == "headline_digest" and can_export_headline_digest(edition):
                log("Media", "Xuất dạng điểm tiêu đề từ các nguồn đã lưu.")
            elif can_export_headline_digest(edition):
                raise RuntimeError("Nguồn chỉ có tiêu đề. Có thể xuất dạng điểm tiêu đề hoặc dùng Hybrid để tìm thêm mô tả.")
            else:
                raise RuntimeError("Thiếu tiêu đề hoặc đường dẫn nguồn hợp lệ để tạo media.")
        log("Media", "Tổng hợp giọng đọc và ghép podcast bằng FFmpeg.")
        had_podcast = (folder / "podcast.mp3").is_file()
        stage = "audio"
        update_stage(folder, stage)
        podcast, tracks = make_audio(edition, folder, voice)
        metadata = read_json(folder / "audio_metadata.json", {})
        if metadata.get("voice", "").startswith("piper:"):
            log("Media", "Giọng đọc tiếng Việt được tổng hợp cục bộ bằng Piper.")
        log("Media", f"Đã tạo {podcast.name}.")
        update_stage(folder, stage, "completed")
        if output in {"video", "both"}:
            stage = "video"
            update_stage(folder, stage)
            video = make_video(edition, folder, tracks)
            log("Media", f"Đã tạo {video.name}. {READY}.")
            if output == "video" and not had_podcast:
                podcast.unlink()
            update_stage(folder, stage, "completed")
        update_stage(folder, "export", "completed")
    except (RuntimeError, OSError) as error:
        update_stage(folder, stage, "failed", error)
        log("Media", f"{INCOMPLETE}. {error}")
        raise
    finally:
        write_json(folder / "execution_log.json", log.entries)


def facebook_config():
    return tuple(
        os.getenv(f"FACEBOOK_{name}", "").strip()
        for name in ("PAGE_ID", "PAGE_ACCESS_TOKEN", "API_VERSION", "APP_ID", "USER_ACCESS_TOKEN")
    )


def publish_facebook(folder, confirmed, log):
    if not confirmed:
        raise ValueError("Cần xác nhận xuất bản rõ ràng.")
    edition = read_json(folder / "news.json", {})
    post_file = folder / "caption.txt"
    post = post_file.read_text(encoding="utf-8") if post_file.is_file() else ""
    if edition and validate_facts({**edition, "caption": post.partition("\n\n#")[0] or edition.get("caption", "")})["status"] == "BLOCKED":
        raise ValueError("Cần xử lý dữ kiện nghiêm trọng trước khi đăng Facebook.")
    stages = read_json(folder / "stage_status.json", {}).get("stages", {})
    if stages.get("video", {}).get("status") in {"failed", "running"}:
        raise ValueError("Cần hoàn tất video của bản tin hiện tại trước khi đăng Facebook.")
    page, page_token, version, app, user_token = facebook_config()
    if not (re.fullmatch(r"\d+", page) and re.fullmatch(r"\d+", app)
            and re.fullmatch(r"v\d+\.\d+", version) and page_token and user_token):
        raise ValueError("Thiếu Page ID, App ID, Graph API version hoặc Access Token hợp lệ.")
    video = folder / "video.mp4"
    if not video.is_file():
        raise ValueError("Lượt chạy này chưa có video.")
    if not post_file.is_file():
        raise ValueError("Lượt chạy này chưa có bài đăng.")
    caption = post
    receipt = folder / "publish_result.json"
    outcomes = []

    def request(stage, url, required, **options):
        try:
            response = requests.post(url, timeout=(10, 180), allow_redirects=False, **options)
        except requests.RequestException as error:
            outcomes.append({"stage": stage, "error": type(error).__name__})
            raise RuntimeError(f"Meta {stage}: {type(error).__name__}.") from None
        entry = {"stage": stage, "http_status": response.status_code}
        outcomes.append(entry)
        try:
            result = response.json()
        except ValueError:
            raise RuntimeError(f"Meta {stage}: phản hồi thiếu JSON.") from None
        if not isinstance(result, dict) or not response.ok or not result.get(required):
            detail = result.get("error", {}) if isinstance(result, dict) else {}
            if isinstance(detail, dict) and type(detail.get("code")) is int:
                entry["error_code"] = detail["code"]
            raise RuntimeError(f"Meta {stage}: HTTP {response.status_code}, thiếu kết quả thành công.")
        return result[required]

    if receipt.exists():
        existing = read_json(receipt)
        if existing and existing.get("video_id"):
            return existing
        raise ValueError("Đã có lần gửi cho video này. Đối chiếu trạng thái trong publish_result.json.")
    try:
        with receipt.open("x", encoding="utf-8") as stream:
            stream.write('{"status":"in_progress"}')
    except FileExistsError:
        raise ValueError("Video này đang được gửi.") from None

    base = f"https://graph.facebook.com/{version}"
    reached_publish = False
    try:
        session = request(
            "create_upload", f"{base}/{app}/uploads", "id",
            data={"file_name": video.name, "file_length": video.stat().st_size,
                  "file_type": "video/mp4", "access_token": user_token},
        )
        if not isinstance(session, str) or not re.fullmatch(r"upload:[A-Za-z0-9_:=?&%-]+", session):
            raise RuntimeError("Meta trả về upload session không hợp lệ.")
        with video.open("rb") as stream:
            handle = request(
                "upload", f"{base}/{session}", "h", data=stream,
                headers={"Authorization": f"OAuth {user_token}", "file_offset": "0"},
            )
        reached_publish = True
        video_id = request(
            "publish", f"https://graph-video.facebook.com/{version}/{page}/videos", "id",
            data={"access_token": page_token, "title": "AI News Studio",
                  "description": caption, "fbuploader_video_file_chunk": handle},
        )
        if not re.fullmatch(r"[0-9_]+", str(video_id)):
            raise RuntimeError("Meta trả về Video ID không đúng định dạng.")
    except (RuntimeError, OSError) as error:
        write_json(receipt, {
            "status": "unverified" if reached_publish else "upload_failed",
            "outcomes": outcomes, "time": timestamp(),
        })
        log("Facebook", str(error))
        raise
    result = {"status": "accepted", "video_id": str(video_id), "outcomes": outcomes, "time": timestamp()}
    write_json(receipt, result)
    log("Facebook", f"Meta đã nhận video | Video ID {video_id}.")
    return result
