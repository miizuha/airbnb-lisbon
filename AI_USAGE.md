# Báo cáo sử dụng AI (AI Usage Report)

> **BẮT BUỘC** theo quy định của môn học **Lập trình xử lý dữ liệu** (UET, 2627-1).
>
> Nhóm phải ghi lại **minh bạch** mọi việc sử dụng công cụ AI trong dự án:
> công cụ nào, dùng để làm gì, prompt quan trọng, lỗi mà AI gây ra
> và cách nhóm kiểm chứng kết quả. File này được nộp cùng dự án và sẽ
> được xem xét khi chấm điểm.

---

## 1. Các công cụ AI đã sử dụng


| # | Công cụ | Phiên bản / Model | Mục đích sử dụng                                                                                                                        | Ai dùng (slot thành viên) | Ngày      |
| --- | ----------- | --------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ | ------------ |
| 1 |           | —                  | `src/qa.py`: hoàn thiện hàm `run()` bằng cách tổ chức lại và gọi đúng các hàm QA dựng sẵn ở trên                           | Nhóm C07                    | 2026-11-09 |
| 2 |           | —                  | Tạo file sample LLM theo phân công (1.000) và file bổ sung phân tầng 1.500 (500/cohort mới) cho phân tích trên toàn bộ raw      | Nhóm C07                    | 2026-11-09 |
| 3 |           | —                  | `src/kpi.py`: đánh dấu `booked = True` khi `available` là `'f'` **hoặc** `False`                                                        | Nhóm C07                    | 2026-11-09 |
| 4 |           | —                  | `configs/lisbon.yaml`: chỉnh đường dẫn, thông số sao cho đúng thư mục/snapshot của nhóm                                         | Nhóm C07                    | 2026-11-09 |
| 5 |           | —                  | `src/baseline.py`: rà soát, chỉnh lại threshold cho hợp lý và đổi so sánh "=" thành sai số tuyệt đối khi gán nhãn `neutral` | Nhóm C07                    | 2026-11-09 |
| 6 | Codex | GPT-6 | Khôi phục 63 review ID theo nội dung; thống nhất pos/mixed/neg; chạy lại baseline/evaluate, bổ sung kiểm tra và giải thích phạm vi đánh giá LLM | Ngọc Bách | 2026-11-15 |
| 7 | Codex | GPT-6 | Theo yêu cầu tăng max_reviews lên 2.500; kiểm tra đủ 100 ID gán tay trong tập đầu vào LLM và cập nhật giải thích phạm vi | Ngọc Bách | 2026-11-15 |
| 8 | Claude (Anthropic) | Claude Sonnet 5.5 Medium | `lisbon.yaml`: đổi cấu hình template Bangkok sang Lisbon/Porto, sửa snapshot về định dạng YYYY-MM-DD | Kiến Anh | 2026-10-04 |
| 9 | Claude (Anthropic) | Claude Sonnet 5.5 Medium | `config_loader.py`: import `re`/`datetime`, các trường bắt buộc của `paths`, hàm `_get`, `_check_tables`, `_check_city`, sửa `_validate` (project, city, paths, control city, download/llm/evaluate) | Kiến Anh | 2026-10-04 |
| 10 | Claude (Anthropic) | Claude Sonnet 5.5 Medium | `download.py`: `_KEY_COLUMNS`, sửa `working_url`, `build_urls`, `download_file`, thêm `_has`, `verify_file`, viết `run` | Kiến Anh | 2026-10-04 |
| 11 | Claude (Anthropic) | Claude Sonnet 5.5 Medium | `kpi.py`: phát hiện và sửa lỗi `parse_price` (giá Euro) và `kpi_occupancy_rate` (dòng trùng, cột bool) | Kiến Anh | 2026-10-30 → 2026-11-07 |
| 12 | Claude (Anthropic) | Claude Sonnet 5.5 Medium / Claude Opus 5.5 | `kpi.py`: viết `kpi_listing_growth`, `kpi_review_activity`, `kpi_avg_price`, `kpi_room_type_proportion`, `kpi_minimum_nights_avg`, `run` | Kiến Anh | 2026-11-01 → 2026-11-07 |
| 13 | Codex | GPT-6 | `src/llm.py`: hoàn thiện hàm bằng cách tận dụng các hàm đã có sẵn trong file và giải thích rõ chức năng, cách hoạt động của từng hàm | Bảo Anh | 2026-11-06 |

