# Hướng dẫn sử dụng AI News Studio

Kịch bản dưới đây dùng Google News RSS để lấy tin thật, tạo bản tin văn bản, chạy lịch thử và xuất một gói MP3/MP4. Bạn có thể trình diễn bằng Streamlit hoặc chạy các lệnh tương ứng trong PowerShell.

## 1. Chuẩn bị trên Windows

Mở PowerShell tại thư mục chứa `app.py`, sau đó chạy:

```powershell
.\setup.bat
.\run.bat
```

Mở địa chỉ Streamlit in ra trong terminal, thường là `http://localhost:8501`. Giữ cửa sổ này mở trong lúc sử dụng giao diện. Mở thêm một cửa sổ PowerShell tại cùng thư mục nếu muốn chạy lịch hoặc chạy lệnh demo.

- **Google News** là nguồn mặc định trên giao diện. Mỗi lượt tìm lấy RSS thật, có thể chạy khi chưa cấu hình API key. Nếu không có LLM, nhật ký ghi ứng dụng đang dùng quy tắc để chọn và biên tập.
- **Hybrid** kết hợp Google News và RSS đã cấu hình. Dùng khi muốn tìm thêm mô tả hoặc nội dung công khai từ bài gốc nếu được phép.
- **Mô phỏng** dùng để demo với dữ liệu mẫu. Đặt `DEMO_MODE=true` trước khi mở Streamlit và chọn **RSS hiện tại**. Để dùng Google News thật, chọn lại nguồn **Google News**.
- **Gemini và Ollama** là tùy chọn. Xem [hướng dẫn Research Agent](RESEARCH_AGENT.md) để cấu hình Gemini. Với Ollama, tải model bằng `ollama pull qwen2.5:3b` rồi đặt `AI_PROVIDER=ollama` và `DEMO_MODE=false` trong `.env`. Edge TTS cần Internet để tạo giọng đọc.

## 2. Nhiệm vụ 13 · Tìm và biên tập tối đa 5 tin

1. Mở **13 · AI Agents** → **Nguồn và bộ lọc Research**.
2. Chọn **Google News**, nhập **Trí tuệ nhân tạo**, đặt **7 ngày**, **5 tin** và **Tiếng Việt**.
3. Bấm **Tìm tin trên Google News**. Mở phần **Kết quả nghiên cứu và nguồn tham khảo** để xem từ khóa, ngày, nhà xuất bản và đường dẫn.
4. Chuyển giữa các tab **Bản tin đã biên tập**, **Nguồn RSS** và **Kịch bản**. Chỉ ra phần dữ liệu gốc và phần Editor Agent tạo. Nếu một mục chỉ có tiêu đề, ứng dụng ghi rõ **Chỉ có tiêu đề**. Số tin có thể ít hơn 5 khi nguồn trả về ít bài phù hợp.

**Kết quả cần thấy** · Một danh sách từ 0 đến 5 tin và file `outputs/task13_result.json`. Nếu muốn cho thấy phần biên tập từ mô tả dài hơn, chạy lại với **Hybrid** và xem trạng thái nguồn của từng tin.

## 3. Nhiệm vụ 14 · Chạy ngay và chạy theo lịch

