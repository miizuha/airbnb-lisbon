"""Kiểm tra chất lượng dữ liệu (QA) theo các luật rule-based.

Mỗi luật QA nhận dữ liệu đã tải về (data/raw/<city>/<snapshot>/) và trả về
một QAResult:
    (city, luật, bảng, snapshot, pass/fail, số dòng vi phạm, mô tả).

Kết quả tổng hợp được ghi ra reports/qa_report.csv.
KPI CHỈ được tính trên dữ liệu đã qua QA.

Nguyên tắc quan trọng (flag-not-delete): chỉ ĐÁNH DẤU (flag) các dòng/giá trị
lỗi trong qa_report.csv — KHÔNG BAO GIỜ tự động XÓA dữ liệu; mọi quyết định
loại bỏ phải do nhóm xem xét và ghi rõ lý do.

Các luật:
    - row_count         : số dòng > 0; giảm quá ngưỡng so với snapshot trước thì cảnh báo
    - id_uniqueness     : id trong listings / reviews không trùng, không rỗng
    - price_range       : price > 0, không quá ngưỡng (99th percentile x hệ số)
    - missing_columns   : các cột bắt buộc phải tồn tại
    - duplicate_reviews : review trùng id hoặc trùng nội dung

Lưu ý: dùng `neighbourhood_cleansed` thay vì `neighbourhood`; đọc id bằng
dtype=str để pandas không làm tròn số nguyên lớn.
"""

from __future__ import annotations

import dataclasses
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

try:  # dùng chung danh sách cột khoá với download.py
    from .download import _KEY_COLUMNS
except ImportError:  # chạy file đơn lẻ / không phải package
    _KEY_COLUMNS = {
        "listings.csv.gz": {"id", "neighbourhood_cleansed", "price"},
        "calendar.csv.gz": {"listing_id", "date", "available"},
        "reviews.csv.gz": {"listing_id", "id", "date", "comments"},
    }

logger = logging.getLogger(__name__)

ALL_RULES = (
    "row_count",
    "id_uniqueness",
    "price_range",
    "missing_columns",
    "duplicate_reviews",
)
_CALENDAR_CHUNK = 2_000_000  # số dòng mỗi lần đọc khi đếm dòng calendar


@dataclass
class QAResult:
    """Kết quả của một luật QA áp lên một bảng của một snapshot.

    Attributes:
        rule: Tên luật (ví dụ "id_uniqueness").
        table: Tên bảng (ví dụ "listings.csv.gz").
        snapshot: Mốc snapshot "YYYY-MM-DD".
        passed: True nếu luật đạt.
        n_violations: Số dòng/bản ghi vi phạm.
        details: Mô tả chi tiết (tuỳ chọn).
        city: Tên thành phố (được gán trong run()).
    """

    rule: str
    table: str
    snapshot: str
    passed: bool
    n_violations: int
    details: str = ""
    city: str = ""

    def to_row(self) -> dict[str, Any]:
        """Chuyển kết quả thành một dòng dict để ghi vào qa_report.csv."""
        return {
            "city": self.city,
            "rule": self.rule,
            "table": self.table,
            "snapshot": self.snapshot,
            "passed": self.passed,
            "n_violations": self.n_violations,
            "details": self.details,
        }


