# Báo cáo sử dụng AI

## 1. Mục đích và phạm vi

File này ghi lại những lần nhóm sử dụng công cụ AI có ảnh hưởng đến mã nguồn, dữ liệu mẫu, phương pháp phân tích hoặc cách diễn giải kết quả. Các tương tác nhỏ dùng để hỏi cú pháp hoặc sửa lỗi trình bày không được liệt kê riêng.

Nhóm giữ quyền quyết định cuối cùng đối với mã nguồn, cỡ mẫu, nhãn tay, các quy tắc QA và kết luận phân tích. Nội dung do AI đề xuất đều được kiểm tra bằng dữ liệu, mã nguồn, phép tính độc lập hoặc chạy lại pipeline.

## 2. Danh sách công cụ và phần việc

| STT | Công cụ và model | Người sử dụng | Thời gian | Phạm vi sử dụng |
|---:|---|---|---|---|
| 1 | Công cụ AI của nhóm, model không ghi trong log | Nhóm C07 | 2026-11-09 | Hoàn thiện `src/qa.py`, chuẩn bị mẫu review, sửa cách tính `booked`, cấu hình Lisbon và rà soát baseline |
| 2 | Claude Sonnet 5.5 Medium | Kiến Anh/Hoàng Long | 2026-10-04 | Chuyển cấu hình template sang Lisbon và hoàn thiện kiểm tra trong `src/config_loader.py` |
| 3 | Claude Sonnet 5.5 Medium | Kiến Anh/Hoàng Long | 2026-10-04 | Hoàn thiện phần tải dữ liệu trong `src/download.py` |
| 4 | Claude Sonnet 5.5 Medium | Kiến Anh | 2026-10-30 đến 2026-11-07 | Phát hiện và sửa lỗi trong `src/kpi.py`, gồm đọc giá Euro, occupancy, listing growth, review activity, room type và `run()` |
| 5 | Claude Sonnet 5.5 Medium và Claude Opus 5.5 | Kiến Anh | 2026-11-01 đến 2026-11-07 | Hỗ trợ thiết kế và rà soát các KPI trong `src/kpi.py` |
| 6 | Codex, GPT-6 | Ngọc Bách/Hoàng Long | 2026-11-15 | Khôi phục review ID, thống nhất nhãn `pos`, `mixed`, `neg`, chạy lại baseline/evaluate và kiểm tra phạm vi đánh giá |
| 7 | Codex, GPT-6 | Ngọc Bách | 2026-11-15 | Tăng mẫu LLM lên 2.500 review, kiểm tra ID gán nhãn tay và cập nhật cách đánh giá |
| 8 | Codex, GPT-6 | Bảo Anh | 2026-11-06 | Hoàn thiện `src/llm.py`, schema Pydantic, cache và cách giải thích các hàm |
| 9 | GPT-6 | Sỹ Đức | Trong quá trình phát triển | Rà soát cấu trúc và cách trình bày biểu đồ trong `src/viz.py` |
| 10 | Codex, GPT-6 | Nhóm C07 | 2026-11-19 đến 2026-11-22 | Bổ sung KPI và hình trực quan, kiểm tra bộ 2.500 review, cập nhật cấu hình sinh hình và sửa nội dung báo cáo |

## 3. Các phần việc có AI hỗ trợ

| Thành phần | Nội dung AI hỗ trợ | Cách nhóm kiểm soát |
|---|---|---|
| `src/config_loader.py` | Kiểm tra cấu hình bắt buộc, bảng dữ liệu, thành phố và đường dẫn | Chạy với cấu hình đúng, sau đó cố ý tạo cấu hình sai để kiểm tra thông báo lỗi |
| `src/download.py` | Xây dựng URL, tải file, kiểm tra file và tổ chức bước tải dữ liệu | Đối chiếu URL và tên file với nguồn Inside Airbnb |
| `src/qa.py` | Thiết kế kết quả QA và các luật kiểm tra listings, calendar, reviews | Kiểm tra trên dữ liệu mẫu, giữ nguyên file gốc và kiểm tra quyết định QA |
| `src/kpi.py` | Sửa cách đọc giá, occupancy, listing growth, review activity, room type và KPI theo host | Đối chiếu công thức, cỡ mẫu, dữ liệu sau QA và kết quả qua bốn snapshot |
| `src/llm.py` | Schema JSON, gọi Gemini, retry, cache và tính chi phí | Kiểm tra model, prompt version, ID, số dòng cache và trạng thái lỗi |
| `src/baseline.py` | VADER, từ điển bổ sung và quy tắc gán ba nhãn cảm xúc | Đọc thủ công các review đại diện và so sánh với nhãn tay |
| `src/evaluate.py` | Accuracy, precision, recall, F1 và xử lý kết quả thiếu | Đánh giá hai phương pháp trên cùng 300 review có nhãn tay |
| `src/viz.py` | Sinh biểu đồ thời gian, không gian, room type, review và LLM | Kiểm tra dữ liệu đầu vào, đơn vị, tiêu đề, chú thích và hình sinh ra |
| `run_pipeline.py` | Nối bảy bước của pipeline | Chạy lại pipeline ở chế độ dùng cache và kiểm tra sản phẩm đầu ra |