<!-- TODO (cả nhóm): Điền đầy đủ bảng trên trong suốt quá trình làm dự án.
     Mỗi lần dùng AI cho việc gì đó quan trọng (viết code, giải thích, gỡ lỗi,
     dịch, tóm tắt tài liệu) thì thêm 1 dòng mới. Ghi trung thực. -->

---

## 2. Các prompt quan trọng đã dùng

<!-- Ghi lại 5–10 prompt quan trọng nhất (có tác động lớn đến kết quả dự án).
     Với mỗi prompt: (a) prompt gốc, (b) dùng cho việc gì, (c) kết quả AI trả về
     có dùng được không, nhóm đã phải sửa gì. -->

### Prompt 1 — Hoàn thiện hàm run() trong QA

- **Người dùng:**
- **Prompt gốc (tóm tắt):**

  ```
  Trong src/qa.py đã có các hàm kiểm tra QA theo từng bảng (listings / calendar / reviews).
  Hãy viết hàm run(config) để chạy lần lượt các bước QA trên TOÀN BỘ dữ liệu và xuất
  ra reports/qa_report.csv.
  ```
- **Dùng cho:** `src/qa.py`
- **Kết quả & điều chỉnh:** AI đề xuất hàm `run()` tổ chức gọi lại các hàm QA dựng sẵn ở trên thay vì viết lại từ đầu. Nhóm kiểm tra thứ tự gọi và đường dẫn input/output, sửa lại thông số cấu hình trước khi dùng.

### Prompt 2 — Mẫu LLM theo phân công + mẫu bổ sung

- **Người dùng:** 
- **Prompt gốc (tóm tắt):**

  ```
  Rút mẫu LLM 1.000 review theo phân công. Xem xét có nên chọn cỡ mẫu khác hay không,
  đánh giá trên CẢ tập dữ liệu raw (4 snapshot). Nếu cần, tạo mẫu bổ sung phân tầng
  theo cohort mới (500/cohort, tổng 1.500) và gộp thành 1 file 2.500 dòng.
  ```
- **Dùng cho:** `data/assignments/`, `select_llm_supplement.py`, `merge_llm_2500.py`
- **Kết quả & điều chỉnh:** AI sinh script rút mẫu streaming (không nạp cả file 240 MB) và gộp mẫu. Nhóm sửa một số lỗi do AI gây ra (xem Mục 3): ID bị đọc thành số int64 gây so khớp sai → ép về chuỗi; `to_numpy(dtype=str)` gây OOM → dùng object dtype; hash `uint64` bị ép sang `int64` gây `OverflowError`.

### Prompt 3 — Đánh dấu booked trong KPI

- **Người dùng:
- **Prompt gốc (tóm tắt):**

  ```
  Khi tính occupancy_rate trong src/kpi.py, hãy đánh dấu booked = True nếu available là
  'f' HOẶC là False. Bản gốc chỉ so với 'f' nên chưa xử lý giá trị False.
  ```
- **Dùng cho:** `src/kpi.py`
- **Kết quả & điều chỉnh:** AI sửa thành `df["booked"] = df["available"].isin(["f", False])` (dòng 106). Nhóm tự bổ sung comment giải thích và kiểm tra lại trên vài dòng calendar.

### Prompt 4 — Chỉnh đường dẫn và thông số config

- **Người dùng:** 
- **Prompt gốc (tóm tắt):**

  ```
  Chỉnh lại đường dẫn dữ liệu, danh sách snapshot và các thông số trong
  configs/lisbon.yaml (seed, max_reviews, kpi...) cho đúng mã nhóm và thành phố.
  ```
- **Dùng cho:** `configs/lisbon.yaml`
- **Kết quả & điều chỉnh:** AI gợi ý danh sách 4 snapshot dạng `YYYY-MM-DD` và bổ sung tham số. Nhóm đối chiếu với tên thư mục thực tế trong `data/raw/` trước khi chốt.

### Prompt 5 — Rà soát baseline và chỉnh threshold

- **Người dùng:** 
- **Prompt gốc (tóm tắt):**

  ```
  Rà soát src/baseline.py cách phân loại pos/neg/neutral cho chính xác hơn: chỉnh lại
  threshold; đổi so sánh "compound == 0" thành dùng sai số tuyệt đối |compound| < threshold
  khi gán nhãn neutral.
  ```
- **Dùng cho:** `src/baseline.py`
- **Kết quả & điều chỉnh:** AI sửa logic gán `neutral` thành `abs(compound) < threshold` (dòng 89) và chỉnh threshold mặc định. Nhóm chạy baseline và đối chiếu thủ công một vài review để kiểm chứng trước khi dùng kết quả.

