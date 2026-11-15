TASKS.md — Bảng phân công công việc

**Cách dùng:** Mỗi thành viên cập nhật trạng thái công việc của mình  
<br/>(⬜ chưa làm / 🔄 đang làm / ✅ xong). Ghi rõ ngày hoàn thành để tiện theo dõi.

Thông tin nhóm

| **Slot** | **Họ tên** | **MSSV** | **GitHub / liên hệ** |
| -------- | ---------- | -------- | -------------------- |
| Member 1 | Nguyễn Lê Ngọc Bách     | 25024080    | https://github.com/Ngocbach07               |
| Member 2 | Nguyễn Hoàng Long    | 25024130   | https://github.com/miizuha               |
| Member 3 | Nguyễn Trương Kiến Anh     |  25024070    | https://github.com/vincenzer0               |
| Member 4 | Đinh Sỹ Đức    |  25024092    | https://github.com/syducc25-ops               |
| Member 5 | Nguyễn Bảo Anh    |  25024066   | https://github.com/baoanhnguyen015-byte               |

Thành phố phân tích

- **Main city:** Lisbon (phân tích đầy đủ: QA, KPI, LLM, viz)
- **Control city:** Porto (chỉ KPI tổng hợp để so sánh)

Phân công theo module

| **#** | **Module / việc**                                                                           | **Người phụ trách**      | **Hạn**      | **Trạng thái** |
| ----- | ------------------------------------------------------------------------------------------- | ------------------------ | ------------ | -------------- |
| 1     | Khung dự án, README                                                                         | Ngọc Bách                | tuần 1       | ✅             |
| 2     | src/download.py — tải 4 snapshot × 3 bảng + geojson / check cấu hình Yaml                   | Long / Kiến Anh          | 05/10/2026   | ✅             |
| 3     | Chuẩn bị dữ liệu review được phân công trong data/assignments/ cho các bước LLM và baseline | Ngọc Bách                | 18/10/2026   | ✅             |
| 3.1   | data/assignments/ — trích danh sách ID được phân công cho nhóm (Listing + Review)           | Ngọc Bách                | 10/10/2026   | ✅             |
| 4     | src/qa.py — làm sạch dữ liệu + bộ quy tắc QA (rule-based)                                   | Ngọc Bách/Sỹ Đức/Bảo Anh | 09/10/2026   | ✅             |
| 4.1   | reports/qa_report.csv — báo cáo kết quả QA (flag-not-delete)                                | Ngọc Bách                | 10/10/2026   | ✅             |
| 5     | src/kpi.py — tính KPI main + control city                                                   | Long / Kiến Anh          | 02/11/2026   | ✅             |
| 6     | src/llm.py — Gemini API, Pydantic schema, cache, chi phí                                    | _Sỹ Đức/ Bảo Anh_        | _06/11/2026_ | ✅             |
| 7     | src/baseline.py — regex + từ điển sentiment                                                 | _Ngọc Bách_              | _06/11/2026_ | ✅             |
| 8     | Hand labels ≥ 100 nhãn (data/samples/hand_labels.csv)                                       | _cả nhóm_                | _10/11/2026_ | ✅             |
| 9     | src/evaluate.py — accuracy/precision/recall/f1                                              | _Long/ Bách_             | _08/11/2026_ | ✅             |
| 10    | src/viz.py — 4 nhóm hình (spatial/temporal/comparison/llm)                                  | _Sỹ Đức/ Bách_           | _10/11/2026_ | ✅             |
| 11    | run_pipeline.py — nối các bước, chạy 1 lệnh                                                 | Bách                     | _15/11/2026_ | ✅             |
| 12    | Kiểm tra tái lập (chạy 2 lần ra số giống nhau)                                              | _Cả nhóm_                | _16/11/2026_ | ✅             |
| 13    | AI_USAGE.md — ghi việc dùng AI (suốt dự án)                                                 | _cả nhóm_                | liên tục     | 🔄             |

Các mốc (milestone)

| **Mốc** | **Nội dung**                   | **Hạn**      | **Trạng thái** |
| ------- | ------------------------------ | ------------ | -------------- |
| M1      | Khung dự án + tải được dữ liệu | 05/10/2026   | ✅             |
| M2      | QA + KPI hoàn chỉnh            | _02/11/2026_ | ✅             |
| M3      | LLM + baseline + đánh giá      | _10/11/2026_ | ✅             |
| M4      | Trực quan hoá + báo cáo cuối   | _20/11/2026_ | ⬜             |

Ghi chú chung

- **Seed cố định** lấy từ configs/bangkok.yaml (seed: 42) — mọi bước ngẫu nhiên đều phải dùng seed này.
- **Không bao giờ** commit data/raw/, data/processed/, .env (đã có trong .gitignore).
- **Hand labels** (data/samples/) thì VẪN commit lên repo.
- Mỗi khi nhận task phải đọc lại code của task trước để hiểu pipeline.
- Mỗi lần dùng AI cho việc quan trọng → ghi ngay vào AI_USAGE.md.
