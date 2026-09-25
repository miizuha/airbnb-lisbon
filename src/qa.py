"""Kiểm tra chất lượng dữ liệu (QA) theo các luật rule-based.

Mỗi luật QA nhận dữ liệu đã tải về (data/raw/) và trả về kết quả:
    (luật, bảng, snapshot, pass/fail, số dòng vi phạm, mô tả).

Kết quả tổng hợp được ghi ra reports/qa_report.csv.
KPI CHỈ được tính trên dữ liệu đã qua QA.

Nguyên tắc quan trọng (flag-not-delete): chỉ ĐÁNH DẤU (flag) các dòng/giá trị
lỗi trong qa_report.csv — KHÔNG BAO GIỜ tự động XÓA dữ liệu; mọi quyết định
loại bỏ phải do nhóm xem xét và ghi rõ lý do.

TODO (member phụ trách QA): triển khai đầy đủ các luật đã liệt kê trong config:
    - row_count      : số dòng > 0; so sánh giữa các snapshot để phát hiện sụt giảm bất thường
    - id_uniqueness  : id trong listings không trùng; review_id không trùng
    - price_range    : price > 0, không quá ngưỡng bất thường (ví dụ > 99th percentile x 10)
    - missing_columns: các cột bắt buộc (id, price, neighbourhood_cleansed, ...) phải tồn tại
    - duplicate_reviews
Lưu ý quan trọng (sai phổ biến): dùng cột `neighbourhood_cleansed` thay vì `neighbourhood`;
đọc id bằng dtype=str để tránh pandas làm tròn số nguyên lớn.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class QAResult:
    """Kết quả của một luật QA áp lên một bảng của một snapshot.

    Attributes:
        rule: Tên luật (ví dụ "id_uniqueness").
        table: Tên bảng (ví dụ "listings.csv.gz").
        snapshot: Mốc snapshot "YYYY-MM".
        passed: True nếu luật đạt.
        n_violations: Số dòng/bản ghi vi phạm.
        details: Mô tả chi tiết (tuỳ chọn).
    """

    rule: str
    table: str
    snapshot: str
    passed: bool
    n_violations: int
    details: str = ""

    def to_row(self) -> dict[str, Any]:
        """Chuyển kết quả thành một dòng dict để ghi vào qa_report.csv."""
        return {
            "rule": self.rule,
            "table": self.table,
            "snapshot": self.snapshot,
            "passed": self.passed,
            "n_violations": self.n_violations,
            "details": self.details,
        }


def check_row_count(n_rows: int, snapshot: str, table: str) -> QAResult:
    """Luật QA: bảng phải có ít nhất 1 dòng dữ liệu.

    Args:
        n_rows: Số dòng đọc được của bảng.
        snapshot: Mốc snapshot đang kiểm tra.
        table: Tên bảng.

    Returns:
        QAResult của luật row_count.

    TODO: Mở rộng để so sánh với snapshot liền trước — nếu giảm quá ngưỡng
          (ví dụ >30%) thì cảnh báo.
    """
    passed = n_rows > 0
    return QAResult(
        rule="row_count",
        table=table,
        snapshot=snapshot,
        passed=passed,
        n_violations=0 if passed else 1,
        details=f"Số dòng: {n_rows}",
    )


def check_id_uniqueness(ids: list[str] | Any, snapshot: str, table: str) -> QAResult:
    """Luật QA: cột id (hoặc review_id) không được trùng.

    Args:
        ids: Series/danh sách các giá trị id (nên đọc bằng dtype=str).
        snapshot: Mốc snapshot đang kiểm tra.
        table: Tên bảng.

    Returns:
        QAResult của luật id_uniqueness.

    TODO (member phụ trách QA): triển khai bằng pandas
          (df["id"].duplicated().sum()).
    """
    raise NotImplementedError("TODO: check_id_uniqueness() chưa được triển khai.")


def run(config: dict[str, Any]) -> None:
    """Chạy toàn bộ các luật QA và ghi reports/qa_report.csv.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách QA): duyệt từng snapshot + bảng trong data/raw/,
          áp các luật trong config["qa"]["rules"], gom QAResult và ghi CSV.
    """
    logger.info("Bước QA — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: qa.run() chưa được triển khai.")
