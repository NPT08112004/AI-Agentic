# Nâng cấp độ ổn định AI News Studio

Baseline 06/12/2026: 33 kiểm thử đạt trong 11,92 giây, một cảnh báo SOCKS tùy chọn. Worktree đã có các thay đổi Free First chưa commit. Các thay đổi này được giữ lại.

Streamlit và CLI NV13–16 dùng các agent hiện tại, Gemini/Ollama, JSON trong `outputs`, Edge TTS và FFmpeg. Baseline đối chiếu là lượt `task16_20261206_090525_9fe77d0f` đã xuất bài đăng, MP3 và MP4 từ 5 tin thật. Audio cũ chỉ ghi metadata sau toàn bộ lượt TTS. Kiểm tra chất lượng đo cấu trúc và nguồn. Automation có thể đánh dấu tin đã xử lý dù bước xuất lỗi.

Phạm vi lần này gồm checkpoint audio, kiểm tra dữ kiện, nhóm sự kiện và xác minh lịch chạy. Rủi ro chính là tái sử dụng nhầm audio, cảnh báo dữ kiện quá mức và gộp nhầm hai diễn biến độc lập.

## A. Trước và sau nâng cấp

| Phần | Thay đổi |
| --- | --- |
| Audio và video | `services/audio_service.py`, `services/video_service.py` lưu từng đoạn đã giải mã được, ghép vào MP3 hiện có và truyền đường dẫn đoạn cho FFmpeg. |
| Kiểm tra dữ kiện | `core/fact_validator.py` đối chiếu bằng Python, gắn đoạn nguồn, giữ bản nháp khi chặn. Tích hợp vào pipeline, NV15, xuất và đăng có xác nhận. |
| Nhóm sự kiện | `core/event_deduplicator.py`, News Agent và Research Agent kết hợp độ gần tiêu đề, đoạn nội dung và tối đa 36 giờ giữa hai lượt đăng. Giữ bài khác nguồn, đánh dấu yếu tố cập nhật và khác số liệu ở tiêu đề. |
| Scheduler và phục hồi | `scripts/task14.py`, `scripts/task16.py`, Storage và Publisher ghi run ID, trigger, lỗi theo bước, và chỉ cập nhật lịch sử chống trùng sau khi lưu sản phẩm. File trạng thái cũ dạng danh sách vẫn đọc được. |
| UI và cấu hình | Giữ các trang cũ. Thêm trạng thái dữ kiện, nguồn bổ sung, checkpoint, tiếp tục media, sửa nháp bằng AI theo yêu cầu và trạng thái gần nhất của Scheduler. |

## B. Kiểm thử

- **VERIFIED** · Baseline 33 đạt, sau Audio Resume 34, sau Fact Validation 35, sau gộp sự kiện 36. Hồi quy cuối đạt 40 trong 29,25 giây, có một cảnh báo urllib3 về SOCKS tùy chọn.
- **VERIFIED** · Smoke test mở đủ 5 trang Streamlit, chạy `--help` NV13–16 và kiểm tra cú pháp các module chính. Hai chu kỳ có tin mới, một chu kỳ không có tin và một lần xuất lỗi được mô phỏng bằng fixture.
- **VERIFIED** · Từ dữ liệu và track MP3 thật của một lượt cũ, bài thử tương thích nhập lại 7 đoạn trong 1,53 giây và giải mã MP3 90,77 giây. Bài thử dùng bản sao tạm, giữ nguyên dữ liệu cũ.

## C. Audio Resume

**VERIFIED** với fault injection có kiểm soát trên bản sao dữ liệu đã lưu: 7 đoạn, ngắt ở đoạn thứ 5 sau khi 4 đoạn đầu đã lưu. Resume dùng lại 4 đoạn, xử lý 3 đoạn còn lại trong 12,22 giây, giữ nguyên mtime bài đăng và không gọi lại Gemini hay Research. FFmpeg giải mã được cả hai tệp media. Đây là kiểm thử cục bộ trên audio đã có, không phải lượt gọi Edge TTS thật. Kiểm thử tự động cũng bao gồm file rỗng, file lỗi, đổi văn bản và đổi giọng.

## D. Fact Validation

**VERIFIED** với nguồn fixture: phát hiện mâu thuẫn định lượng khi cụm ngữ cảnh đủ gần, chấp nhận `1.000` tương đương `1000` và `15 phần trăm` tương đương `15%`. Tên và ngày thiếu chứng cứ đi vào cảnh báo. Lượt NV16 thật bên dưới có 17 lượt đối chiếu, 16 có bằng chứng từ khóa chuẩn hóa, 1 cần xem lại và 0 mâu thuẫn.

Kết quả chỉ là heuristic từ vựng. Một giá trị trùng văn bản chưa xác minh được toàn bộ mệnh đề cùng ngữ cảnh. Nguồn chỉ có snippet có thể thiếu dữ kiện mà không chứng minh mệnh đề sai. Bản nháp bị chặn vẫn lưu để duyệt hoặc yêu cầu AI sửa với ngân sách hiện tại.

## E. Event Grouping

