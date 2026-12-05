# Nhiệm vụ 16 · Video và podcast

## Mục tiêu và phạm vi

Chuyển bản tin đã chọn thành sản phẩm có thể phát và tải xuống. Người dùng xem nguồn trước, chọn giọng đọc và định dạng văn bản, podcast, video hoặc cả hai. Mỗi lượt xuất tạo một thư mục có bản tin, kịch bản, nguồn và nhật ký.

## Sơ đồ xử lý

```mermaid
flowchart TD
    A["Chọn từ khóa, nguồn, giọng đọc và định dạng"]
    B["Lấy tin và biên tập"]
    C["Xem nguồn và kịch bản"]
    D{"Chọn dạng xuất"}
    E["Lưu văn bản, caption và nguồn"]
    F["Chuẩn bị kịch bản đầy đủ hoặc điểm tiêu đề"]
    G["Edge TTS tạo giọng đọc từng đoạn"]
    H["FFmpeg ghép podcast MP3"]
    I["Pillow dựng slide và FFmpeg ghép video MP4"]
    J["Mở lượt xuất trong Thư viện"]
    K["Tải file để đăng thủ công"]
    L["Gửi Facebook Page sau khi xác nhận"]

    A --> B --> C --> D
    D -->|"Văn bản"| E --> J
    D -->|"Media"| F --> G --> H
    H -->|"Podcast"| J
    H -->|"Video hoặc cả hai"| I --> J
    J --> K
    J -->|"Có cấu hình và quyền"| L
```

## Chi tiết các bước và mã nguồn

| Bước | Dữ liệu và cách xử lý | Mã nguồn |
| --- | --- | --- |
| 1. Duyệt đầu vào | Người dùng chọn nguồn, từ khóa, số tin và định dạng. Giao diện dựng bản xem trước gồm nội dung, link và mức bằng chứng. | [`studio_pages.py`](../studio_pages.py) · `media_page()`, `reviewed_export()` |
| 2. Chọn cách biên tập | Tin có mô tả có thể dùng kịch bản biên tập. Nếu các tin thật chỉ có tiêu đề và link nguồn hợp lệ, có thể xuất **điểm tiêu đề**. Lời đọc, slide và caption ghi rõ dạng nội dung. | [`core/quality_checker.py`](../core/quality_checker.py) · `can_export_headline_digest()` · [`agents/editor_agent.py`](../agents/editor_agent.py) · `as_headline_digest()` |
| 3. Tạo podcast | Tạo giọng đọc cho lời dẫn, từng tin và lời kết. FFmpeg ghép các đoạn thành MP3. | [`services/audio_service.py`](../services/audio_service.py) · `make_audio()` |
| 4. Dựng video | Pillow tạo một slide mỗi tin. FFmpeg đo thời lượng giọng đọc, giữ slide theo đoạn tương ứng và ghép luồng hình H.264 với âm thanh AAC. Cấu hình mặc định là 720×1280, 24 FPS. | [`services/video_service.py`](../services/video_service.py) · `make_slide()`, `make_video()` |
| 5. Xuất file | Lưu bản tin, kịch bản, caption, nguồn và nhật ký theo thư mục lượt xuất. Media Studio cho phát thử và tải file. | [`scripts/task16.py`](../scripts/task16.py) · `export_edition()` · [`services/publisher.py`](../services/publisher.py) · `export_bundle()` |
| 6. Chia sẻ | Có thể tải gói để đăng thủ công. Facebook Page nhận MP4 kèm caption khi có quyền, cấu hình và xác nhận. Chỉ ghi thành công khi API trả Video ID. | [`services/publisher.py`](../services/publisher.py) · `publish_facebook()` |

## Chạy thử và ghi kết quả

```powershell
.\.venv\Scripts\python.exe -m scripts.task16 --topic "Trí tuệ nhân tạo" --source google-news --count 5 --output both --headline-digest
```

Kiểm tra `outputs/task16_*/news.json`, `script.txt`, `podcast.mp3`, `video.mp4`, `caption.txt`, `sources.txt` và `execution_log.json`. Một lượt từ 5 tiêu đề Google News thật đã tạo được MP3 và MP4. FFmpeg giải mã thành công hai file. Khi quay demo, mở **Thư viện bản tin**, phát hai file rồi chỉ ra caption và nguồn. Xem [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG.md).

## Giới hạn cần nêu trong báo cáo

Edge TTS cần Internet. Khi dịch vụ giọng đọc lỗi, bản tin văn bản, caption, nguồn và nhật ký vẫn có thể dùng để đối chiếu. Facebook Page cần cấu hình và quyền đăng bài. Khi video đã sẵn sàng, Media Studio hiển thị **Sẵn sàng đăng — chưa xuất bản**. Việc tạo file đã được kiểm chứng. Việc đăng thực tế lên Page còn cần một lượt xác nhận thành công. [Hướng dẫn Meta Video API](https://developers.facebook.com/documentation/video-api/guides/publishing)
