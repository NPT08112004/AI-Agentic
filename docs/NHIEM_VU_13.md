# Nhiệm vụ 13 · Hai AI Agent

## Mục tiêu và phạm vi

Xây dựng hai vai trò phối hợp trong cùng một lượt chạy. **News Agent** thu thập và chọn tin. **Editor Agent** nhận danh sách đã chọn rồi biên tập bản tin và tạo kịch bản. Chế độ Research mở rộng cách thu thập theo từ khóa và giữ lại dữ liệu để đối chiếu nguồn.

Đầu vào gồm chủ đề hoặc từ khóa, chế độ nguồn, khoảng ngày, ngôn ngữ và số tin cần chọn từ 1 đến 5. Đầu ra là một bản tin có các mục tin, kịch bản, caption và nguồn tham khảo.

## Sơ đồ xử lý

```mermaid
flowchart TD
    A["Nhập từ khóa, nguồn và số lượng"]
    B{"Chế độ lấy tin"}
    C["News Agent chọn các feed RSS theo chủ đề"]
    D["Research Agent tìm qua Google News, RSS hoặc Hybrid"]
    E["Chuẩn hóa, lọc và xếp hạng ứng viên"]
    F{"Cần tìm bổ sung?"}
    G["Thử nguồn hoặc truy vấn bổ sung"]
    H["Chuyển tối đa 5 tin sang Editor Agent"]
    I["Biên tập tiêu đề, mô tả, kịch bản và caption"]
    J["Hiển thị kết quả và lưu JSON"]

    A --> B
    B -->|"RSS hiện tại"| C --> E
    B -->|"Nguồn Research"| D --> E
    E --> F
    F -->|"Có"| G --> H
    F -->|"Đủ dữ liệu"| H
    H --> I --> J
```

## Chi tiết các bước và mã nguồn

| Bước | Dữ liệu và cách xử lý | Mã nguồn |
| --- | --- | --- |
| 1. Nhận yêu cầu | Thu thập chủ đề và thông số tìm kiếm từ giao diện hoặc lệnh CLI. | [`app.py`](../app.py) · `digest_page()` · [`scripts/task13.py`](../scripts/task13.py) · `run()` |
| 2. Lấy dữ liệu | Với RSS hiện tại, hệ thống chọn các feed theo nhóm chủ đề. Với Google News, ứng dụng truy vấn RSS theo từ khóa. Hybrid bổ sung feed của nhà xuất bản và có thể đọc phần bài công khai nếu được phép. | [`agents/news_agent.py`](../agents/news_agent.py) · `NewsAgent.collect()` · [`agents/research_agent.py`](../agents/research_agent.py) · `ResearchAgent.collect()` |
| 3. Chọn tin | Loại trùng URL và tiêu đề. Research lọc theo ngày nếu nguồn cung cấp ngày, ưu tiên nội dung khớp từ khóa và có mô tả. Khi thiếu tin, hệ thống thử bổ sung trong giới hạn của chế độ đã chọn. | [`core/rss_service.py`](../core/rss_service.py) · `deduplicate()` · [`agents/research_agent.py`](../agents/research_agent.py) · `select()`, `run()` |
| 4. Biên tập | Editor Agent giữ liên kết nguồn, viết phần biên tập và tạo lời dẫn. Khi nguồn chỉ có tiêu đề, bản tin ghi rõ mức dữ liệu đó. Ứng dụng dùng quy tắc nếu chưa có LLM phù hợp. | [`agents/editor_agent.py`](../agents/editor_agent.py) · `EditorAgent.edit()` |
| 5. Lưu và hiển thị | Ghi kết quả gần nhất vào `outputs/task13_result.json` và ghi bản sao theo lượt vào `outputs/task13_*/news.json`. | [`core/pipeline.py`](../core/pipeline.py) · `run_agents()` · [`scripts/task13.py`](../scripts/task13.py) · `run()` |

**Nhánh AI Research** · Trang 13 có tra cứu tương tác bằng Gemini Google Search Grounding. Khi Grounding khả dụng, kết quả và trích dẫn hiển thị trực tiếp cho người hỏi. Khi thiếu cấu hình hoặc dữ liệu Grounding, ứng dụng chuyển sang Google News RSS. Xem [hướng dẫn Research](RESEARCH_AGENT.md).

## Chạy thử và ghi kết quả

```powershell
.\.venv\Scripts\python.exe -m scripts.task13 --topic "Trí tuệ nhân tạo" --source google-news --days 7 --count 5
```

- Chụp phần bộ lọc và một thẻ tin có tên nhà xuất bản cùng đường dẫn.
- Mở tab **Nguồn RSS** và **Bản tin đã biên tập** để minh họa dữ liệu trước và sau khi biên tập. Kiểm tra thêm `research.mode`, `items`, `editor` và `ai_calls` trong bản JSON.
- Lượt thật đã kiểm chứng lấy được 5 tin từ Google News với từ khóa **Trí tuệ nhân tạo**. Các mục trong lượt đó chỉ có tiêu đề và đường dẫn. Ghi đúng **điểm tiêu đề** hoặc dùng Hybrid để tìm ví dụ có mô tả.
- Kịch bản thao tác trên giao diện nằm trong [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG.md).

## Giới hạn cần nêu trong báo cáo

Kết quả có thể ít hơn 5 khi nguồn thiếu bài phù hợp. Ngày và mô tả phụ thuộc vào nội dung nhà xuất bản cung cấp. Gemini/Ollama trực tiếp cần cấu hình và lượt kiểm chứng riêng. Editor Agent tạo kịch bản văn bản. Nhiệm vụ 16 dùng Pillow để dựng slide.
