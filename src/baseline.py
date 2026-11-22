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

# Ngưỡng tín hiệu tối thiểu để nhận diện mixed.
_DEFAULT_THRESHOLD: float = 0.05


def _load_lexicon(config: dict[str, Any]) -> dict[str, float]:
    """Đọc từ điển bổ sung từ config, có fallback về từ điển tích hợp."""
    configured_path = config.get("baseline", {}).get("lexicon_file")
    if not configured_path:
        return airbnb_lexicon

    lexicon_path = Path(configured_path)
    if not lexicon_path.is_absolute():
        lexicon_path = Path(__file__).resolve().parent.parent / lexicon_path
    if not lexicon_path.is_file():
        logger.warning(
            "Không tìm thấy lexicon_file=%s; dùng từ điển tích hợp.",
            lexicon_path,
        )
        return airbnb_lexicon

    try:
        lexicon_frame = pd.read_csv(lexicon_path, encoding="utf-8-sig")
        required_columns = {"term", "score"}
        if not required_columns.issubset(lexicon_frame.columns):
            raise ValueError("cần có hai cột term và score")
        loaded = {
            str(term).strip().lower(): float(score)
            for term, score in zip(lexicon_frame["term"], lexicon_frame["score"])
            if pd.notna(term) and pd.notna(score) and str(term).strip()
        }
    except (OSError, ValueError, TypeError) as exc:
        logger.warning(
            "Không đọc được lexicon_file=%s (%s); dùng từ điển tích hợp.",
            lexicon_path,
            exc,
        )
        return airbnb_lexicon

    return loaded or airbnb_lexicon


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
) -> str:
    """Phân loại review thành đúng một trong ba nhãn pos/mixed/neg.

    mixed yêu cầu cả tỷ trọng tín hiệu pos và neg của VADER đạt threshold.
    Các review còn lại dùng dấu compound để chọn pos hoặc neg. Khi compound
    bằng 0, baseline chọn pos theo tie-break cố định để không tạo nhãn thứ tư
    hoặc giá trị thiếu. Đây là heuristic từ điển, không bảo đảm hiểu đúng mọi
    lời khen/chê.

    Args:
        text: Nội dung review.
        lexicon: Từ điển bổ sung {từ: trọng số float}; None = không bổ sung.
        threshold: Ngưỡng tín hiệu trong (0, 1]. Mặc định 0.05.

    Returns:
        Một trong ba nhãn "pos" / "mixed" / "neg".
    """
    if not 0 < threshold <= 1:
        raise ValueError("threshold phải nằm trong (0, 1].")
    analyzer = _get_analyzer(tuple(sorted((lexicon or {}).items())))
    scores = analyzer.polarity_scores(text)
    if scores["pos"] >= threshold and scores["neg"] >= threshold:
        return Sentiment.MIXED.value
    compound = scores["compound"]
    if compound >= 0:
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

    lexicon = _load_lexicon(config)
    reviews["predicted_label"] = (
        reviews["comments"]
        .fillna("")
        .astype(str)
        .apply(lambda t: classify_review(t, lexicon=lexicon))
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
