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

# Fix lỗi chia cho 0
def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0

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
    labels = ["pos", "neg", "neutral"]

    # Chuẩn hóa, kiểm tra nhãn lạ và xây dựng confusion matrix
    y_true = [str(x).strip().lower() for x in y_true]
    y_pred = [str(x).strip().lower() for x in y_pred]
    unknown = (set(y_true) | set(y_pred)) - set(labels)
    if unknown:
        raise ValueError(
            f"Nhãn không hợp lệ: {sorted(unknown)}. Chỉ chấp nhận: {labels}."
        )
    matrix = {t: {p: 0 for p in labels} for t in labels}
    for t, p in zip(y_true, y_pred):
        matrix[t][p] += 1

    precisions, recalls, f1s = [], [], []
    for c in labels:
        tp = matrix[c][c]
        fp = sum(matrix[t][c] for t in labels) - tp
        fn = sum(matrix[c].values()) - tp
        p = _safe_div(tp, tp + fp)
        r = _safe_div(tp, tp + fn)
        f = _safe_div(2 * p * r, p + r)
        precisions.append(p)
        recalls.append(r)
        f1s.append(f)

    total = len(y_true)
    correct = sum(matrix[c][c] for c in labels)   # tổng đường chéo

    return {
        "accuracy": _safe_div(correct, total),
        "precision": sum(precisions) / len(labels),
        "recall": sum(recalls) / len(labels),
        "f1": sum(f1s) / len(labels),
    }
    #raise NotImplementedError("TODO: compute_metrics() chưa được triển khai.")        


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
