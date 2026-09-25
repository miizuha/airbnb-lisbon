"""Baseline KHÔNG dùng LLM: phân loại review bằng regex + từ điển sentiment.

Mục đích: làm điểm so sánh để trả lời câu hỏi "LLM có đáng tiền/đáng tin hơn
phương pháp truyền thống không?" Kết quả baseline được đánh giá trên cùng
bộ hand labels với LLM (xem src/evaluate.py).

TODO (member phụ trách baseline):
    - Xây từ điển sentiment (file config baseline.lexicon_file): mỗi dòng
      một từ/cụm từ -> nhãn (pos/neg) và trọng số (nếu cần).
    - Quy tắc: đếm số từ pos/neg trong review (có xử lý phủ định "not/no/không").
    - Trả về nhãn pos/neg/neutral theo ngưỡng do nhóm quy ước (ghi rõ quy ước).
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Từ điển tối thiểu để chạy thử — TODO: thay bằng file lexicon đầy đủ
DEFAULT_LEXICON: dict[str, int] = {
    # tiếng Anh
    "clean": 1,
    "great": 1,
    "amazing": 1,
    "dirty": -1,
    "terrible": -1,
    # tiếng Việt
    "sạch": 1,
    "tốt": 1,
    "bẩn": -1,
    "tệ": -1,
}


def classify_review(text: str, lexicon: dict[str, int] | None = None, threshold: int = 0) -> str:
    """Phân loại một review thành pos/neg/neutral không dùng LLM.

    Quy tắc đơn giản:
        score = tổng trọng số các từ khớp trong từ điển (bỏ qua hoa/thường);
        nếu score > threshold  -> "pos"
        nếu score < -threshold -> "neg"
        còn lại                -> "neutral"

    Args:
        text: Nội dung review.
        lexicon: Từ điển {từ: trọng số}; None thì dùng DEFAULT_LEXICON.
        threshold: Ngưỡng điểm (>=0) để tránh phân loại vội.

    Returns:
        Nhãn "pos" / "neg" / "neutral".

    TODO (member phụ trách baseline):
        - Xử lý phủ định (từ "not", "không" đứng trước sẽ đảo dấu).
        - Khớp cụm từ nhiều từ (n-gram) thay vì chỉ từ đơn.
    """
    if not text:
        return "neutral"
    lex = lexicon or DEFAULT_LEXICON
    text_lower = text.lower()
    score = sum(weight for word, weight in lex.items() if word in text_lower)
    if score > threshold:
        return "pos"
    if score < -threshold:
        return "neg"
    return "neutral"


def run(config: dict[str, Any]) -> Any:
    """Chạy baseline trên cùng bộ review đã dùng cho LLM rồi lưu kết quả.

    Args:
        config: Dict cấu hình đã qua load_config().

    Returns:
        DataFrame kết quả baseline (review_id, predicted_label, score...).

    TODO (member phụ trách baseline): đọc cùng tập review như src/llm.py,
          áp classify_review hàng loạt, lưu ra data/processed/baseline_results.parquet.
    """
    logger.info("Bước baseline — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: baseline.run() chưa được triển khai.")
