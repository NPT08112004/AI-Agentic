# AI News Studio · Báo cáo Free First

Kiểm chứng ngày 06/12/2026, giờ Việt Nam. General News mặc định lấy tối đa 5 tin trong 24 giờ từ Google News RSS và RSS nhà xuất bản. Khi môi trường thiếu LLM, lượt chạy lưu Research và báo trạng thái biên tập giới hạn.

## Cập nhật cấu hình provider

Sau lượt kiểm chứng ban đầu, Ollama đã được cài trên Windows và AI News Studio đã gọi thành công model local `qwen2.5:1.5b-instruct`. Model trả JSON hợp lệ trong bài kiểm tra kết nối và biên tập thành công một tin thật qua Editor Agent. Hai lần thử với 5 tin bị từ chối vì phản hồi không đạt yêu cầu JSON.

Sau khi chủ dự án xác nhận Free Tier và billing chưa bật, Gemini được cấu hình làm provider ưu tiên, với Ollama local làm dự phòng. `gemini-2.5-flash-lite` trả HTTP 404 cho dự án này. `gemini-3.1-flash-lite` đã biên tập thành công cả 5 tin trong lượt Research lưu sẵn. [Bảng giá Google AI Studio](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite).

**VERIFIED** · Lượt tiếp tục `task16_20261206_090525_9fe77d0f` hoàn tất với 1 lần gọi biên tập Gemini và không gửi bài lên Facebook. FFmpeg giải mã thành công mọi stream của podcast (90,77 giây) và video (90,75 giây). [Bài đăng](../outputs/task16_20261206_090525_9fe77d0f/caption.txt) · [Podcast](../outputs/task16_20261206_090525_9fe77d0f/podcast.mp3) · [Video](../outputs/task16_20261206_090525_9fe77d0f/video.mp4).

## Kiểm thử ban đầu

| Hạng mục | Trạng thái | Kết quả |
| --- | --- | --- |
| Pytest | VERIFIED | 33 kiểm thử đạt trong 12,78 giây. Có một cảnh báo của urllib3 về dependency SOCKS tùy chọn. |
| Google News RSS và RSS nhà xuất bản | VERIFIED | HTTP 200 từ Google News, 26 mục đầu vào và 30 ứng viên sau khi kết hợp nguồn. Lượt chọn cuối có 5 tin thuộc 5 nhóm chủ đề. |
| Research miễn phí | VERIFIED | 5/5 tin có ngày, URL nhà xuất bản và trích đoạn bài gốc. Một trích đoạn dùng cache hợp lệ; bốn trích đoạn được lấy trong lượt chạy. |
| Biên tập AI, bài đăng và media của lượt General News | BLOCKED | Ollama local không phản hồi và máy chưa có model đã cài. Gemini thiếu cấu hình. 0 lời gọi LLM, 0 lời gọi TTS và 0 lần xuất bản Facebook trong lượt này. |
| Edge TTS, Pillow và FFmpeg | VERIFIED | Kiểm tra riêng bằng một tin RSS thật, biên tập theo quy tắc. FFmpeg giải mã toàn bộ MP3 và MP4 dài 30,12 giây. Video H.264/AAC, 720×1280, 24 FPS. |
| Thử lại bước xuất | VERIFIED | Thử lại trên cùng run ID của lượt kiểm tra media, giữ nguyên cả 3 track âm thanh đã tạo và tạo lại video. |
| Scheduler và chống trùng | PARTIAL | 4 lượt thực tế, gồm 2 lượt từ CLI `--interval 1 --runs 2`. Mỗi lượt chọn 5 tin và ghi `ai_blocked`. So sánh 20 tin cho kết quả 0 URL hoặc tiêu đề chuẩn hóa trùng. CLI tự dừng sau lượt thứ hai. Biên tập và tạo sản phẩm theo lịch đang chờ provider. |
| Agentic Controller | PARTIAL | Kiểm tra phân nhánh bài đăng, podcast, video và giới hạn lập lại kế hoạch qua bộ kiểm thử. Lập kế hoạch bằng LLM trực tiếp đang chờ provider. |
| Streamlit | VERIFIED | Smoke test mở các trang và kiểm tra nút chạy General News cùng các lựa chọn sản phẩm. |
| Facebook Publisher | BLOCKED | Có kiểm thử mock cho bước xác nhận và phản hồi Meta. Môi trường chưa cấu hình token và chưa gửi bài công khai. |

## Tệp đầu ra và thời gian

**Lượt General News** `task16_20261206_090525_9fe77d0f` mất **15,11 giây** trong lần chạy đầu tiên, gồm 5 tin thật và 5 tin Research thành công. CLI trả mã thoát 1 vì khi đó thiếu provider. Lần tiếp tục lưu kết quả hoàn chỉnh vào cùng thư mục. [news.json](../outputs/task16_20261206_090525_9fe77d0f/news.json) · [sources.txt](../outputs/task16_20261206_090525_9fe77d0f/sources.txt) · [execution_log.json](../outputs/task16_20261206_090525_9fe77d0f/execution_log.json).

**Lượt kiểm tra media riêng** `task16_20261206_090540_906bf2d3` gồm [bài đăng theo quy tắc](../outputs/task16_20261206_090540_906bf2d3/caption.txt), [podcast.mp3](../outputs/task16_20261206_090540_906bf2d3/podcast.mp3), [video.mp4](../outputs/task16_20261206_090540_906bf2d3/video.mp4) và [nguồn](../outputs/task16_20261206_090540_906bf2d3/sources.txt). Tất cả nằm cùng thư mục với `news.json` mang run ID đó. Media được tạo trong lần kiểm tra này từ tin thật.

