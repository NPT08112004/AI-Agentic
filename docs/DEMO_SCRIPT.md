# Kịch bản demo · 6 phút

## Chuẩn bị

1. Chạy `.\setup.bat`. Đặt `DEMO_MODE=true` trong PowerShell hoặc `.env` để demo ổn định khi chưa có khóa API. Giữ một terminal riêng để chạy scheduler. Nếu dùng cấu hình Gemini đã xác nhận Free Tier, có thể trình bày thêm một lượt live.
2. Chạy `.\run.bat`. Nếu Edge TTS hoạt động, render thử `python -m scripts.task16` bằng Python của môi trường ảo và giữ sẵn thư mục kết quả mở trong Explorer.
3. Dùng chủ đề mô phỏng chưa chạy cho lần đầu demo Automation để thấy tin mới. Nếu chủ đề đã chạy, dùng trạng thái `no_new` để minh họa chống trùng.

## Trình bày

| Thời lượng | Thao tác |
| --- | --- |
| 0:00–0:40 | Mở Tổng quan. Giới thiệu hai agent dùng chung và nói rõ chế độ đang chạy. |
| 0:40–1:45 | Mở Nhiệm vụ 13. Chạy hai agent và chỉ ra nhật ký chọn năm tin, URL nguồn cùng bản tin đã biên tập. |
| 1:45–2:20 | Mở Nhiệm vụ 14. Chạy lệnh `--interval 1` trong terminal để lịch chạy trong lúc trình bày phần tiếp theo. Chỉ ra thời điểm lượt tới. |
| 2:20–4:15 | Mở Nhiệm vụ 15. Chạy mục tiêu bản tin văn bản và chỉ ra kế hoạch, registry, điểm. Đổi mục tiêu sang podcast để chỉ ra nhánh media. Nếu cần minh họa vòng sửa, chạy `python -m pytest -q -k single_repair` hoặc mở kiểm thử và giải thích dữ liệu rút còn một tin. |
| 4:15–4:45 | Quay lại terminal Nhiệm vụ 14 và mở lịch sử trong Streamlit. Giải thích vì sao lần sau không tạo trùng URL. |
| 4:45–6:00 | Mở Nhiệm vụ 16. Phát video và podcast đã render, mở caption và nguồn, chỉ trạng thái xuất bản. Nếu Edge TTS đang lỗi, trình bày gói văn bản và thông báo lỗi thực tế. |

**Câu chốt** · News Agent chọn nguồn và tin. Editor Agent biên tập. Automation chạy theo lịch. Bộ Agentic thay đổi công cụ theo mục tiêu và có thể thử sửa một lần dựa trên kết quả.
