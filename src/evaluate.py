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
    from pathlib import Path

    import pandas as pd

    evaluate_config = config.get("evaluate", {})
    paths_config = config.get("paths", {})
    llm_config = config.get("llm", {})

    # Stage 1: Xác định các file đầu vào và thư mục đầu ra.
    hand_file = Path(evaluate_config["hand_labels_file"]).resolve()
    llm_file = Path(
        evaluate_config.get(
            "llm_results_file",
            llm_config.get("cache_file", "data/processed/llm_results.parquet"),
        )
    ).resolve()
    reports_dir = Path(paths_config.get("reports_dir", "reports")).resolve()
    processed_dir = Path(
        paths_config.get("processed_dir", "data/processed")
    ).resolve()
    baseline_value = evaluate_config.get("baseline_results_file")
    baseline_file = (
        Path(baseline_value).resolve()
        if baseline_value
        else reports_dir / "baseline_results.parquet"
    )
    if not baseline_file.exists():
        baseline_file = processed_dir / "baseline_results.parquet"

    # Stage 2: Đọc nhãn tay và các kết quả hiện có.
    hand = pd.read_csv(hand_file, dtype={"review_id": "string"})
    predictions: dict[str, pd.DataFrame] = {}
    if llm_file.is_file():
        predictions["llm"] = pd.read_parquet(llm_file)
    else:
        logger.warning("Bỏ qua đánh giá LLM vì thiếu kết quả: %s", llm_file)
    if baseline_file.is_file():
        predictions["baseline"] = pd.read_parquet(baseline_file)
    else:
        logger.warning("Bỏ qua đánh giá baseline vì thiếu kết quả: %s", baseline_file)

    # Stage 3: Chuẩn hóa tên cột và review_id để có thể ghép dữ liệu.
    for frame in (hand, *predictions.values()):
        frame.columns = [str(column).replace("\ufeff", "").strip().lower()
                         for column in frame.columns]
        frame["review_id"] = frame["review_id"].astype("string").str.strip()

    labels = {
        "positive": "pos", "pos": "pos",
        "negative": "neg", "neg": "neg",
        "mixed": "neutral", "neutral": "neutral",
    }

    # Stage 4: Đưa các bảng về cùng schema và chuẩn hóa nhãn.
    hand = hand.rename(columns={"label": "truth"})[["review_id", "truth"]]
    if "llm" in predictions:
        predictions["llm"] = predictions["llm"].rename(
            columns={"sentiment": "prediction"}
        )[["review_id", "prediction"]]
    if "baseline" in predictions:
        predictions["baseline"] = predictions["baseline"][[
            "review_id", "predicted_label"
        ]].rename(columns={"predicted_label": "prediction"})

    frames_to_normalize = [(hand, "truth")]
    frames_to_normalize.extend(
        (frame, "prediction") for frame in predictions.values()
    )
    for frame, column in frames_to_normalize:
        frame[column] = (
            frame[column].astype("string").str.strip().str.lower().map(labels)
        )
        frame.dropna(subset=["review_id", column], inplace=True)
        frame.drop_duplicates("review_id", keep="last", inplace=True)

    # Stage 5: Ghép dự đoán với hand labels và tính các chỉ số.
    metrics_to_save = evaluate_config.get(
        "metrics", ["accuracy", "precision", "recall", "f1"]
    )
    metrics_to_save = [str(metric).lower() for metric in metrics_to_save]
    results: dict[str, dict[str, float]] = {}
    rows: list[dict[str, Any]] = []

    for method, prediction_frame in predictions.items():
        merged = hand.merge(prediction_frame, on="review_id", how="inner")
        if merged.empty:
            logger.warning(
                "Bỏ qua đánh giá %s vì không có review_id giao nhau.", method
            )
            continue
        metrics = compute_metrics(
            merged["truth"].tolist(), merged["prediction"].tolist()
        )
        results[method] = {name: metrics[name] for name in metrics_to_save}
        rows.append({"method": method, **results[method]})

    if not rows:
        logger.warning("Không có kết quả nào để ghi báo cáo đánh giá.")
        return {"report_file": None}

    # Stage 6: Ghi kết quả đánh giá ra file CSV.
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / "evaluation_report.csv"
    pd.DataFrame(rows, columns=["method", *metrics_to_save]).to_csv(
        report_file, index=False, encoding="utf-8-sig"
    )

    logger.info("Đã ghi báo cáo đánh giá: %s", report_file)
    return {**results, "report_file": str(report_file)}
