"""Đánh giá độ chính xác của LLM và baseline so với hand labels.

Đầu vào:
    - Hand labels (data/samples/hand_labels.csv, ≥100 nhãn do thành viên gán tay).
    - Kết quả LLM (data/processed/llm_results.parquet).
    - Kết quả baseline (data/processed/baseline_results.parquet).

Đầu ra:
    - Bảng các chỉ số (accuracy, precision, recall, f1 — theo config
      evaluate.metrics) cho CẢ LLM và baseline, ghi ra reports/.

TODO (member phụ trách evaluate):
    - Gộp (merge) dự đoán với hand labels theo review_id.
    - Tính các chỉ số (tự viết hoặc dùng sklearn nếu nhóm thống nhất thêm).
    - Viết báo cáo so sánh ngắn: LLM hơn baseline bao nhiêu %.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def compute_metrics(y_true: list[str], y_pred: list[str]) -> dict[str, float]:
    """Tính accuracy, precision, recall, f1 (macro) cho bài toán 3 lớp.

    Args:
        y_true: Danh sách nhãn thật (pos/neg/neutral).
        y_pred: Danh sách nhãn dự đoán.

    Returns:
        Dict {"accuracy": ..., "precision": ..., "recall": ..., "f1": ...}.

    TODO (member phụ trách evaluate): triển khai ma trận nhầm lẫn (confusion
          matrix) rồi tính các chỉ số macro-average; xử lý chia cho 0.
    """
    if len(y_true) != len(y_pred):
        raise ValueError("y_true và y_pred phải cùng độ dài.")
    raise NotImplementedError("TODO: compute_metrics() chưa được triển khai.")


def run(config: dict[str, Any]) -> Any:
    """Đánh giá LLM & baseline trên hand labels rồi ghi báo cáo ra reports/.

    Args:
        config: Dict cấu hình đã qua load_config().

    Returns:
        Dict/Dữ liệu các chỉ số đã tính.

    TODO (member phụ trách evaluate): đọc hand labels file
          (evaluate.hand_labels_file), gọi compute_metrics cho từng phương
          pháp, ghi reports/evaluation_report.csv và log tóm tắt.
    """
    logger.info("Bước đánh giá — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: evaluate.run() chưa được triển khai.")