Lịch chạy lúc 09:03:52 và 09:05:01 ghi ở [lượt thứ nhất](../outputs/task14_20261206_090352_68eccf3c/automation_log.json) và [lượt thứ hai](../outputs/task14_20261206_090501_72f97b18/automation_log.json). Hai lượt CLI bắt đầu lúc 09:08:59 và 09:10:17, mất lần lượt 18 và 17 giây. [Lượt CLI thứ nhất](../outputs/task14_20261206_090859_8988ee19/automation_log.json) · [Lượt CLI thứ hai](../outputs/task14_20261206_091017_1bafd745/automation_log.json).

Các thư mục trong `outputs/` lưu trên máy và được Git bỏ qua.

## Chạy và tiếp tục một lượt đã lưu

```powershell
.\.venv\Scripts\python.exe -m scripts.task16
.\.venv\Scripts\python.exe -m scripts.task14 --interval 1 --runs 2 --output text
.\.venv\Scripts\python.exe -m scripts.task16 --retry-run task16_20261206_090525_9fe77d0f --resume-edit
```

General News hỗ trợ `--shuffle`, `--output text|audio|video|both` và `--no-post`. Để thử lại riêng bước xuất, dùng `--retry-run` với tên thư mục lượt chạy. Chỉ thêm `--resume-edit` khi cần chạy lại Editor Agent trên Research đã lưu. Các lệnh có `--topic` tiếp tục hỗ trợ tìm tin theo chủ đề.

## Provider và chi phí

- Google News RSS, RSS nhà xuất bản, crawler, Edge TTS, Pillow và FFmpeg hoạt động trong các kiểm tra trên mà không cần API key. Chi phí API trả phí đã phát sinh trong các lượt kiểm tra là **0**. Các lượt này không gọi Gemini, Tavily hoặc Facebook.
- `AI_PROVIDER=auto` dò Ollama qua địa chỉ loopback và chỉ chọn model local đã có. Ollama không yêu cầu API key. [Hướng dẫn Ollama trên Windows](https://docs.ollama.com/windows).
- `GEMINI_API_KEY` chỉ cần nếu dùng Gemini để lập kế hoạch, biên tập hoặc chạy Search Grounding tương tác. Để ưu tiên Gemini khi biên tập, cấu hình `AI_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.1-flash-lite` và `GEMINI_FREE_PROJECT_CONFIRMED=true` sau khi kiểm tra dự án Free đủ điều kiện và chưa bật billing. [Quản lý API key](https://aistudio.google.com/docs/api-key) · [Bảng giá và Free Tier](https://aistudio.google.com/docs/pricing).
- `FREE_ONLY=true` mặc định chặn yêu cầu Gemini khi thiếu xác nhận Free hoặc model ngoài danh sách cho phép. Live Mode áp dụng điều kiện Free. Khi nhận HTTP 429, provider giữ ngân sách tối đa 5 lần gọi gồm retry và chỉ có thể chuyển sang Ollama local đã phát hiện.
- Tavily chưa cần trong lượt đã thử vì RSS và bài gốc đủ dữ liệu cho cả 5 tin. Facebook token chỉ cần khi xuất bản lên Page sau khi người dùng xác nhận.

## Mã đã chỉnh sửa

| Phần | Tệp |
| --- | --- |
| Thu thập và Research | `agents/news_agent.py`, `agents/research_agent.py`, `core/rss_service.py`, `core/article_reader.py`. Gộp và lọc ứng viên mới, ưu tiên đa dạng chủ đề, đối chiếu URL, đọc bài công khai với Trafilatura và BeautifulSoup, cache trích đoạn, giới hạn 4 worker và lượt yêu cầu theo domain. |
| AI và điều phối | `agents/editor_agent.py`, `core/ai_provider.py`, `core/pipeline.py`, `core/agentic_controller.py`. Chọn provider, kiểm tra Free Mode, xác thực JSON, giữ URL nguồn từ Research và gắn run ID. |
| Điểm vào và xuất | `scripts/task13.py`, `scripts/task14.py`, `scripts/task16.py`, `services/publisher.py`, `services/audio_service.py`. Lịch chạy General News, xuất theo sản phẩm đã chọn, dùng lại track âm thanh, thử lại trên cùng lượt. |
| Giao diện | `app.py`, `studio_pages.py`, `studio_research.py`, `studio_ui.py`. Nút chạy tự động, tùy chọn sản phẩm, trạng thái công cụ, log và kết quả Research. |
| Cấu hình và kiểm thử | `.env.example`, `requirements.txt`, `tests/test_general_news.py`, `tests/test_research.py`, `tests/test_studio.py`. |

## Giới hạn còn lại

- Quy trình Gemini hoàn chỉnh đã được xác minh bằng cách tiếp tục từ Research của cùng run ID. Hai lượt CLI Scheduler trước đó chỉ xác minh nhận tin và chống trùng, do khi ấy chưa có Gemini.
- Số tin phụ thuộc vào ngày xuất bản, URL nguồn và dữ liệu có thể truy cập. Google News chỉ có RSS liên kết trung gian thì hệ thống thử liên kết hợp lệ hoặc đối chiếu RSS trước khi chọn ứng viên khác. Search Grounding hiện dành cho tra cứu tương tác.
- `partial_article` là trích đoạn lấy từ bài công khai. Điểm kiểm tra đo số lượng và bằng chứng đầu vào. Trạng thái `ai_status` ghi riêng kết quả biên tập.
