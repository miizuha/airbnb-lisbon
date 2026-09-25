"""Gọi Gemini API để structured hoá review Airbnb (Pydantic + cache).

Vai trò:
    - Đọc API key từ biến môi trường GEMINI_API_KEY (file .env, không commit).
    - Gửi review theo batch tới Gemini, nhận kết quả có cấu trúc.
    - Validate kết quả bằng mô hình Pydantic.
    - Cache kết quả vào data/processed/llm_results.parquet để chạy lại không tốn phí.
    - Ghi lại chi phí ước tính vào reports/ (theo hạn mức trong config llm.max_cost_usd).

TODO (member phụ trách LLM):
    - Chọn model (config llm.model, ví dụ gemini-2.0-flash).
    - Thiết kế prompt đầu vào và schema Pydantic đầu ra
      (ví dụ: sentiment, các khía cạnh: sạch sẽ/vị trí/chủ nhà/giá...).
    - Xử lý lỗi parse: thử lại, bỏ qua review lỗi và log lại.
    - Ước tính/đo chi phí thực tế; dừng nếu vượt max_cost_usd.
"""

from __future__ import annotations

import logging
import os
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

ENV_KEY = "GEMINI_API_KEY"


class Sentiment(str, Enum):
    """Enum sentiment của review (chuẩn hoá nhãn 3 lớp)."""

    POS = "pos"
    NEG = "neg"
    NEUTRAL = "neutral"


class ReviewAnalysis(BaseModel):
    """Schema Pydantic cho kết quả phân tích một review.

    Các trường dùng Field(...) kèm mô tả để LLM hiểu rõ yêu cầu
    (structured output) và dễ validate kết quả trả về.
    """

    review_id: str = Field(..., description="ID của review (đọc bằng dtype=str)")
    sentiment: Sentiment = Field(..., description="pos / neg / neutral")
    aspects: list[str] = Field(
        default_factory=list,
        description="Các khía cạnh được nhắc tới: cleanliness, location, host, value, ...",
    )
    summary: str = Field("", description="Tóm tắt ngắn nội dung review")

    # TODO (member phụ trách LLM): bổ sung trường khác nếu cần (ngôn ngữ,
    # mức độ nghiêm trọng của vấn đề...)


def load_api_key() -> str:
    """Đọc GEMINI_API_KEY từ biến môi trường (đã nạp từ .env).

    Returns:
        Chuỗi API key.

    Raises:
        RuntimeError: Nếu không tìm thấy key.

    TODO: Nạp .env bằng python-dotenv (load_dotenv()) trước khi đọc os.environ.
    """
    key = os.environ.get(ENV_KEY, "")
    if not key:
        raise RuntimeError(
            f"Không tìm thấy {ENV_KEY}. Hãy copy .env.example thành .env và điền key."
        )
    return key


def analyze_reviews(reviews: Any, config: dict[str, Any]) -> Any:
    """Phân tích một danh sách review bằng Gemini (structured output).

    Args:
        reviews: DataFrame/Series review cần phân tích.
        config: Dict cấu hình (dùng llm.model, llm.batch_size...).

    Returns:
        Kết quả structured (list các đối tượng đã validate bằng Pydantic).

    TODO (member phụ trách LLM): gọi google-generativeai với response_mime_type
          là JSON + schema; parse bằng Pydantic; xử lý batch và retry.
    """
    raise NotImplementedError("TODO: analyze_reviews() chưa được triển khai.")


def run(config: dict[str, Any], skip_llm: bool = False) -> Any:
    """Chạy bước phân tích LLM (có cache).

    Args:
        config: Dict cấu hình đã qua load_config().
        skip_llm: Nếu True thì chỉ đọc cache, không gọi API.

    Returns:
        DataFrame kết quả (từ cache hoặc từ API).

    TODO (member phụ trách LLM):
        - Nếu cache (llm.cache_file) tồn tại và đủ số lượng -> trả về cache.
        - Nếu skip_llm=True và không có cache -> trả về None và log cảnh báo.
        - Chọn mẫu review theo seed của config; ghi kết quả + chi phí.
    """
    logger.info("Bước LLM — TODO: triển khai đầy đủ (skip_llm=%s).", skip_llm)
    raise NotImplementedError("TODO: llm.run() chưa được triển khai.")
