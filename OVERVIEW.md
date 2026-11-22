# Inside Airbnb — Phân tích thị trường Airbnb theo thành phố

Dự án nhóm môn học **Lập trình xử lý dữ liệu** (UET — học kỳ 2627-1).

Nhóm xây dựng một pipeline phân tích end-to-end, đáng tin cậy và tái lập được (reproducible) cho thị trường Airbnb của một **thành phố chính (main city)**, dựa trên 4 snapshot theo quý của [Inside Airbnb](https://insideairbnb.com/):

- `listings.csv.gz` — danh sách chỗ ở (listing)
- `calendar.csv.gz` — lịch sẵn sàng / giá theo ngày
- `reviews.csv.gz` — đánh giá của khách
- `neighbourhoods.geojson` — ranh giới các khu vực (để vẽ bản đồ)

Ngoài ra có một **thành phố đối chứng (control city)** — chỉ tính các KPI tổng hợp (aggregate) để so sánh, không phân tích sâu.

Pipeline bao gồm: tải dữ liệu → kiểm tra chất lượng (QA) trên toàn bộ dữ liệu → tính KPI → phân tích đánh giá bằng LLM (Gemini) trên file review đã được chuẩn bị cho nhóm → baseline không dùng LLM → đánh giá chất lượng → trực quan hoá. Tất cả được điều khiển bởi một file cấu hình YAML và chạy bằng một dòng lệnh.

## Kiến trúc pipeline và phạm vi dữ liệu

> 🔑 **Lưu ý quan trọng về phạm vi dữ liệu:**
> - **LLM** (`src/llm.py`) và **baseline** (`src/baseline.py`) đọc file review đã được chuẩn bị trong `data/assignments/`.
> - **Các module dữ liệu thị trường** (QA, KPI, viz) chạy trên **toàn bộ dữ liệu gốc** của thành phố (`data/raw`).

## Cấu trúc dự án

```
2627-LTXLDL-Airbnb-nhom13/
├── run_pipeline.py          # Điểm vào: chạy toàn bộ pipeline bằng 1 lệnh
├── configs/
│   └── lisbon.yaml         # Cấu hình cho thành phố (copy và sửa cho thành phố khác)
├── src/
│   ├── config_loader.py    # Đọc + kiểm tra config YAML
│   ├── download.py         # Tải 4 snapshot × 3 bảng + geojson (main + control city)
│   ├── qa.py               # Kiểm tra chất lượng dữ liệu (TOÀN BỘ dữ liệu gốc)
│   ├── kpi.py              # Tính các chỉ số KPI (trên dữ liệu đã QA — TOÀN BỘ)
│   ├── llm.py              # Gọi Gemini API để structured hóa reviews (Pydantic + cache)
│   ├── baseline.py         # Baseline không dùng LLM (regex + từ điển sentiment)
│   ├── evaluate.py         # Đánh giá độ chính xác LLM & baseline vs hand labels
│   └── viz.py              # Vẽ 4 nhóm hình (không gian, thời gian, so sánh, LLM)
├── data/
│   ├── raw/                # Dữ liệu gốc tải về (KHÔNG BAO GIỜ sửa đổi)
│   ├── assignments/        # Danh sách ID được phân công cho nhóm (Listing/Review)
│   ├── processed/          # KPI + kết quả LLM/baseline
│   └── samples/            # Hand labels (≥100 nhãn) dùng để đánh giá
├── figures/                # Các hình vẽ tự sinh bởi pipeline
├── reports/                # Báo cáo QA (qa_report.csv), chi phí LLM, v.v.
├── notebooks/              # Chỉ dùng để KHÁM PHÁ (không phải pipeline chính)
├── TASKS.md                # Bảng phân công công việc giữa các thành viên
├── OVERVIEW.md             # File này — tổng quan dự án
└── AI_USAGE.md             # Ghi lại việc sử dụng AI (BẮT BUỘC theo quy định môn học)
```

## Các module chi tiết

| Module | Công việc | Dữ liệu đầu vào | Dữ liệu đầu ra |
|--------|-----------|-----------------|-----------------|
| `download.py` | Tải 4 snapshot × 3 bảng (listings, calendar, reviews) + geojson | URL từ config | `data/raw/<city>/<snapshot>/` |
| `qa.py` | Chạy bộ quy tắc QA trên toàn bộ dữ liệu (không lọc) | `data/raw/` | `reports/qa_report.csv` |
| `kpi.py` | Tính KPI thị trường và đo độ nhạy với quyết định QA | Dữ liệu gốc và `reports/qa_report.csv` | `data/processed/kpi_*.csv`, `reports/qa_kpi_comparison.csv` |
| `llm.py` | Gọi Gemini API để trích xuất sentiment + chủ đề từ reviews | `data/assignments/` (file review đã chọn) | `data/processed/llm_results.parquet` |
| `baseline.py` | Baseline rule-based (VADER + từ điển sentiment bổ sung) | `data/assignments/` và `data/processed/sentiment_lexicon.csv` | `reports/baseline_results.parquet` |
| `evaluate.py` | So sánh LLM & baseline vs hand labels | `data/samples/hand_labels.csv` | Metrics (accuracy, precision, recall, f1) |
| `viz.py` | Vẽ 4 nhóm hình (spatial, temporal, comparison, llm) | Các kết quả ở trên | `figures/` |

Quy ước sentiment dùng chung: `pos` / `mixed` / `neg`, trong đó `mixed` là
vừa khen vừa chê, không đồng nghĩa với `neutral`. Baseline không đủ tín hiệu
thì để trống dự đoán (abstain); evaluator vẫn tính trường hợp này là sai.
Quy ước nhãn và phạm vi mẫu LLM được mô tả trong `src/sentiment.py`, cấu hình
và file dữ liệu mẫu. Các báo cáo đánh giá được sinh lại trong `reports/` khi
chạy pipeline.

Báo cáo `reports/qa_report.csv` có cột `decision`: `giữ` hoặc `loại khỏi KPI`.
Với luật lỗi, quyết định mặc định lấy từ `qa.decisions` trong cấu hình; luật
đạt luôn được giữ. `row_count` chỉ cảnh báo nên mặc định giữ. ID trống, giá
không hợp lệ và các lần xuất hiện trùng sau bản ghi đầu tiên bị loại khỏi
bản sao dùng cho KPI; file không đọc được hoặc thiếu cột bắt buộc bị loại
cả bảng. Một dòng bị nhiều luật loại chỉ được tính một lần khi lọc.

`qa.py` cung cấp `mark_for_kpi()` để xem quyết định ở từng dòng,
`filter_for_kpi()` để lấy các dòng được giữ, `load_kpi_decisions()` và
`load_for_kpi()` để đọc quyết định và dữ liệu. `kpi.run()` dùng các hàm này
trước khi tính thống kê. Quyết định cho `price_range` chỉ áp dụng cho thống
kê giá. Listing thiếu giá vẫn được tính trong quy mô, tăng trưởng và cơ cấu
loại phòng nếu đạt các kiểm tra dành cho các KPI đó. Dữ liệu trong `data/raw`
luôn được giữ nguyên.

Có thể chỉnh `decision` theo từng city/snapshot/table/rule trong báo cáo rồi
chạy riêng `kpi.run(config)`. Lần chạy `qa.run(config)` tiếp theo sẽ tạo lại
báo cáo theo `qa.decisions`; muốn lưu chính sách lâu dài cần sửa cấu hình.

## Các KPI

Danh mục KPI chính nằm ở `kpi.metrics` trong cấu hình.

| KPI | Nguồn | Ý nghĩa |
|-----|-------|---------|
| `median_price` | listings | Giá trung vị mỗi đêm theo snapshot |
| `avg_price` | listings | Giá trung bình mỗi đêm theo snapshot |
| `price_p75`, `price_p90` | listings | Phân vị 75 và 90 của giá mỗi đêm |
| `price_iqr` | listings | P75 − P25, độ rộng của 50% giá ở giữa |
| `price_index_vs_first_snapshot` | listings | 100 × giá trung vị của mốc hiện tại / giá trung vị của mốc đầu |
| `listing_count`, `priced_listing_count` | listings | Số ID listing duy nhất và số ID có giá hợp lệ sau QA |
| `room_type_proportion` | listings | Tỷ lệ loại phòng (Entire home/apt, Private room, Shared room) |
| `occupancy_rate` | calendar | Tỷ lệ đêm không sẵn sàng trong cửa sổ 90 ngày, gồm cả các đêm host chặn |
| `listing_growth` | listings | Tăng trưởng số listing giữa các snapshot |
| `review_activity` | reviews | Số review mới theo tháng |
| `review_seasonality_monthly_count` | reviews, listings | Số review theo tháng đầy đủ của nhóm listing cố định, có giá ở các mốc có dữ liệu giá và đã có review trước năm 2024 |
| `short_stay_share` | listings | Tỷ lệ yêu cầu 1–2 đêm trên listing có số đêm tối thiểu hợp lệ (số nguyên từ 1 đến 365) |
| `host_share_by_size`, `listing_share_by_host_size` | listings | Tỷ trọng host và listing trong từng nhóm quy mô host (1, 2–4, 5+) |
| `minimum_nights_paired_change_count` | listings | Số listing giảm, giữ nguyên hoặc tăng mức tối thiểu, ghép hai mốc theo ID và loại phòng |
| `short_stay_paired_host_share_first`, `short_stay_paired_host_share_last` | listings | Tỷ lệ 1–2 đêm hai đầu kỳ trên cùng listing, giữ nguyên host, loại phòng và nhóm quy mô |
| `short_stay_calendar_days_avg` | calendar, listings | Số ngày nhận phòng trung bình có mức tối thiểu 1–2 đêm, tính trên listing đã hạ mức tối thiểu xuống 1–2 đêm và có đủ dữ liệu lịch ở hai mốc |

Khi snapshot không có giá hợp lệ, các KPI giá để trống. Nếu mốc đầu thiếu
trung vị, toàn bộ chuỗi chỉ số giá để trống. Hình
`figures/temporal_price_distribution.png` giữ khoảng trống ở các mốc thiếu giá.

`reports/qa_kpi_comparison.csv` và `figures/qa_before_after.png` so sánh
trung vị, trung bình và tỷ lệ đêm không sẵn sàng theo từng snapshot. Cả hai
phía dùng cùng công thức. Với giá, phía trước QA lấy mọi giá dương hữu hạn,
phía sau áp dụng quyết định QA. Với calendar, mỗi listing cần đủ 90 ngày
quan sát và mỗi cặp listing/ngày chỉ tính một lần ở cả hai phía. `n_before`
và `n_after` là số giá dùng để tính thống kê giá hoặc số listing đủ ngày
để tính tỷ lệ. `delta` là giá trị sau trừ trước, tính bằng EUR/đêm cho giá
và tỷ lệ từ 0 đến 1 cho calendar.

## Cài đặt môi trường

Yêu cầu **Python 3.12** (xem [.python-version](.python-version)).

```bash
# 1. Tạo môi trường ảo
python3 -m venv .venv

# 2. Kích hoạt môi trường
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows

# 3. Cài các thư viện
pip install -r requirements.txt

# 4. Tạo file .env chứa API key của Gemini
cp .env.example .env
# Mở file .env và điền GEMINI_API_KEY=<api_key_của_nhóm_bạn>
```

> ⚠️ **Không bao giờ** commit file `.env` hay API key lên Git. File [`.gitignore`](.gitignore) đã loại trừ nó.

## Chạy pipeline

**Chạy đầy đủ** (có gọi LLM):

```bash
python run_pipeline.py --config configs/lisbon.yaml
```

**Chạy bỏ qua LLM** (dùng kết quả đã cache):

```bash
python run_pipeline.py --config configs/lisbon.yaml --skip-llm
```

Cờ `--skip-llm` sẽ không gọi lại Gemini API mà dùng kết quả đã lưu trong cache (`data/processed/llm_results.parquet`); pipeline vẫn tạo đầy đủ các sản phẩm không liên quan đến LLM. Nếu chưa có cache, các phần phụ thuộc LLM sẽ báo "cần kết quả LLM" và các phần còn lại vẫn chạy bình thường.

## Tính tái lập (Reproducibility)

- **Seed cố định** lấy từ file config (`seed: 42`) — mọi bước chọn mẫu ngẫu nhiên đều dùng seed này.
- Chạy pipeline hai lần → các con số phải giống hệt nhau.
- Dữ liệu gốc (`data/raw/`) không bao giờ bị sửa đổi.

## Đóng góp & phân công

Xem [TASKS.md](TASKS.md) — bảng phân công chi tiết theo module và các mốc (milestone).

## Quy định sử dụng AI

Xem [AI_USAGE.md](AI_USAGE.md) — bắt buộc ghi lại mọi việc sử dụng AI theo quy định của môn học.