### Prompt 6— "Sửa config_loader"

- **Người dùng:** Kiến Anh
- **Prompt gốc:**

  ```
  hướng dẫn chi tiết cách sửa trong file config_loader
  kiểm tra lại file config_loader này xem phải sửa những chỗ nào
  ```

- **Dùng cho:** `src/config_loader.py`
- **Kết quả & điều chỉnh:** AI đưa bản đã sửa, có `_get`, `_check_tables`, `_check_city` và `_validate` kiểm tra đủ các section. Tôi chạy thử với `lisbon.yaml` đúng, rồi sửa tạm yaml cho sai từng chỗ để xem thông báo lỗi.


### Prompt 7— "Hoàn thành kpi.py"

- **Người dùng:** Kiến Anh
- **Prompt gốc:**

  ```
  nêu những hàm cần phải sửa và khu vực cần phải sửa. giải thích một cách chi tiết cho từng phần.
  ```

- **Dùng cho:** `src/kpi.py`
- **Kết quả & điều chỉnh:** AI chỉ ra lỗi của `parse_price` và `kpi_occupancy_rate`, rồi viết hàm `run`. Bản đầu quá phức tạp (xem mục 3, Lỗi 6).

### Prompt 9— "Hoàn thành các hàm trong qa.py"

- **Người dùng:** Sỹ Đức
- **Prompt gốc:**

  ```
  Phân tích file qa.py, đề xuất cấu trúc các hàm cho các luật kiểm tra số lượng dòng dữ liệu, ID, cột, giá trị bất thường và hỗ trợ viết code cho các luật kiểm tra chất lượng dữ liệu.
  ```

- **Dùng cho:** `src/qa.py`
- **Kết quả & điều chỉnh:** AI hỗ trợ thiết kế cấu trúc QAResult và triển khai các luật kiểm tra. Nhóm rà soát, điều chỉnh logic để phù hợp với dữ liệu và đảm bảo chỉ đánh dấu lỗi, không tự động xóa dữ liệu.
 
### Prompt 10— "Tinh chỉnh trực quan hóa trong viz.py"

- **Người dùng:** Sỹ Đức
- **Prompt gốc:**

  ```
  Dựa trên code có sẵn trong viz.py, kiểm tra và sửa các cấu trúc dữ liệu chưa phù hợp, đồng thời tinh chỉnh các thông số matplotlib để biểu đồ dễ nhìn và trực quan hơn. Giữ nguyên cấu trúc tổng thể của code base.
  ```

- **Dùng cho:** `src/viz.py`
- **Kết quả & điều chỉnh:** AI hỗ trợ sửa cấu trúc và cách xử lý dữ liệu đầu vào chưa phù hợp, đồng thời tinh chỉnh kích thước biểu đồ, màu sắc, tiêu đề, nhãn trục và chú thích. Sau đó, nhóm kiểm tra lại kết quả trực quan hóa và tính đúng đắn của dữ liệu..
---

## 3. Các lỗi thực tế mà AI gây ra (bắt buộc trung thực)

<!-- Ghi lại ít nhất một số trường hợp AI trả về SAI và nhóm phát hiện ra.
    Đây là phần quan trọng nhất để chứng minh nhóm không "tin mù quáng" vào AI.
    Ví dụ: AI dùng cột `neighbourhood` thay vì `neighbourhood_cleansed`;
    AI đọc id kiểu float làm tròn 18–19 chữ số; AI tự bịa hàm geopandas không tồn tại... -->

### Lỗi 1 — Số định danh (ID) bị đọc thành kiểu số làm sai việc so khớp

- **Người dùng / module:** Nhóm C07 / tạo mẫu bổ sung (`select_llm_supplement.py`)
- **Việc nhờ AI:** Rút mẫu review bằng cách so khớp `review_id` giữa file phân công và file raw.
- **AI trả về sai như thế nào:** Khi đọc file phân công, column `review_id` bị pandas suy ra thành kiểu **int64** (vì toàn số), còn cột `id` trong raw là **chuỗi** → hash bằng `pd.util.hash_array` ra giá trị khác nhau, kết quả so khớp **0/1000** dù ID thực tế trùng.
- **Nhóm phát hiện bằng cách nào:** In kiểu dữ liệu (`dtype`) của từng cột và thử so khớp trực tiếp bằng chuỗi — khớp 1000/1000.
- **Cách sửa:** Ép `astype(str)` trước khi hash để hai nguồn so khớp nhất quán.

