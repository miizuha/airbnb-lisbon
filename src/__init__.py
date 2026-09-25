"""Package src — các module của pipeline phân tích Inside Airbnb.

Các module:
    - config_loader : đọc + kiểm tra cấu hình YAML.
    - download      : tải snapshot dữ liệu (main + control city).
    - qa            : kiểm tra chất lượng dữ liệu rule-based.
    - kpi           : tính các chỉ số KPI.
    - llm           : phân tích review bằng Gemini (Pydantic + cache).
    - baseline      : baseline không dùng LLM (regex + từ điển sentiment).
    - evaluate      : đánh giá độ chính xác LLM & baseline vs hand labels.
    - viz           : vẽ 4 nhóm hình (không gian, thời gian, so sánh, LLM).

TODO: Giữ file này rỗng (chỉ docstring) — viết code trong module tương ứng.
"""
