# Bài tập lớn cuối kỳ — Inside Airbnb

**Môn học:** Lập trình xử lý dữ liệu (UET.DSE2049), học kỳ 1, năm học 2026–2027.

**Đề bài chính thức:** [Bài tập lớn Inside Airbnb](https://courses.iaidev.com/programming-for-data-processing/2627-1/projects/project_airbnb.html).

Đọc đầy đủ đề bài, phân công nhóm/thành phố và thông báo trên Canvas trước khi bắt đầu. Yêu cầu, thời hạn và rubric áp dụng theo thông báo chính thức mới nhất.

Repo template ban đầu chỉ có README này. Nhóm tự xây dựng mã nguồn, cấu hình và các sản phẩm theo đề bài, đồng thời cập nhật các mục bên dưới trong quá trình làm.

## Tạo repo của nhóm

1. Một thành viên mở [airbnb-project-template](https://github.com/tiendat-aops/airbnb-project-template), chọn **Use this template → Create a new repository**.
2. Chọn **Owner: `uet-iai-notebook-labs-2026`** và **Private**. Chỉ tạo một repo cho cả nhóm.
3. Tên gợi ý: `2627-LTXLDL-Airbnb-<TenNhom>`. Ví dụ: `2627-LTXLDL-Airbnb-dse2049_7-nhom01`.
4. Cấp quyền làm việc cho các thành viên trong nhóm; bảo đảm giảng viên phụ trách có quyền truy cập.
5. Điền URL repo vào bảng đăng ký do giảng viên cung cấp.

Nếu chưa có quyền đọc template hoặc tạo repo trong org, liên hệ giảng viên.

## Thông tin nhóm

- **Mã lớp:** 2627I_UET.DSE2049_7
- **Tên/mã nhóm:** dse2049_7-nhom13
- **Thành phố được phân công:** Lisbon
- **Bên đặt hàng phân tích:** Hiệp hội du lịch Bồ Đào Nha
- **Bốn mốc dữ liệu:** `2025-09-21`, `2025-12-25`, `2026-03-26`, `2026-06-23` 

| Họ tên | MSSV | GitHub username | Công việc phụ trách |
|---|---|---|---|
| Nguyễn Lê Ngọc Bách (nhóm trưởng) | 25024080 | Ngocbach07 | Khung dự án và README; chuẩn bị dữ liệu phân công (`data/assignments/`); QA (`src/qa.py`, `reports/qa_report.csv`); baseline (`src/baseline.py`); nối pipeline (`run_pipeline.py`); cùng làm đánh giá và trực quan hóa |
| Nguyễn Hoàng Long | 25024130 | miizuha | Tải dữ liệu (`src/download.py`); KPI (`src/kpi.py`); đánh giá (`src/evaluate.py`) |
| Nguyễn Trương Kiến Anh | 25024070 | vincenzer0 | Tải dữ liệu và kiểm tra cấu hình YAML (`src/download.py`, `src/config_loader.py`); KPI (`src/kpi.py`) |
| Đinh Sỹ Đức | 25024092 | syducc25-ops | QA (`src/qa.py`); pipeline LLM (`src/llm.py`); trực quan hóa (`src/viz.py`) |
| Nguyễn Bảo Anh | 25024066 | baoanhnguyen015-byte | QA (`src/qa.py`); pipeline LLM (`src/llm.py`) |

Cả nhóm cùng gán nhãn tay (`data/samples/hand_labels.csv`), kiểm tra tái lập và cập nhật `AI_USAGE.md`. Phân công chi tiết và tiến độ nằm trong `TASKS.md`. Mỗi thành viên cần hiểu và giải thích được toàn bộ sản phẩm của nhóm.

## Cài đặt và chạy

Các lệnh dưới đây chạy từ thư mục gốc của repo.

**Phiên bản Python:** 3.12.3 (ghi trong `.python-version`).

**Cài môi trường và thư viện:** danh sách thư viện nằm trong `requirements.txt` (pandas, numpy, matplotlib, seaborn, geopandas, pyarrow, requests, pyyaml, google-genai, pydantic, python-dotenv, nltk).

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Baseline dùng bộ từ điển VADER của NLTK. Nếu máy chưa có, tải một lần:

```bash
python -c "import nltk; nltk.download('vader_lexicon')"
```

**Cấu hình thành phố, snapshot và tham số:** toàn bộ nằm trong `configs/lisbon.yaml`.

- `city.main`: thành phố Lisbon, tiền tệ EUR, bốn snapshot `2025-09-21`, `2025-12-25`, `2026-03-26`, `2026-06-23` và `base_url` của Inside Airbnb.
- `project.seed`: seed cố định 42.
- `paths`: thư mục dữ liệu gốc, dữ liệu xử lý, nhãn tay, hình và báo cáo.
- `qa`: danh sách 31 luật QA, ngưỡng giá (`price_factor: 10.0`, tức 10 × P99), độ phủ lịch tối thiểu 365 ngày, tỷ lệ review rỗng tối đa 10% và quyết định xử lý cho từng luật.
- `kpi`: danh sách KPI và tham số (năm bắt đầu tính mùa vụ review, cửa sổ lịch cho phân tích kỳ ở ngắn).
- `llm`: model `gemini-3.5-flash-lite`, 50 review mỗi lần gọi, tối đa 2.500 review, tệp mẫu `data/assignments/reviews_C07_G13_LLM_2500.csv`, tệp cache, trần chi phí 5 USD và đơn giá token.
- `baseline`: dùng VADER cùng từ điển bổ sung tại `data/processed/sentiment_lexicon.csv`; đây là file đầu vào tĩnh được commit để mọi thành viên chạy cùng một baseline.
- `evaluate`: tệp nhãn tay `data/samples/hand_labels.csv` và các chỉ số accuracy, precision, recall, F1.

Muốn đổi thành phố hoặc snapshot thì sửa các mục trên, hoặc tạo một tệp YAML mới trong `configs/` rồi truyền vào `--config`.

**Biến môi trường chứa API key:** `GEMINI_API_KEY` (Google Gemini API). Sao chép `.env.example` thành `.env` ở thư mục gốc rồi điền khóa của mình; `src/llm.py` đọc khóa từ `.env` hoặc từ biến môi trường. Không commit `.env`.

```bash
cp .env.example .env    # Windows: copy .env.example .env
```

**Một lệnh chạy toàn bộ pipeline, bao gồm LLM:**

```bash
python run_pipeline.py --config configs/lisbon.yaml
```

Pipeline chạy lần lượt bảy bước: tải dữ liệu, QA, KPI, phân tích review bằng LLM, baseline, đánh giá trên nhãn tay và vẽ hình. Kết quả LLM được cache trong `data/processed/llm_results.parquet`; review đã có trong cache với cùng model, cùng phiên bản prompt và cùng nội dung sẽ không gọi API lại. Thêm cờ `--skip-llm` để chỉ dùng cache, không gọi API:

```bash
python run_pipeline.py --config configs/lisbon.yaml --skip-llm
```

Kiểm tra nhanh sau khi thay đổi mã nguồn:

```bash
python -m py_compile run_pipeline.py src/*.py scripts/*.py
python run_pipeline.py --config configs/lisbon.yaml --skip-llm
```

**Các tệp kết quả để đối chiếu:**

| Nhóm | Tệp |
|---|---|
| Dữ liệu gốc | `data/raw/lisbon/<snapshot>/` gồm `listings.csv.gz`, `calendar.csv.gz`, `reviews.csv.gz`, `neighbourhoods.geojson` |
| QA | `reports/qa_report.csv`, `reports/qa_kpi_comparison.csv` |
| KPI | `data/processed/kpi_lisbon.csv`, `reports/neighbourhood_price_summary.csv` |
| Kết quả LLM | `data/processed/llm_results.parquet`, `data/processed/llm_cost_report.json` |
| Từ điển baseline | `data/processed/sentiment_lexicon.csv` |
| Baseline và đánh giá | `reports/baseline_results.parquet`, `reports/evaluation_report.csv` |
| Hình | `figures/`: `qa_before_after.png`, `temporal_price_distribution.png`, `spatial_median_price.png`, `temporal_review_activity.png`, `review_seasonality.png`, `temporal_room_type_proportion.png`, `price_by_room_type.png`, `room_type_revenue.png`, `host_concentration.png`, `short_stay_policies.png`, `short_stay_calendar.png`, `llm_sentiment.png`, `llm_aspects.png`, `review_analysis_baseline_llm.png` |

`data/raw/`, `data/processed/`, `figures/` và các tệp pipeline sinh ra trong `reports/` không được commit. Các thư mục này chỉ giữ `.gitkeep` trong repository và được pipeline tạo lại khi chạy.

## Lưu ý khi làm bài

- Commit và push thường xuyên từ đầu kỳ.
- Tạo `.gitignore` trước khi thêm dữ liệu hoặc khóa API: loại `data/raw/`, `.venv/`, `.env` và mọi tệp chứa khóa thật.
- Tạo và cập nhật `AI_USAGE.md` ở gốc repo theo yêu cầu minh bạch AI trong đề bài.
- Mã nguồn phải đọc khóa API từ biến môi trường để giảng viên có thể chạy lại bằng khóa riêng.
- Tự kiểm tra bằng cách clone repo sang thư mục mới, cài môi trường theo README và chạy lại toàn bộ pipeline.

## Nộp bài

Sau khi hoàn tất sản phẩm, cập nhật báo cáo và đẩy commit cuối lên GitHub, tạo tag theo đề bài:

```bash
git tag final
git push origin final
```

Ghi commit SHA được nộp vào báo cáo. Thời hạn, cách đăng ký và lịch vấn đáp xem tại đề bài và Canvas.