### Lỗi 2 — `to_numpy(dtype=str)` gây hết bộ nhớ (OOM)

- **Người dùng / module:** Nhóm C07 / tạo mẫu bổ sung
- **Việc nhờ AI:** Đọc toàn bộ comment của một snapshot để kiểm tra.
- **AI trả về sai như thế nào:** AI dùng `to_numpy(dtype=str)` trên cột comment; vì có comment dài tới ~5.900 ký tự nên pandas tạo mảng fixed-width `<U5900` (~1,8 GB cho một chunk 100k dòng) → process bị kill (SIGTERM, hết RAM).
- **Nhóm phát hiện bằng cách nào:** Job chạy bị chết không có output; chạy từng bước nhỏ để cô lập dòng gây lỗi.
- **Cách sửa:** Giữ `dtype` object (không ép fixed-width), hash trực tiếp trên pandas Series thay vì tạo mảng numpy rộng.

### Lỗi 3 — Hash `uint64` bị ép sang `int64` gây `OverflowError`

- **Người dùng / module:** Nhóm C07 / tạo mẫu bổ sung
- **Việc nhờ AI:** Chọn ngẫu nhiên 500 ID trong mỗi cohort.
- **AI trả về sai như thế nào:** `pd.util.hash_array` trả số không dấu (uint64) nhưng AI ép `np.array(..., dtype=int64)` → `OverflowError: Python int too large to convert to C long` với những ID băm lớn.
- **Nhóm phát hiện bằng cách nào:** Chạy thử và đọc traceback.
- **Cách sửa:** Giữ kiểu `uint64` khi chuyển pool ID sang numpy.

### Lỗi 4 — Công thức sai số biên viết sai

- **Người dùng / module:** Nhóm C07 / phần phân tích cỡ mẫu LLM
- **Việc nhờ AI:** Tính sai số biên 95% cho cỡ mẫu.
- **AI trả về sai như thế nào:** AI viết `1.96*100/sqrt(n)` (ra 8,765 cho n=500) thay vì đúng `1.96*sqrt(0.25/n)*100` (≈4,383 pp) — con số sai gần gấp đôi.
- **Nhóm phát hiện bằng cách nào:** Đối chiếu với công thức lý thuyết thống kê chuẩn của khoảng tin cậy tỷ lệ.
- **Cách sửa:** Dùng đúng công thức `1.96*sqrt(0.25/n)*100`; kiểm tra lại toàn bộ bảng sai số.

### Lỗi 5 — File mẫu chính thức bị ghi đè bởi file bổ sung

- **Người dùng / module:** Nhóm C07 / `data/assignments`
- **Việc nhờ AI:** Tạo riêng file bổ sung 1.500 review.
- **AI trả về sai như thế nào:** Trong quá trình thao tác, `reviews_C07_G13_mau_LLM.csv` (mẫu LLM chính thức 1.000, được config tham chiếu) bị ghi đè bằng nội dung 1.500 review bổ sung — mẫu chính thức bị mất khỏi file, phá đối chiếu 1.000/100.
- **Nhóm phát hiện bằng cách nào:** Kiểm tra số dòng + cột của file: đáng lẽ 1.000 dòng với cột `Mẫu LLM/Nhãn tay`, giờ thấy 1.500 dòng cột `cohort`; so sánh với lịch sử git (`git show`).
- **Cách sửa:** Khôi phục 1.000 ID chính thức từ `reviews_C07_G13.csv` (cột `Mẫu LLM`), dựng lại nội dung từ raw và ghi đè file về đúng mẫu chính thức.

### Lỗi 6 — `run` của kpi.py đọc sai nguồn dữ liệu

- **Người dùng / module:** Kiến Anh / `kpi.py`
- **Việc nhờ AI:** viết hàm `run`.
- **AI trả về sai như thế nào:** bản đầu cho `run` đọc các file `clean_*` sinh ra từ `qa.py`. Theo kiến trúc của nhóm (OVERVIEW.md), KPI phải đọc toàn bộ dữ liệu gốc trong `data/raw`, vì QA chỉ gắn cờ chứ không xoá dòng.
- **Nhóm phát hiện bằng cách nào:** đọc lại OVERVIEW.md và bản `kpi.py` mới nhất trên GitHub.
- **Cách sửa:** viết lại `run` để đọc `data/raw/<city>/<snapshot>/*.csv.gz`.- 

