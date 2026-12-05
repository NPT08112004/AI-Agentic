# Nhiệm vụ 15 · Agentic AI

## Mục tiêu và phạm vi

Điều phối công cụ theo mục tiêu do người dùng nhập. Từ cùng một nguồn tin, hệ thống có thể lập kế hoạch cho bản tin văn bản, podcast hoặc video. Bộ điều phối đánh giá kết quả trung gian và quyết định lấy thêm dữ liệu hoặc biên tập lại tối đa một vòng.

Đầu vào gồm mục tiêu, từ khóa tùy chọn, chế độ nguồn, số lượng tin và định dạng đầu ra. Đầu ra gồm kế hoạch, bản tin, điểm chất lượng, cảnh báo và nhật ký thực thi.

## Sơ đồ xử lý

```mermaid
flowchart TD
    A["Nhập mục tiêu và tùy chọn"]
    B["Lập kế hoạch và đối chiếu danh sách công cụ"]
    C["Chọn nguồn, lấy tin và kiểm tra dẫn chứng"]
    D["Biên tập bản tin"]
    E{"Đánh giá và quyết định"}
    F["Bổ sung nguồn hoặc biên tập lại một vòng"]
    G{"Định dạng cần xuất?"}
    H["Trả bản tin văn bản"]
    I["Gọi công cụ âm thanh hoặc video"]
    J["Lưu kế hoạch, điểm, cảnh báo và nhật ký"]

    A --> B --> C --> D --> E
    E -->|"Cần bổ sung hoặc sửa"| F --> G
    E -->|"Tiếp tục hoặc trả phần có thể xử lý"| G
    G -->|"Văn bản"| H --> J
    G -->|"Podcast hoặc video"| I --> J
```

## Chi tiết các bước và mã nguồn

| Bước | Dữ liệu và cách xử lý | Mã nguồn |
| --- | --- | --- |
| 1. Xác định mục tiêu | `plan_for()` rút chủ đề, số tin và kiểu đầu ra từ mục tiêu. Bộ điều phối chỉ chấp nhận các chuỗi công cụ hợp lệ. Nếu LLM trả kế hoạch hợp lệ thì ghi nguồn là AI. Mặc định có kế hoạch theo quy tắc. | [`core/agentic_controller.py`](../core/agentic_controller.py) · `plan_for()`, `research_steps()` |
| 2. Chọn nguồn và thực thi | Danh sách công cụ gồm `search_google_news`, `search_rss`, `research_web` cho Hybrid, `crawl_article`, `verify_sources` và `edit_news`. Công cụ `collect_news` và `filter_news` phục vụ luồng RSS hiện tại. | [`core/agentic_controller.py`](../core/agentic_controller.py) · `run_controller()` và registry |
| 3. Đánh giá | Kiểm tra số lượng, liên quan, trùng lặp, nguồn, mức nội dung và định dạng. Điểm từ 0 đến 100, ngưỡng mặc định là 80. | [`core/quality_checker.py`](../core/quality_checker.py) · `evaluate()` |
| 4. Chọn hướng sửa | Thiếu tin, nguồn hoặc bằng chứng có thể dẫn tới tìm thêm nguồn. Bản biên tập chưa đủ có thể được làm lại. Với **Tự chọn nguồn**, lượt bổ sung có thể đổi sang Hybrid. Số vòng sửa tối đa là một. | [`core/agentic_controller.py`](../core/agentic_controller.py) · phần `Decision` và `Replanning` |
| 5. Trả kết quả | Đầu ra văn bản kết thúc bằng bản tin và nhật ký. Podcast/video gọi `generate_audio` hoặc `generate_video` khi đủ điều kiện. Trên giao diện Research, bộ điều phối lưu phần xem trước để người dùng xem nguồn rồi kích hoạt xuất media. | [`studio_pages.py`](../studio_pages.py) · `agentic_page()` · [`core/agentic_controller.py`](../core/agentic_controller.py) · `run_controller()` |

## Chạy thử và ghi kết quả

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.task15 --goal "Tìm 5 tin về Trí tuệ nhân tạo và tạo bản tin văn bản" --source auto
& $python -m pytest -q -k single_repair
```

Trên giao diện, chạy mục tiêu văn bản rồi đổi thành **“Tìm tin về Trí tuệ nhân tạo và tạo podcast”**. Mở phần kế hoạch ở cả hai lượt để so sánh công cụ. Kế hoạch podcast có bước tạo âm thanh. Với nút xem trước, nhật ký ghi rõ nếu media còn chờ thao tác của người dùng.

Các file để trích dẫn trong báo cáo nằm tại `outputs/task15_*/result.json`, `news.json` và `execution_log.json`. Chụp hoặc trích các mục `Generated Plan`, `Selected Tool`, `Evaluation Score`, `Decision` và `Replanning` nếu có. Lượt kiểm thử `single_repair` dùng dữ liệu mô phỏng rút còn một tin để tạo tình huống thiếu dữ liệu một cách lặp lại được. Xem [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG.md).

## Giới hạn cần nêu trong báo cáo

Mỗi lượt giới hạn tối đa 5 lần gọi LLM và 1 vòng sửa. Điểm là chỉ báo về dữ liệu và định dạng. Khi báo cáo một lượt demo, ghi rõ `plan.origin` là **AI** hay **quy tắc**. Danh sách công cụ hiện xử lý đến bước tạo file và cảnh báo. Bước gửi Facebook cần thao tác xác nhận riêng.