## 4. Các prompt quan trọng

### 4.1 QA

**Yêu cầu tóm tắt:** Viết `run(config)` trong `src/qa.py` để chạy các luật QA trên toàn bộ dữ liệu và xuất `reports/qa_report.csv`.

**Kết quả sử dụng:** AI đề xuất gọi lại các hàm QA đã có và tổ chức đầu vào, đầu ra theo từng bảng. Nhóm kiểm tra thứ tự gọi, đường dẫn và chính sách giữ dữ liệu gốc trước khi dùng.

### 4.2 Chọn mẫu review cho LLM

**Yêu cầu tóm tắt:** Rút mẫu 1.000 review theo phân công, đánh giá khả năng mở rộng lên bốn snapshot, rồi bổ sung mẫu phân tầng để có 2.500 review.

**Kết quả sử dụng:** AI hỗ trợ viết cách đọc dữ liệu theo dòng và gộp mẫu. Nhóm sửa lỗi kiểu dữ liệu ID, lỗi dùng `to_numpy(dtype=str)` gây tốn bộ nhớ và lỗi ép hash `uint64` sang `int64`.

### 4.3 Occupancy và baseline

**Yêu cầu tóm tắt:** Xử lý `available` có thể là `'f'` hoặc `False`, đồng thời rà soát threshold của baseline và cách xác định nhãn trung tính.

**Kết quả sử dụng:** Nhóm dùng phép kiểm tra `isin(["f", False])` và dùng sai số tuyệt đối quanh ngưỡng compound. Các review đại diện được đọc lại trước khi chốt kết quả.

### 4.4 Cấu hình và KPI

**Yêu cầu tóm tắt:** Chuyển cấu hình sang Lisbon, hoàn thiện các phần còn thiếu trong `config_loader.py`, `download.py` và `kpi.py`.

**Kết quả sử dụng:** AI hỗ trợ chỉ ra các hàm cần sửa và đưa ra bản triển khai ban đầu. Nhóm loại bỏ phần code dư, sửa nguồn dữ liệu đầu vào của KPI và đối chiếu với kiến trúc trong `OVERVIEW.md`.

### 4.5 QA chi tiết

**Yêu cầu tóm tắt:** Phân tích `qa.py`, đề xuất các luật kiểm tra số dòng, ID, cột, giá trị bất thường và dữ liệu tham chiếu.

**Kết quả sử dụng:** AI hỗ trợ thiết kế cấu trúc `QAResult` và các hàm kiểm tra. Nhóm sửa logic theo dữ liệu Lisbon và giữ nguyên nguyên tắc QA chỉ đánh dấu quyết định, không ghi đè file raw.

### 4.6 Trực quan hóa

**Yêu cầu tóm tắt:** Rà soát `src/viz.py`, sửa cấu trúc dữ liệu không phù hợp và làm biểu đồ dễ đọc hơn.

**Kết quả sử dụng:** AI hỗ trợ chỉnh kích thước, màu, tiêu đề, nhãn trục và cách lọc dữ liệu. Nhóm kiểm tra lại đơn vị và ý nghĩa của từng hình trước khi đưa vào báo cáo.

### 4.7 Cỡ mẫu và đánh giá LLM

**Yêu cầu tóm tắt:** Tăng `max_reviews` lên 2.500, bảo đảm các nhãn tay nằm trong mẫu mới và so sánh LLM với baseline trên cùng một tập kiểm tra.

**Kết quả sử dụng:** Nhóm dùng toàn bộ bộ 2.500 review hiện hành, tạo 300 nhãn tay mới trong chính bộ này, chia đều 75 review cho mỗi snapshot. Cache cũ 100 review không được dùng làm tập đánh giá chính.

### 4.8 Sửa các hình và báo cáo

**Yêu cầu tóm tắt:** Kiểm tra sự phù hợp giữa figure, số liệu và chú thích trong báo cáo, sau đó giữ báo cáo ở mức tối đa 10 trang.

