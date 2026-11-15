"""Baseline KHÔNG dùng LLM: phân loại review bằng VADER + từ điển tuỳ chỉnh.

Mục đích: làm điểm so sánh để trả lời câu hỏi "LLM có đáng tiền/đáng tin hơn
phương pháp truyền thống không?" Kết quả baseline được đánh giá trên cùng
bộ hand labels với LLM (xem src/evaluate.py).

Sử dụng VADER (Valence Aware Dictionary and sEntiment Reasoner) làm nền tảng,
cho phép bổ sung từ điển Airbnb (airbnb_lexicon) để tinh chỉnh theo miền.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import nltk
import pandas as pd
from nltk.sentiment.vader import SentimentIntensityAnalyzer

from src.sentiment import Sentiment

# Chỉ tải lexicon khi thực sự phân loại và máy chưa có dữ liệu.
_nltk_data_dir = Path(__file__).resolve().parent.parent / ".venv" / "nltk_data"
nltk.data.path.insert(0, str(_nltk_data_dir))

logger = logging.getLogger(__name__)

# Từ điển Airbnb để bổ sung vào VADER — có trọng số float
airbnb_lexicon: dict[str, float] = {
    # Từ tích cực trong ngữ cảnh Airbnb
    "spotless": 3.0,
    "cozy": 2.0,
    "spacious": 1.8,
    "convenient": 1.5,
    "welcoming": 1.5,
    "comfortable": 1.2,
    # Từ tiêu cực trong ngữ cảnh Airbnb
    "noisy": -1.8,
    "cramped": -2.0,
    "filthy": -3.0,
    "overpriced": -2.0,
    "misleading": -2.0,
    # Ghi đè từ VADER gây nhiễu — neutral hoá trong ngữ cảnh Airbnb
    "stop": 0.0,  # bus stop, train stop — không phải "ngừng"
    "block": 0.0,  # city block — không phải "chặn"
    "miss": 0.0,  # I miss the place không phải negative
    "issue": 0.0,  # không issue gì cả, mang tính trung lập
}

# Ngưỡng tín hiệu tối thiểu cho pos/neg và ngưỡng compound.
_DEFAULT_THRESHOLD: float = 0.05


@lru_cache(maxsize=8)
def _get_analyzer(lexicon_items: tuple[tuple[str, float], ...]) -> SentimentIntensityAnalyzer:
    try:
        analyzer = SentimentIntensityAnalyzer()
    except LookupError:
        _nltk_data_dir.mkdir(parents=True, exist_ok=True)
        nltk.download("vader_lexicon", download_dir=str(_nltk_data_dir), quiet=True, raise_on_error=True)
        analyzer = SentimentIntensityAnalyzer()
    analyzer.lexicon.update(dict(lexicon_items))
    return analyzer


def classify_review(
    text: str,
    lexicon: dict[str, float] | None = None,
    threshold: float = _DEFAULT_THRESHOLD,
) -> str | None:
    """Phân loại pos/mixed/neg; None nghĩa là chưa đủ tín hiệu để phân loại.

    mixed yêu cầu cả tỷ trọng tín hiệu pos và neg của VADER đạt threshold.
    Các review còn lại dùng dấu compound nếu |compound| >= threshold.
    Điểm gần 0 hoặc không có tín hiệu cảm xúc không tự động trở thành mixed.
    Đây là heuristic từ điển, không bảo đảm hiểu đúng mọi lời khen/chê.

    Args:
        text: Nội dung review.
        lexicon: Từ điển bổ sung {từ: trọng số float}; None = không bổ sung.
        threshold: Ngưỡng tín hiệu trong (0, 1]. Mặc định 0.05.

    Returns:
        Nhãn "pos" / "mixed" / "neg", hoặc None (abstain).
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold phải nằm trong (0, 1].")
    if not text or not text.strip():
        return None
    analyzer = _get_analyzer(tuple(sorted((lexicon or {}).items())))
    scores = analyzer.polarity_scores(text)
    if scores["pos"] >= threshold and scores["neg"] >= threshold:
        return Sentiment.MIXED.value
    compound = scores["compound"]
    if abs(compound) < threshold:
        return None
    if compound > 0:
        return Sentiment.POSITIVE.value
    return Sentiment.NEGATIVE.value


def run(config: dict[str, Any]) -> Any:
    """Chạy baseline trên toàn bộ file review đầu vào của LLM rồi lưu kết quả.

    Args:
        config: Dict cấu hình đã qua load_config().

    Returns:
        DataFrame kết quả baseline (review_id, predicted_label, ...).
    """
    input_path = Path(config["llm"]["LLM_data"])  # cùng đường dẫn với LLM
    output_path = Path(config["paths"]["reports_dir"]) / "baseline_results.parquet"

    reviews = pd.read_csv(input_path, encoding="utf-8-sig", dtype={"review_id": "string"})

    reviews["predicted_label"] = (
        reviews["comments"]
        .fillna("")
        .astype(str)
        .apply(lambda t: classify_review(t, lexicon=airbnb_lexicon))
    )

    if "review_id" in reviews.columns:
        result_columns = ["review_id", "predicted_label"]
    else:
        # fallback nếu tên cột có BOM
        bom_col = [c for c in reviews.columns if "review_id" in c.lower()]
        result_columns = bom_col + ["predicted_label"] if bom_col else ["predicted_label"]

    results = reviews[result_columns].copy()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    results.to_parquet(output_path, index=False)

    return results
