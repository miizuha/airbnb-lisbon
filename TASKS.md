# TASKS.md — Bảng phân công công việc

> **Cách dùng:** Mỗi thành viên cập nhật trạng thái công việc của mình
> (⬜ chưa làm / 🔄 đang làm / ✅ xong). Ghi rõ ngày hoàn thành để tiện theo dõi.

## Thông tin nhóm


| Slot     | Họ tên | MSSV   | GitHub / liên hệ |
| ---------- | ---------- | -------- | -------------------- |
| Member 1 | _TODO_   | _TODO_ | _TODO_             |
| Member 2 | _TODO_   | _TODO_ | _TODO_             |
| Member 3 | _TODO_   | _TODO_ | _TODO_             |
| Member 4 | _TODO_   | _TODO_ | _TODO_             |

## Thành phố phân tích

- **Main city:** Lisbon (phân tích đầy đủ: QA, KPI, LLM, viz) 
- **Control city:** Porto (chỉ KPI tổng hợp để so sánh)

---

## Phân công theo module


| #   | Module / việc                                                                     | Người phụ trách | Hạn       | Trạng thái |
| ----- | ------------------------------------------------------------------------------------ | --------------------- | ------------ | -------------- |
| 1   | Khung dự án, README                                                              | Ngọc Bách         | tuần 1    | ✅           |
| 2   | `src/download.py` — tải 4 snapshot × 3 bảng + geojson / check cấu hình Yaml | Long / Kiến Anh    | 05/10/2026 | ✅           |
| 3   | `src/qa.py` — các luật QA                                                      | Sỹ Đức/Bảo Anh  | 09/10/2026 | 🔄           |
| 3.1 | `reports/qa_report.csv`                                                            | Ngọc Bách         | 10/10/2026 | 🔄           |
| 4   | `src/kpi.py` — tính KPI main + control city                                      | _TODO_              | _TODO_     | ⬜           |
| 5   | `src/llm.py` — Gemini API, Pydantic schema, cache, chi phí                       | _TODO_              | _TODO_     | ⬜           |
| 6   | `src/baseline.py` — regex + từ điển sentiment                                  | _TODO_              | _TODO_     | ⬜           |
| 7   | Hand labels ≥ 100 nhãn (`data/samples/hand_labels.csv`)                          | _cả nhóm_         | _TODO_     | ⬜           |
| 8   | `src/evaluate.py` — accuracy/precision/recall/f1                                  | _TODO_              | _TODO_     | ⬜           |
| 9   | `src/viz.py` — 4 nhóm hình (spatial/temporal/comparison/llm)                    | _TODO_              | _TODO_     | ⬜           |
| 10  | `run_pipeline.py` — nối các bước, chạy 1 lệnh                               | Member 1            | _TODO_     | 🔄           |
| 11  | Kiểm tra tái lập (chạy 2 lần ra số giống nhau)                              | _TODO_              | _TODO_     | ⬜           |
| 12  | `AI_USAGE.md` — ghi việc dùng AI (suốt dự án)                                | _cả nhóm_         | liên tục | 🔄           |

## Các mốc (milestone)


| Mốc | Nội dung                              | Hạn   | Trạng thái |
| ------ | ---------------------------------------- | -------- | -------------- |
| M1   | Khung dự án + tải được dữ liệu | _TODO_ | 🔄           |
| M2   | QA + KPI hoàn chỉnh                  | _TODO_ | ⬜           |
| M3   | LLM + baseline + đánh giá           | _TODO_ | ⬜           |
| M4   | Trực quan hoá + báo cáo cuối      | _TODO_ | ⬜           |

---

## Ghi chú chung

- **Seed cố định** lấy từ `configs/bangkok.yaml` (`seed: 42`) — mọi bước ngẫu nhiên đều phải dùng seed này.
- **Không bao giờ** commit `data/raw/`, `data/processed/`, `.env` (đã có trong `.gitignore`).
- **Hand labels** (`data/samples/`) thì VẪN commit lên repo.
- Mỗi khi nhận task phải đọc lại code của task trước để hiểu pipeline.
- Mỗi lần dùng AI cho việc quan trọng → ghi ngay vào `AI_USAGE.md`.
