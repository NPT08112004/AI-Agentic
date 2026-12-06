# Research Agent

Research Agent tìm tin theo từ khóa, khoảng thời gian, ngôn ngữ và số lượng từ 1 đến 5. Mở **Tùy chọn tìm tin** trên giao diện để đổi các thiết lập nguồn.

| Chế độ | Nguồn và cách dùng |
| --- | --- |
| AI Research | Tra cứu tương tác tại Nhiệm vụ 13 bằng Gemini Google Search. Hiển thị câu trả lời, gợi ý tìm kiếm, liên kết trích dẫn, truy vấn và metadata trong lượt hiện tại. |
| Google News | Đọc Google News RSS theo từ khóa, ngôn ngữ và khoảng ngày. Có thể dùng để lưu, lên lịch và chuẩn bị media. |
| RSS | Đọc các feed công khai cấu hình trong `data/feeds.json` rồi lọc theo từ khóa và thời gian. |
| Hybrid | Kết hợp Google News RSS và RSS đã cấu hình. Có thể đọc bài HTTPS gốc khi nội dung trong RSS thiếu và máy chủ cho phép. |
| Tự chọn nguồn | Tại Agentic AI, chọn tuyến phù hợp với mục tiêu trong phạm vi ba nguồn được phép dùng để xuất bản tin. |

## Chạy ứng dụng

1. Chạy `.\run.bat`. **Google và các báo** là nguồn mặc định ở trang **Đọc tin** và **Video & podcast**. Tùy chọn **Chỉ chọn tin có nội dung** giúp loại các mục chỉ có tiêu đề. Chọn **Nguồn có sẵn** nếu muốn dùng chế độ mô phỏng đã bật qua `DEMO_MODE`.
2. Nhập chủ đề ở trang chính. Mở **Tùy chọn tìm tin** khi cần đổi nguồn, số tin, ngôn ngữ hoặc khoảng thời gian.
3. Trong **Video & podcast**, chọn định dạng và bấm **Xem bản tin trước khi tạo**. Mở chi tiết nguồn nếu cần, rồi bấm nút tạo tệp.
4. Trong **Lên lịch**, dùng **Bật lịch** để chạy ngay trong ứng dụng. Lệnh PowerShell nằm trong **Tùy chọn chạy độc lập** nếu cần chạy riêng.

## Google Search Grounding

Dùng dự án Free Tier của bạn trong Google AI Studio. Sau khi xác nhận dự án chưa bật billing và đủ điều kiện dùng Google Search, đặt các giá trị sau trong `.env`.

```dotenv
DEMO_MODE=false
AI_PROVIDER=gemini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash-lite
GEMINI_SEARCH_MODEL=gemini-2.5-flash-lite
GEMINI_FREE_PROJECT_CONFIRMED=true
```

Model Search trong bảng giá Google hiện có mức Free Tier là `gemini-2.5-flash-lite`. Tình trạng khả dụng và hạn mức còn phụ thuộc vào dự án. Khi thiếu cấu hình, chạm hạn mức hoặc phản hồi thiếu metadata cần thiết, ứng dụng chuyển từ lần tra cứu tương tác sang Google News RSS. Gemini thường chỉ dùng trong quy trình Research khi dự án Free đã được xác nhận. Pipeline giới hạn tối đa 5 lượt gọi LLM, tính cả retry. Một lần tra cứu Grounding gửi tối đa một yêu cầu SDK. [Tích hợp Google Search](https://ai.google.dev/gemini-api/docs/google-search) · [Bảng giá Gemini](https://ai.google.dev/gemini-api/docs/pricing)

Theo điều khoản Grounding, kết quả và gợi ý tìm kiếm được hiển thị cho người gửi truy vấn. Cache, Automation, crawler, Editor và trình tạo media sử dụng dữ liệu độc lập từ Google News RSS hoặc RSS của nhà xuất bản. Các chế độ Google News và Hybrid trên giao diện truy vấn trực tiếp mỗi lượt. Những lời gọi nội bộ không yêu cầu truy vấn trực tiếp có thể dùng cache Google News RSS với TTL 10 phút. [Điều khoản Google Search Grounding](https://ai.google.dev/gemini-api/terms#grounding-with-google-search)

## Chạy từng nhiệm vụ

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.task13 --topic "Python" --source google-news --days 7 --count 3 --language en
& $python -m scripts.task14 --topic "Trí tuệ nhân tạo" --source hybrid --interval 1 --days 3
& $python -m scripts.task15 --goal "Tìm tin về Python và tạo bản tin dạng văn bản" --source auto --count 3
& $python -m scripts.task16 --topic "Trí tuệ nhân tạo" --source hybrid --count 3 --output both
& $python -m pytest -q
```

Dùng `--no-crawl` để chỉ đọc dữ liệu feed hoặc `--output text` ở Nhiệm vụ 16 để xuất bản tin và nguồn mà không gọi Edge TTS. Các lệnh cũ vẫn chạy khi thiếu tùy chọn Research.

## Cách đọc trường xác minh

- `rss_snippet` dùng tiêu đề và mô tả thực tế do feed cung cấp. Một số mục Google News chỉ có tiêu đề và liên kết trung gian mở tới Google News.
- `partial_article` dùng phần bài công khai mà trình đọc lấy được. `full_article` chỉ gắn khi nhà xuất bản khai báo nội dung bài và quyền đọc công khai trong metadata của bài. Trong cả hai trường hợp, phần dùng để biên tập được giới hạn độ dài.
- `grounded_research` dùng metadata từ Google Search. Danh sách trích dẫn dựa trên nguồn có liên kết với đoạn văn bản trong metadata.
- `published_at` ghi ngày có trong RSS hoặc ngày nhà xuất bản công bố. Khi thiếu, kết quả ghi rõ chưa xác minh ngày. Điểm chất lượng đo số lượng, độ liên quan, nguồn, ngày và mức dữ liệu có thể đối chiếu.
- Tin cùng tiêu đề chuẩn hóa được gộp và giữ các đường dẫn nguồn khác nhau. Kết quả trả về số lượng thực tế. Nếu Google News chỉ cung cấp tiêu đề và liên kết hợp lệ, Giao diện ghi chú rằng tệp sẽ đọc tiêu đề và nêu tên nguồn. Video, podcast và caption ghi rõ định dạng và giữ nguồn của từng tin. Chọn một lượt đã lưu trong Thư viện để xuất lại từ các tiêu đề đó. Dùng tùy chọn `--headline-digest` với lệnh Nhiệm vụ 16 để xuất cùng định dạng từ terminal.