### Lỗi 7 — Code kpi.py quá phức tạp

- **Người dùng / module:** Kiến Anh / `kpi.py`
- **Việc nhờ AI:** viết hàm run
- **AI trả về sai như thế nào:** chạy đúng nhưng `run` dài khoảng 116 dòng, có nhiều hàm phụ và tham số không cần thiết, nên khó đọc và khó giải thích khi vấn đáp.
- **Nhóm phát hiện bằng cách nào:** tự đọc lại code.
- **Cách sửa:** yêu cầu AI chỉ sửa chỗ cần thiết và hạn chế hàm mới. Bản cuối của `run` đọc tuần tự từ trên xuống.

---
<!-- TODO: Tiếp tục thêm các lỗi khác khi gặp phải. Nếu nhóm chưa gặp lỗi nào
     thì ghi rõ "chưa gặp" — KHÔNG được bịa lỗi giả. -->

---

## 4. Phương pháp kiểm chứng kết quả AI

<!-- Liệt kê các cách nhóm dùng để đảm bảo code/ kết quả từ AI là đúng.
     Ví dụ: chạy pipeline 2 lần so sánh số; kiểm tra vài dòng dữ liệu thủ công;
    đối chiếu với tài liệu thư viện; so sánh KPI với con số công bố của Inside Airbnb... -->

- **Cách 1 — Kiểm tra tính tái lập (reproducibility):** chạy lại script chọn mẫu nhiều lần với cùng `seed = 42` → ra đúng cùng bộ review 1.000/1.500.
- **Cách 2 — Đối chiếu nhiều nguồn:** so khớp `review_id` với raw bằng hai cách (so chuỗi trực tiếp + so hash); kiểm tra số dòng, số cột, `dtype` cột ID để chắc chắn không trùng lệch.
- **Cách 3 — Kiểm chứng cấu trúc file:** file mẫu phải đúng số dòng (1.000 / 1.500 / 2.500), ID duy nhất, không trùng giữa hai nhóm, có đủ comment và không comment rỗng.
- **Cách 4 — Kiểm tra tính ổn định dữ liệu:** xác nhận `comment`/`date` của cùng `review_id` không đổi qua các snapshot (so toàn bộ ~5,2 triệu cặp ID chung, 0 thay đổi).
- **Cách 5 — So sánh với lý thuyết:** đối chiếu công thức sai số biên và kết quả KPI với định nghĩa trong `config` / Inside Airbnb.

<!-- TODO: Điền các cách kiểm chứng cụ thể của nhóm. -->

---

### Bổ sung sử dụng AI ngày 2026-11-15

- **Yêu cầu của người dùng:** "bây giờ trước hết hãy sửa ID, thứ 2 là thống nhất
  lại nhãn. Ngoài ra hãy làm rõ lại vấn đề thứ 2" (vấn đề lấy mẫu và đánh giá LLM).
- **Thực hiện:** Codex khôi phục ID bằng nội dung khớp chính xác và duy nhất,
  giữ nguyên 100 nhãn và nội dung gán tay; đưa nhãn chung vào `src/sentiment.py`;
  bổ sung quy tắc mixed cho baseline và abstain khi không đủ tín hiệu; cập nhật
  schema/prompt LLM, kiểm tra nhãn/ID và số review được chấm trong evaluator;
  bổ sung nltk vào requirements theo phiên bản đang cài trong môi trường.
- **Kiểm chứng do Codex thực hiện:** so CSV trước/sau với bản HEAD, đúng 63 ID
  thay đổi, giữ nguyên nhãn/nội dung/thứ tự; kiểm tra 100 ID duy nhất, khớp nguồn;
  chạy 8 kiểm thử bằng unittest và chạy lại baseline trên 2.500 review, evaluate
  trên đủ 100 nhãn tay. Không gọi API LLM và không thay cách lấy mẫu hiện tại.
- **Giới hạn:** mixed của baseline là heuristic VADER, cần nhóm xem lại các lỗi
  thực tế; 100 nhãn tay chỉ có 1 nhãn neg. Cache LLM cũ không khớp model/prompt
  hiện tại nên không được dùng để kết luận chất lượng LLM. Chi tiết và số liệu
  được sinh lại trong `reports/` khi chạy pipeline.

### Bổ sung sử dụng AI ngày 2026-11-16

