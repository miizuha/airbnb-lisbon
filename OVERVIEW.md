# Inside Airbnb — Phân tích thị trường Airbnb theo thành phố

Dự án nhóm môn học **Lập trình xử lý dữ liệu** (UET — học kỳ 2627-1).

Nhóm xây dựng một **pipeline phân tích end-to-end, đáng tin cậy và tái lập được (reproducible)** cho thị trường Airbnb của một thành phố (thành phố chính — main city), dựa trên 4 snapshot theo quý của Inside Airbnb:

- `listings.csv.gz` — danh sách chỗ ở (listing)
- `calendar.csv.gz` — lịch sẵn sàng/ giá theo ngày
- `reviews.csv.gz` — đánh giá của khách
- `neighbourhoods.geojson` — ranh giới các khu vực (để vẽ bản đồ)

Ngoài ra có **một thành phố đối chứng (control city)** — chỉ tính các KPI tổng hợp (aggregate) để so sánh, không phân tích sâu.

Pipeline bao gồm: tải dữ liệu → kiểm tra chất lượng (QA) → tính KPI → phân tích đánh giá bằng LLM (Gemini) → baseline không dùng LLM → đánh giá chất lượng → trực quan hoá. Tất cả được điều khiển bởi một file cấu hình YAML và chạy bằng **một dòng lệnh**.

---

## Cấu trúc dự án

```
2627-LTXLDL-Airbnb-TeamName/
├── run_pipeline.py          # Điểm vào: chạy toàn bộ pipeline bằng 1 lệnh
├── configs/
│   └── bangkok.yaml         # Cấu hình cho thành phố (copy và sửa cho thành phố khác)
├── src/
│   ├── config_loader.py     # Đọc + kiểm tra config YAML
│   ├── download.py          # Tải 4 snapshot × 3 bảng + geojson (main + control city)
│   ├── qa.py                # Kiểm tra chất lượng dữ liệu theo luật (rule-based)
│   ├── kpi.py               # Tính các chỉ số KPI (sau QA)
│   ├── llm.py               # Gọi Gemini API để structured hóa reviews (Pydantic + cache)
│   ├── baseline.py          # Baseline không dùng LLM (regex + từ điển sentiment)
│   ├── evaluate.py          # Đánh giá độ chính xác LLM & baseline vs hand labels
│   └── viz.py               # Vẽ 4 nhóm hình (không gian, thời gian, so sánh, LLM)
├── data/
│   ├── raw/                 # Dữ liệu gốc tải về (KHÔNG BAO GIỜ sửa đổi)
│   ├── processed/           # Dữ liệu đã xử lý, KPI, kết quả LLM/baseline (parquet/csv)
│   └── samples/             # Hand labels (≥100 nhãn) dùng để đánh giá
├── figures/                 # Các hình vẽ tự sinh bởi pipeline
├── reports/                 # Báo cáo QA (qa_report.csv), chi phí LLM, v.v.
├── notebooks/               # Chỉ dùng để KHÁM PHÁ (không phải pipeline chính)
├── tests/                   # (Tự kiểm tra nhanh — xem phần Self-test bên dưới)
├── TASKS.md                 # Bảng phân công công việc giữa các thành viên
└── AI_USAGE.md              # Ghi lại việc sử dụng AI (BẮT BUỘC theo quy định môn học)
```

---

## Cài đặt môi trường

Yêu cầu Python 3.12 (xem `.python-version`).

```bash
# 1. Tạo môi trường ảo (ví dụ với venv)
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

> ⚠️ **Không bao giờ commit file `.env` hay API key lên Git.** File `.gitignore` đã loại trừ nó.

---

## Chạy pipeline

### Chạy đầy đủ (có gọi LLM)

```bash
python run_pipeline.py --config configs/bangkok.yaml
```

### Chạy bỏ qua LLM (dùng kết quả đã cache)

```bash
python run_pipeline.py --config configs/bangkok.yaml --skip-llm
```

Cờ `--skip-llm` sẽ **không gọi lại Gemini API** mà dùng kết quả đã lưu trong cache (`data/processed/llm_results.parquet`); pipeline vẫn tạo đầy đủ các sản phẩm không liên quan đến LLM. Nếu chưa có cache, các phần phụ thuộc LLM sẽ báo "cần kết quả LLM" và các phần còn lại vẫn chạy bình thường.

### Tính tái lập (Reproducibility)

- **Seed** cố định lấy từ file config (`seed: 42`) — mọi bước chọn mẫu ngẫu nhiên đều dùng seed này.
- Chạy pipeline **hai lần → các con số phải giống hệt nhau**.
- Dữ liệu gốc (`data/raw/`) không bao giờ bị sửa đổi.

---

## Tự kiểm tra (Self-test)

<!-- TODO: Sau khi hoàn thiện pipeline, nhóm bổ sung hướng dẫn tự kiểm tra nhanh vào đây.
     Ví dụ:
     - python tests/test_pipeline.py       : chạy các kiểm tra nhanh (nếu có)
     - Kiểm tra 2 lần chạy ra số giống nhau
     - Kiểm tra reports/qa_report.csv tồn tại và có đủ các luật QA
-->

_Phần này sẽ được bổ sung khi pipeline hoàn thiện._

---

## Đóng góp & phân công

Xem [`TASKS.md`](TASKS.md) — bảng phân công chi tiết theo module và các mốc (milestone).

## Quy định sử dụng AI

Xem [`AI_USAGE.md`](AI_USAGE.md) — **bắt buộc** ghi lại mọi việc sử dụng AI theo quy định của môn học.
