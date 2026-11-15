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
| `kpi.py` | Tính 7 KPI (median_price, avg_price, room_type_proportion, occupancy_rate, listing_growth, review_activity, minimum_nights_avg) | `data/raw/` (full, đã QA) | `data/processed/kpi_*.parquet` |
| `llm.py` | Gọi Gemini API để trích xuất sentiment + chủ đề từ reviews | `data/assignments/` (file review đã chọn) | `data/processed/llm_results.parquet` |
| `baseline.py` | Baseline rule-based (regex + từ điển sentiment) | `data/assignments/` (file review đã chọn) | `reports/baseline_results.parquet` |
| `evaluate.py` | So sánh LLM & baseline vs hand labels | `data/samples/hand_labels.csv` | Metrics (accuracy, precision, recall, f1) |
| `viz.py` | Vẽ 4 nhóm hình (spatial, temporal, comparison, llm) | Các kết quả ở trên | `figures/` |

Quy ước sentiment dùng chung: `pos` / `mixed` / `neg`, trong đó `mixed` là
vừa khen vừa chê, không đồng nghĩa với `neutral`. Baseline không đủ tín hiệu
thì để trống dự đoán (abstain); evaluator vẫn tính trường hợp này là sai.
Xem [quy ước nhãn, phạm vi mẫu LLM và kết quả đánh giá](reports/evaluation_notes.md).

## Các KPI

Hệ thống gồm **7 KPI** (định nghĩa trong `configs/<city>.yaml → kpi.metrics`):

| KPI | Nguồn | Ý nghĩa |
|-----|-------|---------|
| `median_price` | listings | Giá trung vị mỗi đêm theo snapshot |
| `avg_price` | listings | Giá trung bình mỗi đêm (chênh lệch với median → bất bình đẳng giá) |
| `room_type_proportion` | listings | Tỷ lệ loại phòng (Entire home/apt, Private room, Shared room) |
| `occupancy_rate` | calendar | Tỷ lệ đêm có khách (quy ước 90 ngày) |
| `listing_growth` | listings | Tăng trưởng số listing giữa các snapshot |
| `review_activity` | reviews | Số review mới theo tháng |
| `minimum_nights_avg` | listings | Số đêm tối thiểu trung bình (phản ánh tác động quy định pháp lý) |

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
