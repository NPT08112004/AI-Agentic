# Tiến độ AI News Studio

- [x] Phase 1 — Cấu trúc và cấu hình môi trường.
- [x] Phase 2 — RSS, provider và hai agent.
- [x] Phase 3 — Nhiệm vụ 13.
- [x] Phase 4 — Automation.
- [x] Phase 5 — Agentic Controller.
- [x] Phase 6 — Media và xuất bản.
- [x] Phase 7 — Streamlit.
- [x] Phase 8 — Kiểm thử và tài liệu.

## Kiểm chứng thực tế

- Python 3.12.10 và thư viện đã được cài trong môi trường ảo. Đã kiểm tra import 15 module dự án.
- 13 nguồn RSS trong cấu hình đều trả dữ liệu. Nhiệm vụ 13 nhận 36 mục từ hai nguồn AI và xuất 5 tin theo quy tắc.
- Scheduler một phút đã thực thi thật và ghi 5 tin mô phỏng. Kiểm thử chống trùng cho thấy lượt thứ hai trả `no_new` với 0 lần gọi LLM.
- Nhiệm vụ 15 chạy mục tiêu bản tin văn bản từ terminal. Kiểm thử xác minh chọn định dạng theo mục tiêu và chỉ sửa một vòng khi fixture thiếu tin.
- Nhiệm vụ 16 hoàn thành với Edge TTS giọng Hoài My và 5 tin mô phỏng. FFmpeg giải mã MP3 và MP4, xác nhận video 720×1280, 24 FPS, H.264 và AAC. Cả hai file dài xấp xỉ 1 phút 20 giây.
- Streamlit chạy với HTTP 200. Kiểm thử giao diện qua cả năm trang, điều khiển lịch theo giờ và thao tác Nhiệm vụ 13, 15.
- Pytest đạt 17 kiểm thử. Facebook API kiểm thử qua mock. Gemini, Ollama và xuất bản lên Facebook Page thật chưa được kiểm chứng.

## Kết quả demo

- [Bản tin RSS](outputs/task13_result.json)
- [Podcast](outputs/task16_20261205_234626_75bde00f/podcast.mp3)
- [Video dọc](outputs/task16_20261205_234626_75bde00f/video.mp4)
- [Caption](outputs/task16_20261205_234626_75bde00f/caption.txt)
- [Nguồn tham khảo](outputs/task16_20261205_234626_75bde00f/sources.txt)
