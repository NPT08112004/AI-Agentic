# AI News Studio

AI News Studio là dự án Python dùng để lấy tin từ Google News và RSS, biên tập bản tin, chạy tác vụ theo lịch, điều phối agent theo mục tiêu và xuất video, podcast, caption cùng danh sách nguồn.

## Cấu trúc thư mục

```text
.
├── app.py                 # Điểm vào Streamlit, trang Tổng quan, Nhiệm vụ 13 và 14
├── studio_pages.py         # Trang Agentic AI và Media Studio
├── studio_research.py      # Bộ lọc Research và phần hiển thị nguồn tin
├── studio_ui.py            # Thành phần giao diện dùng chung
├── agents/                # News Agent, Research Agent và Editor Agent
├── core/                  # Pipeline, bộ điều phối, kiểm tra chất lượng và lưu trữ
├── services/              # Tạo âm thanh, dựng video và xuất bản
├── scripts/               # Điểm vào dòng lệnh của các nhiệm vụ 13–16
├── data/                  # Danh sách feed RSS và dữ liệu mô phỏng
├── assets/                # CSS của giao diện
├── .streamlit/            # Cấu hình giao diện Streamlit
├── docs/                  # Tài liệu từng nhiệm vụ và hướng dẫn sử dụng
├── outputs/               # Bản tin, nhật ký và media tạo trên máy
├── tests/                 # Kiểm thử các luồng chính
└── requirements.txt       # Danh sách thư viện Python
```

## Mã nguồn theo nhiệm vụ

| Nhiệm vụ | Điểm vào | Code chính |
| --- | --- | --- |
| **13 · Hai AI Agent** | [`scripts/task13.py`](scripts/task13.py), [`app.py`](app.py) · `digest_page()` | [News Agent](agents/news_agent.py) thu thập và lọc tin. [Research Agent](agents/research_agent.py) tìm tin theo từ khóa và bổ sung nguồn. [Editor Agent](agents/editor_agent.py) biên tập và tạo kịch bản. |
| **14 · Automation** | [`scripts/task14.py`](scripts/task14.py), [`app.py`](app.py) · `automation_page()` | `main()` thiết lập lịch. `run_once()` lấy tin mới, lọc trùng và ghi kết quả. `history()` đọc lịch sử chạy. |
| **15 · Agentic AI** | [`scripts/task15.py`](scripts/task15.py), [`studio_pages.py`](studio_pages.py) · `agentic_page()` | [Bộ điều phối](core/agentic_controller.py) lập kế hoạch qua `plan_for()`, gọi công cụ và xử lý vòng sửa qua `run_controller()`. [Bộ kiểm tra](core/quality_checker.py) đánh giá kết quả. |
| **16 · Media Studio** | [`scripts/task16.py`](scripts/task16.py), [`studio_pages.py`](studio_pages.py) · `media_page()` | [Audio Service](services/audio_service.py) tạo MP3. [Video Service](services/video_service.py) dựng slide và ghép MP4. [Publisher](services/publisher.py) xuất caption, nguồn và xử lý gửi video lên Facebook Page khi có xác nhận. |

[Pipeline dùng chung](core/pipeline.py) nối bước lấy tin với biên tập. [AI Provider](core/ai_provider.py) quản lý các lượt gọi Gemini và Ollama.

## Luồng hoạt động toàn ứng dụng