# ----------------------------------------------------------------------
# Các luật QA (hàm thuần: nhận dữ liệu đã đọc, trả về QAResult)
# ----------------------------------------------------------------------
def check_row_count(
    n_rows: int,
    snapshot: str,
    table: str,
    prev_n_rows: int | None = None,
    drop_threshold: float = 0.3,
) -> QAResult:
    """Luật QA: bảng phải có >= 1 dòng và không sụt giảm bất thường.

    Args:
        n_rows: Số dòng đọc được của bảng.
        snapshot: Mốc snapshot đang kiểm tra.
        table: Tên bảng.
        prev_n_rows: Số dòng của snapshot liền trước (None nếu không có).
        drop_threshold: Ngưỡng giảm tối đa cho phép (0.3 = 30%).

    Returns:
        QAResult của luật row_count.
    """
    passed = n_rows > 0
    details = f"Số dòng: {n_rows}"
    if prev_n_rows:  # None hoặc 0 thì bỏ qua so sánh
        drop = (prev_n_rows - n_rows) / prev_n_rows
        details += f"; snapshot trước: {prev_n_rows} (thay đổi {-drop:+.1%})"
        if drop > drop_threshold:
            passed = False
            details += f"; GIẢM quá ngưỡng {drop_threshold:.0%}"
    return QAResult("row_count", table, snapshot, passed, 0 if passed else 1, details)


def check_id_uniqueness(ids: list[str] | Any, snapshot: str, table: str) -> QAResult:
    """Luật QA: cột id không được trùng và không được rỗng.

    Args:
        ids: Series/danh sách các giá trị id (nên đọc bằng dtype=str).
        snapshot: Mốc snapshot đang kiểm tra.
        table: Tên bảng.

    Returns:
        QAResult của luật id_uniqueness.
    """
    s = pd.Series(ids)
    dup = s.duplicated()
    n_dup = int(dup.sum())
    n_null = int(s.isna().sum())
    total = n_dup + n_null
    return QAResult(
        "id_uniqueness", table, snapshot, total == 0, total,
        f"trùng={n_dup} (vd: {s[dup].head(5).tolist()}), rỗng={n_null}",
    )


def check_missing_columns(
    columns: Any, required: set[str], snapshot: str, table: str
) -> QAResult:
    """Luật QA: các cột bắt buộc phải tồn tại trong header của file gốc."""
    missing = sorted(set(required) - set(columns))
    return QAResult(
        "missing_columns", table, snapshot, not missing, len(missing),
        f"Thiếu cột: {missing}" if missing else "Đủ cột bắt buộc",
    )


def check_price_range(
    prices: Any, snapshot: str, table: str, factor: float = 10.0
) -> QAResult:
    """Luật QA: price > 0 và không vượt 99th percentile x factor.

    Chỉ đánh dấu, không xoá dòng nào.
    """
    p = pd.to_numeric(
        pd.Series(prices).astype(str).str.replace(r"[$,€\s]", "", regex=True),
        errors="coerce",
    )
    n_nan = int(p.isna().sum())
    n_nonpos = int((p <= 0).sum())  # NaN so sánh -> False nên không đếm trùng
    valid = p[p > 0]
    if valid.empty:
        return QAResult(
            "price_range", table, snapshot, False, len(p), "Không có giá hợp lệ nào"
        )
    cap = valid.quantile(0.99) * factor
    n_high = int((p > cap).sum())
    total = n_nan + n_nonpos + n_high
    return QAResult(
        "price_range", table, snapshot, total == 0, total,
        f"NaN={n_nan}, <=0={n_nonpos}, >{cap:,.0f}={n_high}",
    )


def check_duplicate_reviews(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    """Luật QA: review trùng id, hoặc trùng nội dung."""
    n_id = int(df["id"].duplicated().sum())
    content_cols = [
        c for c in ("listing_id", "reviewer_id", "date", "comments") if c in df.columns
    ]
    n_content = int(df.duplicated(subset=content_cols).sum()) if content_cols else 0
    total = max(n_id, n_content)
    return QAResult(
        "duplicate_reviews", table, snapshot, total == 0, total,
        f"trùng id={n_id}, trùng nội dung({content_cols})={n_content}",
    )

def run(config: dict[str, Any]) -> None:
    """Chạy toàn bộ các luật QA và ghi reports/qa_report.csv.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách QA): duyệt từng snapshot + bảng trong data/raw/,
          áp các luật trong config["qa"]["rules"], gom QAResult và ghi CSV.
    """
    logger.info("Bước QA — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: qa.run() chưa được triển khai.")