**VERIFIED** với fixture khác tiêu đề cùng sự kiện, khác sự kiện cùng địa điểm, bài cập nhật và bài cách nhiều ngày. Replay trên 30 bản ghi đã lưu cho 24 nhóm trong 25,29 ms, gồm cả bài lặp giữa các lượt. Trong Live Test ghi nhận 30 ứng viên, 30 nhóm, 0 gộp và chọn 5 sự kiện. Dữ liệu live của lượt này chưa đủ để đo độ chính xác gom nhóm trên tin gần trùng.

## F. Automation và Live Test

| Thời điểm trigger Việt Nam | Run ID | Tin và Gemini | Kết quả trước phục hồi |
| --- | --- | --- | --- |
| 12:04:55 | `task14_20261206_120455_380e5d31` | 5 tin, 1 lần Gemini | **FAILED** ở định dạng JSON. Giữ dữ liệu Research. |
| 12:06:18 | `task14_20261206_120618_f271012e` | 5 tin, 1 lần Gemini | **PARTIAL**. Có bài đăng. Edge TTS ngắt kết nối trước khi trả audio. Thử lại bằng giọng Hoài My cũng gặp lỗi ở đoạn mở đầu. |
| 12:14:00 | `task14_20261206_121400_7502efdb` | 5 tin, 1 lần Gemini | **PARTIAL**. Fact Validation PASS, có bài đăng. Audio ngắt ở intro. Kết thúc 12:14:41. |
| 12:15:41 | `task14_20261206_121541_db0c24bb` | 5 tin, 0 lần Gemini, cache biên tập | **PARTIAL**. Audio lưu ba đoạn, ngắt ở đoạn thứ tư. Kết thúc 12:16:59. |

Bốn trigger trên chạy trong hai phiên CLI định kỳ. Mỗi phiên tự dừng sau hai lượt. Các batch thất bại chưa được ghi nhận hoàn tất. Vì lượt 12:14 bị lỗi audio, lượt 12:15 thử lại các tin đó và dùng cache AI đã kiểm tra. Trường hợp lượt sau không có tin mới được kiểm thử bằng fixture, với 0 lần gọi AI. Chạy đủ MP3 và MP4 tự động vẫn **BLOCKED** trong các trigger live vì Edge TTS ngắt kết nối. Lịch chỉ chạy khi tiến trình CLI và máy còn hoạt động.

[Log lượt 12:04](../outputs/task14_20261206_120455_380e5d31/automation_log.json) · [Log lượt 12:06](../outputs/task14_20261206_120618_f271012e/automation_log.json) · [Log lượt 12:14](../outputs/task14_20261206_121400_7502efdb/automation_log.json) · [Log lượt 12:15](../outputs/task14_20261206_121541_db0c24bb/automation_log.json).

Lượt NV16 trực tiếp `task16_20261206_121129_db36206f` đã lấy 5 tin thật, biên tập với 1 lần gọi Gemini và lưu caption, nguồn, báo cáo dữ kiện. Lần chạy đầu mất 141,87 giây trước khi báo lỗi Edge TTS. Qua các lần tiếp tục, 6/7 đoạn có audio hợp lệ. Lần cuối dùng lại cả sáu đoạn, gọi đúng đoạn kết và dừng sau 23,84 giây với `ConnectionClosedBeforeAudio`. Gọi Gemini và Research trong resume đều bằng 0. MP3/MP4 hoàn chỉnh của lượt này vẫn **BLOCKED** do thiếu đoạn kết; khả năng xuất media đã xác minh độc lập bằng FFmpeg trong bài thử checkpoint có kiểm soát. [Bài đăng](../outputs/task16_20261206_121129_db36206f/caption.txt) · [Dữ kiện](../outputs/task16_20261206_121129_db36206f/fact_validation.json) · [Manifest audio](../outputs/task16_20261206_121129_db36206f/audio_segments/manifest.json).

## G. Tương thích và rollback

Các lệnh CLI NV13–16, `podcast.mp3`, `video.mp4`, `news.json` và lịch sử vẫn dùng tên cũ. `.env`, model Gemini đang chạy, dependencies và các lượt cũ được giữ lại. Có thể tắt riêng `ENABLE_AUDIO_RESUME`, `ENABLE_EVENT_GROUPING` hoặc `ENABLE_FACT_VALIDATION` bằng giá trị `false`. Khi tắt kiểm tra, trạng thái là `DISABLED`. Ngưỡng gộp sự kiện mặc định `EVENT_SIMILARITY_THRESHOLD=.78`. Retry media qua `scripts.task16 --retry-run <run_id>`; chỉ thêm `--resume-edit` khi chủ động yêu cầu chạy AI lại.

## H. Chi phí

Fact Validation và Event Grouping chạy cục bộ bằng Python. Live dùng Gemini 3.1 Flash-Lite trong cấu hình Free Only của dự án đã xác nhận Free Tier, RSS công khai và Edge TTS. Bốn trigger và lượt NV16 trực tiếp ghi nhận tổng cộng 4 lượt gọi Gemini. Các lần thử lại media dùng 0 lần gọi Gemini. Không cần API key mới, không bật billing và không gửi Facebook. Giới hạn hiện có là tối đa 5 lần gọi mỗi lượt, gồm retry.