```mermaid
flowchart TD
    N13["NV13 · Chọn chủ đề và chạy hai agent"]
    N14["NV14 · Lịch chạy hoặc chạy ngay"]
    N15["NV15 · Nhập mục tiêu"]
    N16["NV16 · Chọn chủ đề và định dạng"]
    Plan["Lập kế hoạch và chọn công cụ"]
    Seen["Đọc các tin đã xử lý"]
    Fetch["Lấy tin từ Google News, RSS hoặc Hybrid"]
    Filter["Chuẩn hóa, lọc ngày, loại trùng và chọn tối đa 5 tin"]
    Edit["Editor Agent tạo bản tin, kịch bản và caption"]
    Check["NV15 · Đánh giá và quyết định có cần sửa"]
    Save["Lưu bản tin JSON và nhật ký theo nhiệm vụ"]
    Review["Xem nguồn và chọn xuất"]
    Media["Edge TTS + Pillow + FFmpeg"]
    Files["MP3, MP4, caption và danh sách nguồn"]
    Publish["Facebook Page khi đã cấu hình và xác nhận"]

    N13 --> Fetch
    N14 --> Seen --> Fetch
    N15 --> Plan --> Fetch
    N16 --> Fetch
    Fetch --> Filter --> Edit
    Edit -->|"13, 14"| Save
    Edit -->|"15"| Check
    Check -->|"Bổ sung nguồn tối đa một lần"| Fetch
    Check -->|"Biên tập lại tối đa một lần"| Edit
    Check -->|"Văn bản"| Save
    Check -->|"Media"| Review
    Edit -->|"16"| Review
    Review -->|"Chỉ xuất văn bản"| Save
    Review -->|"Xuất media"| Media
    Save -->|"14 có bật tạo media"| Media
    Media --> Files --> Publish
```

Streamlit dùng để thao tác và xem kết quả. Scheduler Nhiệm vụ 14 chạy trong terminal. Nhiệm vụ 15 chạy qua CLI có thể gọi công cụ media trực tiếp theo mục tiêu. Khi dùng Research trên giao diện, người dùng xem nguồn trước khi tạo media. Luồng tạo tệp kết thúc ở gói xuất trên máy. Nút Facebook nằm ở bước chia sẻ.

- [Báo cáo 13 · Hai AI Agent](docs/NHIEM_VU_13.md)
- [Báo cáo 14 · Automation](docs/NHIEM_VU_14.md)
- [Báo cáo 15 · Agentic AI](docs/NHIEM_VU_15.md)
- [Báo cáo 16 · Video và podcast](docs/NHIEM_VU_16.md)

## Giọng đọc tiếng Việt cục bộ

Media Studio có thể dùng Piper khi Edge TTS mất kết nối. Cài thêm một lần trong môi trường ảo của dự án.

```powershell
.\.venv\Scripts\python.exe -m pip install "piper-tts>=1.3,<2"
.\.venv\Scripts\python.exe -m piper.download_voices --download-dir data/cache/piper vi_VN-vais1000-medium
```

Chọn **Tiếng Việt cục bộ (Piper)** trong danh sách giọng đọc hoặc bấm **Tạo giọng đọc bằng Piper** tại lượt xuất đã lưu. Ứng dụng có thể chuyển tự động nếu Edge TTS lỗi trước khi có đoạn hoàn chỉnh. Nếu đã lưu audio từ Edge TTS, hãy chọn Piper khi muốn tạo lại toàn bộ giọng đọc bằng cùng một giọng. Model tiếng Việt dùng bộ dữ liệu VAIS 1000. [Thẻ model và thông tin bộ dữ liệu](https://huggingface.co/rhasspy/piper-voices/blob/main/vi/vi_VN/vais1000/medium/MODEL_CARD).

## Công nghệ sử dụng

| Phần | Công nghệ |
| --- | --- |
| Ngôn ngữ và giao diện | Python 3.11/3.12, Streamlit, CSS |
| Nguồn tin và thu thập | Google News RSS, RSS của nhà xuất bản, Feedparser, Requests |
| Tích hợp AI | Google Gen AI SDK, Gemini, Google Search Grounding và Ollama tùy chọn |
| Tự động hóa | Schedule |
| Âm thanh và video | Edge TTS, Pillow, FFmpeg, ImageIO-FFmpeg |
| Chia sẻ | Xuất MP4, MP3 và caption trên máy, tích hợp Facebook Graph API tùy chọn |
| Lưu trữ, cấu hình và kiểm thử | JSON, python-dotenv, pytest |