1. Mở **14 · Automation**. Chọn **Google News** hoặc **Hybrid** và nhập một chủ đề, ví dụ **Công nghệ**.
2. Bấm **Chạy ngay một lần**. Giữ tùy chọn **Tạo thêm podcast và video** ở trạng thái tắt cho lượt demo lịch văn bản. Mục **Hoạt động gần đây** hiển thị thời điểm, trạng thái và số tin mới.
3. Để chứng minh lịch tự chạy, chọn **Mỗi N phút**, nhập **1**, rồi dùng lệnh trong **Lệnh chạy định kỳ** ở terminal thứ hai. Giữ terminal mở trong lúc chuyển sang Nhiệm vụ 15. Khi quay lại, xem lượt chạy mới trong terminal hoặc mở lại trang Automation để cập nhật lịch sử.
4. Để cấu hình lịch ngày, chọn **Mỗi ngày**, đặt giờ **08:00** và dùng lệnh có `--at 08:00`. Lịch dùng giờ của máy và dừng cùng tiến trình terminal. Nhấn **Ctrl+C** sau khi demo.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.task14 --topic "Công nghệ" --source google-news --interval 1 --days 7 --count 5
```

**Kết quả cần thấy** · Nhật ký `outputs/task14_*/automation_log.json`. Khi danh sách nguồn vẫn như cũ, lượt tiếp theo có thể báo `no_new` vì các tin đã được xử lý. Nếu bật thêm media theo lịch, nên chọn **Hybrid** để có mô tả; khi tất cả mục chỉ có tiêu đề, luồng theo lịch hiện lưu bản văn bản và ghi lỗi tạo media. Có thể tạo **điểm tiêu đề** từ giao diện Media Studio.

## 4. Nhiệm vụ 15 · Thay đổi mục tiêu để xem agent chọn công cụ

1. Mở **15 · Agentic AI**, chọn **Tự chọn nguồn** trong phần Research.
2. Giữ **Định dạng đầu ra** ở **Theo mục tiêu**. Nhập **“Tìm tin về Trí tuệ nhân tạo và tạo bản tin văn bản”**, rồi bấm **Thực hiện mục tiêu**.
3. Xem **Dòng thời gian thực thi**, các công cụ được chọn, điểm chất lượng và số vòng sửa. Khi thiếu dữ liệu, bộ điều phối có thể nghiên cứu bổ sung hoặc biên tập lại tối đa một vòng.
4. Đổi mục tiêu thành **“Tìm tin về Trí tuệ nhân tạo và tạo podcast”**. So sánh kế hoạch để thấy bước tạo âm thanh. Ở chế độ Research, giao diện cho xem nguồn trước. Bấm nút tạo media ở cuối bản tin nếu muốn chạy bước xuất.
5. Muốn minh họa vòng sửa trong môi trường kiểm thử, chạy `.\.venv\Scripts\python.exe -m pytest -q -k single_repair`. Test này dùng dữ liệu mô phỏng được rút còn một tin.

**Kết quả cần thấy** · Kế hoạch, điểm chất lượng và nhật ký dưới `outputs/task15_*/`. Hiển thị **Kế hoạch theo quy tắc** nghĩa là lượt đó chạy bằng quy tắc. Trạng thái **Kế hoạch theo AI** chỉ xuất hiện khi bộ điều phối nhận kết quả hợp lệ từ LLM.

## 5. Nhiệm vụ 16 · Tạo MP4, MP3 và gói bài đăng

1. Mở **16 · Media Studio** → **Nguồn và bộ lọc Research**. Chọn **Google News**, nhập **Trí tuệ nhân tạo**, đặt **7 ngày** và **5 tin**.
2. Chọn **Video và podcast**, chọn giọng **Nam Minh** hoặc **Hoài My**, rồi bấm **Nghiên cứu và xem nguồn**.
3. Kiểm tra tiêu đề, link nguồn và kịch bản. Nếu tin có mô tả, bấm **Xuất bản tin đã duyệt**. Nếu tất cả tin chỉ có tiêu đề và link hợp lệ, bấm **Xuất dạng điểm tiêu đề**. Video và lời đọc sẽ dùng tiêu đề kèm tên nguồn.
4. Khi render xong, vào **Thư viện bản tin** để chọn lượt xuất. Phát thử video, podcast và dùng các nút **Tải MP4**, **Tải MP3**, **Tải caption** hoặc **Tải nguồn**.
5. Nếu Edge TTS lỗi, gói văn bản, caption và nguồn vẫn được ghi. Với lượt Google News chỉ có tiêu đề, chọn lượt đó trong thư viện rồi bấm **Xuất dạng điểm tiêu đề** để thử lại mà không cần tìm tin mới.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.task16 --topic "Trí tuệ nhân tạo" --source google-news --days 7 --count 5 --output both --headline-digest
```

**Kết quả cần thấy** · Thư mục `outputs/task16_*/` có `video.mp4`, `podcast.mp3`, `caption.txt` và `sources.txt` khi render thành công. Các file được tạo trên máy sau mỗi lượt. Nếu có cấu hình và quyền Facebook Page, giao diện cho xem trước nội dung, tick xác nhận rồi bấm **Đăng lên Facebook Page**. Trạng thái **Sẵn sàng đăng — chưa xuất bản** nghĩa là đã có gói file để đăng thủ công.

## 6. Kịch bản trình bày trong 6 phút

| Thời gian | Thao tác | Điều cần nói |
| --- | --- | --- |
| **0:00–0:40** | Mở **Tổng quan**, chỉ bốn mục điều hướng. | Một quy trình lấy tin được dùng lại cho bốn nhiệm vụ. |
| **0:40–1:40** | Chạy Nhiệm vụ 13 với Google News, mở một nguồn và tab Kịch bản. | News Agent hoặc Research Agent chuẩn bị danh sách tin; Editor Agent biên tập danh sách đó. |
| **1:40–2:15** | Khởi chạy Automation mỗi phút trong terminal riêng. | Scheduler quyết định thời điểm chạy và lọc tin đã xử lý. |
| **2:15–4:00** | Chạy Nhiệm vụ 15 với mục tiêu văn bản, rồi đổi sang podcast. | Mục tiêu thay đổi danh sách công cụ. Dòng thời gian và điểm chất lượng cho biết hệ thống đã thực hiện gì. |
| **4:00–4:45** | Quay lại xem nhật ký scheduler. | Giải thích trạng thái có tin mới hoặc `no_new` và chỉ thời điểm thực thi. |
| **4:45–6:00** | Mở bản đã xuất trước trong Media Studio, phát thử MP4 và MP3, mở caption và nguồn. | Đây là gói bài đăng đã tạo. Chỉ nói đã đăng khi Facebook trả kết quả thành công và có Video ID. |

Trước buổi demo, nên tạo một lượt MP3/MP4 và mở thử hai file để bảo đảm có sẵn sản phẩm trình chiếu nếu Edge TTS phản hồi chậm.