- **Yêu cầu:** Thêm boxplot phân bố giá theo loại phòng trong `src/viz.py`.
- **Thực hiện:** Thêm `plot_price_by_room_type()` và nhóm cấu hình
  `price_by_room_type`; chỉ đọc listings gốc của snapshot mới nhất trong YAML.
  Dùng lại `parse_price()`, không điền giá thiếu, chỉ vẽ giá dương. Ghi số
  listing có giá hợp lệ/tổng listing theo loại phòng; loại phòng thiếu nhãn
  được ghi `Unknown`. Trục giá dùng thang log và giữ các điểm ngoại lệ.
- **Kiểm chứng:** Chạy `run()` với CSV gzip giả lập trong thư mục tạm,
  kiểm tra chỉ dùng snapshot mới nhất, chuyển đổi/lọc giá, mẫu số theo nhóm,
  nhãn trục và xuất PNG. Kiểm tra trường hợp mọi giá đều thiếu hoặc thiếu
  file snapshot mới nhất: bỏ qua hình, không dùng giá snapshot cũ thay thế.
  Kiểm tra cú pháp Python, đọc YAML và `git diff --check` đều đạt.
- **Giới hạn:** Chưa xuất hình từ dữ liệu thật vì hiện không có file
  `data/raw/lisbon/2026-06-23/listings.csv.gz` trong workspace.

### Bổ sung sử dụng AI ngày 2026-11-19

- Nhóm yêu cầu thêm phân vị giá, chỉ số giá và hình trước và sau QA cho trung vị, trung bình và occupancy.
- Codex thêm P75, P90, IQR và chỉ số trung vị lấy snapshot đầu bằng 100. Quy tắc `price_range` chỉ lọc các thống kê giá. Bảng `qa_kpi_comparison.csv` ghi giá trị và cỡ mẫu trước và sau QA. Codex bỏ `negative_review_share` khỏi bảng KPI thị trường vì cache LLM dùng mẫu review riêng.
- Codex chạy KPI cho bốn snapshot Lisbon từ dữ liệu gốc và quyết định QA hiện có, xuất hình và chạy bộ kiểm thử.

### Khám phá dữ liệu Lisbon ngày 2026-11-19

Codex lưu luận điểm đã chốt về mùa vụ review trong `reports/analysis_stack.md`, cùng số liệu và cách chọn nhóm listing. Codex tính lại tỷ trọng listing theo số lượng listing của host và phân bố số đêm tối thiểu trên bốn snapshot Lisbon, dùng các quyết định QA của dự án và kiểm tra thay đổi điều kiện đặt chỗ trên cùng các ID listing.

### Tổng hợp phân tích Lisbon ngày 2026-11-20

Codex đối chiếu số đêm tối thiểu trên cùng listing và chia theo quy mô host. Kết quả và đoạn diễn giải đề xuất nằm ở mục 04 của `reports/analysis_stack.md`.

### Kiểm tra bằng chứng về khách ở ngắn ngày ngày 2026-11-20

Codex ghép listing Lisbon theo ID qua hai snapshot và đối chiếu số đêm tối thiểu trên cùng ngày đến. Codex rà soát từ khóa trong mô tả rồi kiểm tra một trường hợp chuyển từ quảng bá kỳ ở dài sang kỳ ở ngắn. Phương pháp và số liệu nằm ở mục 05 của `reports/analysis_stack.md`.

## 5. Cam kết

Yêu cầu tiếp theo ngày 2026-11-15: "vậy hãy để max review là 2500 đi, để đảm bảo
review đủ". Codex đã đổi `llm.max_reviews` từ 1.000 lên 2.500 và kiểm tra bước
làm sạch/chọn mẫu: giữ đủ 2.500 ID duy nhất, trong đó có 100/100 ID gán tay.
Không gọi Gemini API trong lần chỉnh cấu hình này.

Chúng tôi cam kết nội dung file này là **trung thực và đầy đủ**. Chúng tôi hiểu rằng
khai báo sai việc sử dụng AI có thể bị xem là vi phạm quy định học thuật của trường.

### Cập nhật KPI và biểu đồ Lisbon ngày 2026-11-20

Codex sửa `src/kpi.py`, `src/viz.py` và `configs/lisbon.yaml` để tái lập các luận điểm về mùa vụ review, quy mô host và số đêm tối thiểu từ pipeline. Các KPI lưu cả cỡ mẫu cho các phép so sánh và các biểu đồ LLM chỉ dùng cache khớp model và phiên bản prompt. Kiểm tra trên bốn snapshot Lisbon bằng chế độ `--skip-llm`.
