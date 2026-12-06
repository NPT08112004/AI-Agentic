# Nhiệm vụ 14 · Automation

## Mục tiêu và phạm vi

Chạy định kỳ công việc tìm tin mới và biên tập bản tin. Người dùng đặt lịch mỗi ngày theo giờ máy hoặc khoảng cách tính bằng phút. Luồng ghi lịch sử và dùng lại danh sách bài đã xử lý để lọc trùng qua nhiều lần chạy.

Đầu vào gồm chủ đề, nguồn tìm kiếm, thời gian, số tin và tùy chọn tạo media. Đầu ra chính là bản tin mới nếu có và nhật ký của mỗi lượt.

## Sơ đồ xử lý

```mermaid
flowchart TD
    A["Đặt lịch hoặc chạy ngay"]
    B["Đọc trạng thái theo chủ đề và chế độ dữ liệu"]
    C["Lấy ứng viên mới và bỏ URL hoặc tiêu đề đã xử lý"]
    D{"Còn tin mới?"}
    E["Ghi no_new vào lịch sử"]
    F["Biên tập, lưu news.json và cập nhật tin đã xử lý"]
    G{"Có chọn tạo media?"}
    H["Lưu trạng thái chờ và tạo media, kể cả dạng điểm tiêu đề"]
    I{"Xuất thành công?"}
    J["Ghi ok"]
    K["Giữ bản tin và thử xuất lại trong lượt có media kế tiếp"]

    A --> B --> C --> D
    D -->|"Không"| E
    D -->|"Có"| F --> G
    G -->|"Không"| J
    G -->|"Có"| H --> I
    I -->|"Có"| J
    I -->|"Không"| K
```

## Chi tiết các bước và mã nguồn

| Bước | Dữ liệu và cách xử lý | Mã nguồn |
| --- | --- | --- |
| 1. Kích hoạt | `--once` chạy một lần. `--interval N` dùng lịch lặp N phút. `--at HH:MM` chạy hằng ngày theo giờ máy. Giao diện hỗ trợ **Bật lịch**, **Dừng lịch** và chạy thử ngay. Có thể chạy độc lập qua lệnh terminal. | [`app.py`](../app.py) · `automation_page()` · [`services/local_scheduler.py`](../services/local_scheduler.py) · `LocalScheduler` · [`scripts/task14.py`](../scripts/task14.py) · `main()` |
| 2. Đọc trạng thái | `run_once()` đọc lịch sử URL và tiêu đề đã chuẩn hóa trong `outputs/automation/`. Khóa theo trạng thái giúp hai lượt cùng chủ đề và chế độ dữ liệu tránh xử lý đồng thời. | [`scripts/task14.py`](../scripts/task14.py) · `run_once()`, `job_lock()` |
| 3. Lọc và xử lý mới | Truyền danh sách đã xử lý vào pipeline để lọc trước biên tập. Khi còn tin mới, ghi `news.json`. Nếu có yêu cầu media, gọi bộ xuất MP3 và MP4. | [`core/pipeline.py`](../core/pipeline.py) · `run_agents()` · [`services/publisher.py`](../services/publisher.py) · `export_bundle()` |
| 4. Hoàn tất lượt | Lưu giờ bắt đầu, kết thúc, số tin mới, số lượt gọi AI và trạng thái `ok`, `no_new`, `busy` hoặc `error`. Danh sách tin đã xử lý cập nhật khi bản văn bản đã lưu. Trạng thái media ghi riêng để lượt thử lại dùng chính bản tin cũ. | [`scripts/task14.py`](../scripts/task14.py) · `run_once()`, `history()` |

## Chạy thử và ghi kết quả

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.task14 --topic "Công nghệ" --source google-news --once
& $python -m scripts.task14 --topic "Công nghệ" --source google-news --interval 1
```

Trên giao diện, chọn **Lên lịch**, đặt giờ hoặc số phút, bấm **Bật lịch** và theo dõi lần chạy tới. Bấm **Dừng lịch** sau khi quan sát kết quả. Khi chạy bằng lệnh, giữ terminal mở và dùng **Ctrl+C** để dừng. Có thể thay `--interval 1` bằng `--at 08:00` khi minh họa lịch hằng ngày.

Đối chiếu **Lịch sử gần đây** trong Streamlit với `outputs/task14_*/automation_log.json`. Trạng thái `no_new` là kết quả hợp lệ khi feed vẫn chứa các bài đã xử lý. Scheduler mỗi phút đã được chạy thử trong terminal. Luồng chạy ngay cũng đã lấy tin thật từ Google News. Xem [hướng dẫn sử dụng](HUONG_DAN_SU_DUNG.md) để trình bày hai phần này.

## Giới hạn cần nêu trong báo cáo

Lịch từ giao diện chạy trong tiến trình Streamlit. Lịch từ CLI chạy trong terminal. Khi đóng tiến trình, cần bật lại lịch sau khi mở chương trình. Với `--media`, bản tin thật chỉ có tiêu đề và nguồn hợp lệ sẽ xuất theo dạng **điểm tiêu đề**. Khi dịch vụ media lỗi, lần chạy kế tiếp có bật media sẽ thử xuất lại bản tin đã lưu. Sau khi xuất, mở **Video & podcast → Thư viện bản tin** để chọn lượt ghi **Theo lịch**. Bước đăng Facebook đi qua luồng chia sẻ riêng của Nhiệm vụ 16.