**Kết quả sử dụng:** Nhóm tách hình sentiment và aspects, dùng đúng hình cho các mục 5.1, 5.3, 5.4, 5.5 và cập nhật diễn giải baseline so với LLM. PDF cuối có đúng 10 trang.

## 5. Lỗi do AI gây ra và cách sửa

| Lỗi | Phát hiện | Cách xử lý |
|---|---|---|
| `review_id` bị đọc thành số trong khi nguồn còn lại là chuỗi | So sánh dtype và kiểm tra số ID khớp | Ép ID về chuỗi trước khi hash hoặc ghép |
| `to_numpy(dtype=str)` tạo mảng fixed-width quá lớn | Job bị dừng khi đọc chunk có comment dài | Giữ dữ liệu ở object dtype và hash trực tiếp trên Series |
| Hash `uint64` bị ép sang `int64` | Traceback báo `OverflowError` | Giữ nguyên kiểu `uint64` |
| Công thức sai số biên 95% bị viết sai | Đối chiếu với công thức khoảng tin cậy tỷ lệ | Dùng `1.96 * sqrt(0.25/n) * 100` cho trường hợp xấu nhất |
| File mẫu 1.000 review từng bị ghi đè bởi mẫu bổ sung | Kiểm tra số dòng, cột và lịch sử Git | Khôi phục mẫu chính thức, tách file bổ sung và file gộp |
| `kpi.run()` từng đọc file đã làm sạch thay vì raw | Đối chiếu với kiến trúc flag-not-delete của dự án | Cho KPI đọc raw và áp dụng quyết định QA khi tính |
| Bản đầu của `kpi.run()` quá dài và khó giải thích | Đọc lại code và kiểm tra luồng xử lý | Rút gọn hàm, giữ các bước theo thứ tự pipeline |

## 6. Quy trình kiểm chứng

1. Đọc lại cấu trúc dữ liệu và cấu hình trước khi chấp nhận thay đổi do AI đề xuất.
2. Kiểm tra kiểu dữ liệu, tên cột, ID, số dòng và các giá trị biên bằng dữ liệu thật hoặc dữ liệu giả lập nhỏ.
3. Đối chiếu công thức KPI với định nghĩa trong code và tài liệu của nguồn dữ liệu.
4. Chạy lại pipeline với `seed = 42` để kiểm tra tính tái lập của bước chọn mẫu.
5. Kiểm tra 2.500 review có ID duy nhất, trong đó 300 review được gán nhãn tay đều thuộc đúng bộ mẫu này.
6. Kiểm tra cache LLM theo `model`, `prompt_version`, `review_id` và nội dung đầu vào trước khi đánh giá.
7. Tính accuracy và macro-F1 trên cùng 300 nhãn tay cho cả LLM và baseline.
8. Kiểm tra số trang PDF, nội dung chú thích, đơn vị đo và sự khớp giữa figure với bảng số liệu.

## 7. Trạng thái đánh giá hiện tại

- Mẫu phân tích gồm 2.500 review, phân tầng theo bốn snapshot Lisbon. Mẫu này mô tả bộ review được chọn, không đại diện ngẫu nhiên cho toàn bộ review của thành phố.
- Model LLM là `gemini-3.5-flash-lite`, dùng prompt version `airbnb-review-analysis-v3-labels`.
- Bộ nhãn tay gồm 300 review trong chính mẫu 2.500 review, chia đều 75 review mỗi snapshot. Phân bố nhãn là 209 `pos`, 50 `mixed` và 41 `neg`.
- LLM đạt accuracy `0,890` và macro-F1 `0,846` trên 300 review.
- Baseline đạt accuracy `0,503` và macro-F1 `0,366` trên cùng 300 review.
- Kết quả hiện tại ủng hộ việc dùng LLM cho bước gán nhãn cảm xúc trong pipeline này. Baseline vẫn có giá trị như một phương án rẻ, ổn định và có thể chạy phủ toàn bộ mẫu.
- Kết luận chỉ áp dụng cho thiết kế mẫu, quy tắc nhãn và bộ kiểm tra hiện tại. Không suy rộng thành khẳng định LLM luôn tốt hơn trong mọi dữ liệu hoặc mọi ngôn ngữ.

## 8. Cam kết

Nhóm cam kết ghi trung thực những lần sử dụng AI có ảnh hưởng đến sản phẩm. AI chỉ đóng vai trò hỗ trợ lập trình, kiểm tra và diễn giải. Nhóm chịu trách nhiệm kiểm tra lại mã nguồn, dữ liệu, phép tính và kết luận trước khi nộp.
