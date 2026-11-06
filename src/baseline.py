"""Baseline KHÔNG dùng LLM: phân loại review bằng VADER + từ điển tuỳ chỉnh.

Mục đích: làm điểm so sánh để trả lời câu hỏi "LLM có đáng tiền/đáng tin hơn
phương pháp truyền thống không?" Kết quả baseline được đánh giá trên cùng
bộ hand labels với LLM (xem src/evaluate.py).

Sử dụng VADER (Valence Aware Dictionary and sEntiment Reasoner) làm nền tảng,
cho phép bổ sung từ điển Airbnb (airbnb_lexicon) để tinh chỉnh theo miền.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

import nltk
import pandas as pd
from nltk.sentiment.vader import SentimentIntensityAnalyzer

# Đảm bảo VADER lexicon có sẵn (download 1 lần vào thư mục venv)
_nltk_data_dir = Path(__file__).resolve().parent.parent / ".venv" / "nltk_data"
_nltk_data_dir.mkdir(parents=True, exist_ok=True)
nltk.data.path.insert(0, str(_nltk_data_dir))
nltk.download("vader_lexicon", download_dir=str(_nltk_data_dir), quiet=True)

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

# Ngưỡng VADER mặc định (compound score từ -1 đến 1)
# compound >=  NEUTRAL_THRESHOLD  → pos
# compound <= -NEUTRAL_THRESHOLD  → neg
# còn lại                         → neutral
_DEFAULT_THRESHOLD: float = 0.05


def classify_review(
    text: str,
    lexicon: dict[str, float] | None = None,
    threshold: float = _DEFAULT_THRESHOLD,
) -> str:
    """Phân loại một review thành pos/neg/neutral bằng VADER + từ điển tuỳ chỉnh.

    Quy tắc (dùng compound score của VADER, range [-1, 1]):
        compound = VADER(text) + trọng số từ *lexicon*;
        nếu |compound| < threshold → "neutral"
        nếu  compound >  0         → "pos"
        nếu  compound <  0         → "neg"

    Args:
        text: Nội dung review.
        lexicon: Từ điển bổ sung {từ: trọng số float}; None = không bổ sung.
        threshold: Bán kính vùng trung tính (>= 0). Mặc định 0.05 (VADER convention).

    Returns:
        Nhãn "pos" / "neg" / "neutral".
    """
    if not text:
        return "neutral"

    analyzer = SentimentIntensityAnalyzer()
    if lexicon:
        analyzer.lexicon.update(lexicon)

    compound = analyzer.polarity_scores(text.lower())["compound"]

    if abs(compound) < threshold:
        return "neutral"
    if compound > 0:
        return "pos"
    return "neg"


def run(config: dict[str, Any]) -> Any:
    """Chạy baseline trên cùng bộ review đã dùng cho LLM rồi lưu kết quả.

    Args:
        config: Dict cấu hình đã qua load_config().

    Returns:
        DataFrame kết quả baseline (review_id, predicted_label, ...).
    """
    input_path = Path(config["llm"]["LLM_data"])  # cùng đường dẫn với LLM
    output_path = Path(config["paths"]["reports_dir"]) / "baseline_results.parquet"

    reviews = pd.read_csv(input_path, encoding="utf-8-sig")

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