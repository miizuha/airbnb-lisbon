"""Kiểm tra chất lượng dữ liệu (QA) rule-based.

Module này chịu MỘT trách nhiệm duy nhất (SRP): chạy BỘ QUY TẮC QA trên dữ liệu
gốc đầy đủ, mỗi luật nhận dữ liệu và trả về một QAResult:
(city, luật, bảng, snapshot, pass/fail, số vi phạm, quyết định xử lý, mô tả).
Kết quả tổng hợp ghi ra ``reports/qa_report.csv``. KPI đọc quyết định trong
báo cáo để giữ hoặc loại các bản ghi tương ứng.

QUAN TRỌNG (phạm vi dữ liệu): module QA đọc và kiểm toàn bộ dữ liệu nguyên bản
(``data/raw``) của main city và control city. File review dành cho LLM/baseline
được chuẩn bị riêng trong ``data/assignments/``.

Nguyên tắc quan trọng: dữ liệu gốc không bị sửa. Các hàm ``mark_for_kpi`` và
``filter_for_kpi`` chỉ tạo bản sao phục vụ KPI; chúng đánh dấu/loại các dòng
theo cột ``decision`` trong báo cáo QA.

Các luật QA được nhóm theo bảng. Listings gồm kiểm tra khu vực, loại phòng,
minimum/maximum nights, sức chứa, phòng ngủ/giường, tọa độ, điểm đánh giá,
số review và thứ tự first/last review. Calendar gồm khóa listing, ngày,
available, giá nếu có, khoảng min/max nights, độ phủ ngày và khóa duy nhất.
Reviews gồm khóa listing, ngày, reviewer, nội dung, ngày tương lai và bản ghi trùng. Luật liên bảng kiểm tra listing_id trong calendar/reviews có tồn tại
trong listings cùng snapshot hay không.

Lưu ý: dùng `neighbourhood_cleansed` thay vì `neighbourhood`; đọc id bằng
dtype=str để pandas không làm tròn số nguyên lớn.
"""

from __future__ import annotations

import dataclasses
import logging
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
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

KEEP = "giữ"
EXCLUDE_FROM_KPI = "loại khỏi KPI"
VALID_DECISIONS = frozenset({KEEP, EXCLUDE_FROM_KPI})
# Sụt giảm số dòng là cảnh báo cấp snapshot, không xác định được dòng lỗi.
DEFAULT_DECISIONS = {"row_count": KEEP}

ALL_RULES = (
    # Quy tắc chung
    "row_count", "id_uniqueness", "price_range", "missing_columns",
    # listings
    "neighbourhood_not_blank", "room_type_valid", "minimum_nights_valid",
    "maximum_nights_valid", "nights_range_consistent", "accommodates_valid",
    "bedrooms_nonnegative", "beds_nonnegative", "latitude_valid",
    "longitude_valid", "review_scores_rating_valid", "number_of_reviews_valid",
    "review_dates_consistent",
    # calendar
    "calendar_listing_id_not_blank", "calendar_date_valid",
    "calendar_available_valid", "calendar_price_valid",
    "calendar_nights_consistent", "calendar_date_coverage",
    # reviews
    "review_listing_id_not_blank", "review_date_valid", "review_date_not_future",
    "reviewer_id_not_blank", "review_comments_completeness",
    # liên bảng
    "listing_reference_exists",
    "duplicate_reviews", "calendar_unique_listing_date",
)

DEFAULT_ROOM_TYPES = frozenset({
    "Entire home/apt", "Private room", "Shared room", "Hotel room",
})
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
        decision: Quyết định xử lý: ``giữ`` hoặc ``loại khỏi KPI``.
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
    decision: str = ""

    def __post_init__(self) -> None:
        """Mặc định lỗi bị loại khỏi KPI, nhưng không sửa dữ liệu gốc."""
        if not self.decision:
            self.decision = (
                KEEP if self.passed else DEFAULT_DECISIONS.get(self.rule, EXCLUDE_FROM_KPI)
            )
        if self.decision not in VALID_DECISIONS:
            raise ValueError(
                f"Quyết định không hợp lệ: {self.decision!r}; "
                f"chỉ nhận {sorted(VALID_DECISIONS)}"
            )

    def to_row(self) -> dict[str, Any]:
        """Chuyển kết quả thành một dòng dict để ghi vào qa_report.csv."""
        return {
            "city": self.city,
            "rule": self.rule,
            "table": self.table,
            "snapshot": self.snapshot,
            "passed": self.passed,
            "n_violations": self.n_violations,
            "decision": self.decision,
            "details": self.details,
        }


def resolve_decision(
    result: QAResult,
    decisions: dict[str, str] | None = None,
) -> QAResult:
    """Áp dụng chính sách quyết định theo tên luật.

    ``decisions`` chỉ cần chứa các luật muốn ghi đè. Luật đạt luôn được giữ;
    luật lỗi mặc định bị loại khỏi KPI, riêng row_count chỉ cảnh báo và giữ.
    Hàm trả về bản sao ``QAResult``.
    """
    policy = {**DEFAULT_DECISIONS, **(decisions or {})}
    decision = KEEP if result.passed else policy.get(result.rule, EXCLUDE_FROM_KPI)
    if decision not in VALID_DECISIONS:
        raise ValueError(
            f"Quyết định không hợp lệ cho luật {result.rule}: {decision!r}"
        )
    return dataclasses.replace(result, decision=decision)


def blank_violation_mask(values: pd.Series) -> pd.Series:
    """Đánh dấu giá trị rỗng, kể cả chuỗi chỉ có khoảng trắng."""
    normalized = values.astype("string").str.strip()
    return normalized.isna() | normalized.eq("").fillna(False)


def id_violation_mask(ids: pd.Series) -> pd.Series:
    """Đánh dấu ID trống và các lần xuất hiện trùng sau bản ghi đầu tiên."""
    normalized = ids.astype("string").str.strip()
    return blank_violation_mask(normalized) | normalized.duplicated()


def parse_price(prices: pd.Series) -> pd.Series:
    """Chuẩn hóa ký hiệu tiền tệ và dấu phân cách trong nguồn Inside Airbnb."""
    return pd.to_numeric(
        prices.astype("string").str.replace(r"[$,€\s]", "", regex=True),
        errors="coerce",
    )


def price_violation_mask(prices: pd.Series, factor: float = 10.0) -> pd.Series:
    """Dùng cùng quy tắc giá cho kiểm tra QA và lọc đầu vào KPI."""
    if not np.isfinite(factor) or factor <= 0:
        raise ValueError("price_factor phải hữu hạn và > 0")
    numeric = parse_price(prices)
    valid = numeric.notna() & np.isfinite(numeric) & numeric.gt(0)
    cap = numeric[valid].quantile(0.99) * factor
    return (~valid | numeric.gt(cap)).fillna(True).astype(bool)


def duplicate_review_mask(df: pd.DataFrame) -> pd.Series:
    """Hợp các dòng trùng ID hoặc trùng nội dung, không đếm hai lần."""
    content_cols = [
        c for c in ("listing_id", "reviewer_id", "date", "comments") if c in df.columns
    ]
    # Thiếu nội dung thì không được suy ra review trùng chỉ từ listing/date.
    if "comments" not in df.columns:
        raise ValueError("Cần cột comments để kiểm tra duplicate_reviews")
    return id_violation_mask(df["id"]) | df.duplicated(subset=content_cols)


def calendar_duplicate_mask(df: pd.DataFrame) -> pd.Series:
    """Giữ lần đầu tiên của mỗi cặp (listing_id, date)."""
    return df.duplicated(subset=["listing_id", "date"])


def _rule_threshold(result: QAResult, default: str) -> float:
    """Lấy tỷ lệ ngưỡng từ details khi cần tái áp dụng quyết định."""
    match = re.search(r"ngưỡng=([0-9.]+)%", result.details)
    if match:
        return float(match.group(1)) / 100
    return float(default)


def _listing_rule_mask(df: pd.DataFrame, rule: str) -> pd.Series:
    column, minimum, maximum, integer, nullable = {
        "room_type_valid": ("room_type", None, None, False, False),
        "minimum_nights_valid": ("minimum_nights", 1, None, True, False),
        "maximum_nights_valid": ("maximum_nights", 1, None, True, False),
        "accommodates_valid": ("accommodates", 1, None, True, False),
        "bedrooms_nonnegative": ("bedrooms", 0, None, False, True),
        "beds_nonnegative": ("beds", 0, None, False, True),
        "latitude_valid": ("latitude", -90, 90, False, False),
        "longitude_valid": ("longitude", -180, 180, False, False),
        "review_scores_rating_valid": ("review_scores_rating", 0, 100, False, True),
        "number_of_reviews_valid": ("number_of_reviews", 0, None, True, False),
    }[rule]
    if column not in df.columns:
        return pd.Series(False, index=df.index)
    if rule == "room_type_valid":
        values = df[column].astype("string").str.strip()
        return blank_violation_mask(values) | ~values.isin(DEFAULT_ROOM_TYPES)
    values = pd.to_numeric(df[column], errors="coerce")
    nonblank = df[column].astype("string").str.strip().ne("").fillna(False)
    invalid = values.isna() & (nonblank | (not nullable))
    if minimum is not None:
        invalid |= values.notna() & values.lt(minimum)
    if maximum is not None:
        invalid |= values.notna() & values.gt(maximum)
    if integer:
        invalid |= values.notna() & values.mod(1).ne(0)
    return invalid


def _kpi_exclusion_mask(
    df: pd.DataFrame,
    results: list[QAResult],
    price_factor: float = 10.0,
    reference_ids: set[str] | None = None,
) -> pd.Series:
    """Tính mặt nạ loại dòng dựa trên kết quả QA của MỘT bảng.

    Truyền toàn bộ bảng của đúng city/snapshot đã được kiểm tra để ngưỡng
    percentile và thứ tự bản ghi trùng khớp với báo cáo. Các mặt nạ đều tính
    trên bảng ban đầu; một dòng bị nhiều luật loại vẫn chỉ bị loại một lần.
    Lỗi file/cột hoặc quyết định loại theo row_count áp dụng cho cả bảng.
    """
    contexts = {(r.city, r.snapshot, r.table) for r in results}
    if len(contexts) > 1:
        raise ValueError("Chỉ được xử lý một city/snapshot/table mỗi lần")
    if len({r.rule for r in results}) != len(results):
        raise ValueError("Báo cáo chứa luật QA trùng cho cùng một bảng")
    excluded = pd.Series(False, index=df.index)
    for result in results:
        if result.decision not in VALID_DECISIONS:
            raise ValueError(f"Quyết định không hợp lệ: {result.decision!r}")
        if result.passed or result.decision == KEEP:
            continue
        if result.rule in {"file_readable", "missing_columns", "row_count"}:
            excluded[:] = True
            break
        if result.rule == "id_uniqueness" and "id" in df.columns:
            mask = id_violation_mask(df["id"])
        elif result.rule == "price_range" and "price" in df.columns:
            mask = price_violation_mask(df["price"], price_factor)
        elif result.rule == "duplicate_reviews" and {"id", "comments"}.issubset(df.columns):
            mask = duplicate_review_mask(df)
        elif result.rule == "calendar_unique_listing_date" and {"listing_id", "date"}.issubset(df.columns):
            mask = calendar_duplicate_mask(df)
        elif result.rule in {
            "neighbourhood_not_blank", "review_listing_id_not_blank",
            "calendar_listing_id_not_blank", "reviewer_id_not_blank",
        }:
            column = {
                "neighbourhood_not_blank": "neighbourhood_cleansed",
                "review_listing_id_not_blank": "listing_id",
                "calendar_listing_id_not_blank": "listing_id",
                "reviewer_id_not_blank": "reviewer_id",
            }[result.rule]
            mask = blank_violation_mask(df[column]) if column in df.columns else pd.Series(False, index=df.index)
        elif result.rule in {
            "room_type_valid", "minimum_nights_valid", "maximum_nights_valid",
            "accommodates_valid", "bedrooms_nonnegative", "beds_nonnegative",
            "latitude_valid", "longitude_valid", "review_scores_rating_valid",
            "number_of_reviews_valid",
        }:
            mask = _listing_rule_mask(df, result.rule)
        elif result.rule in {
            "nights_range_consistent", "calendar_nights_consistent",
        } and {"minimum_nights", "maximum_nights"}.issubset(df.columns):
            minimum = pd.to_numeric(df["minimum_nights"], errors="coerce")
            maximum = pd.to_numeric(df["maximum_nights"], errors="coerce")
            mask = minimum.isna() | maximum.isna() | minimum.gt(maximum) | minimum.lt(1) | maximum.lt(1)
        elif result.rule in {"calendar_date_valid", "review_date_valid"} and "date" in df.columns:
            parsed = pd.to_datetime(df["date"], errors="coerce")
            mask = blank_violation_mask(df["date"]) | parsed.isna()
        elif result.rule == "review_date_not_future" and "date" in df.columns:
            parsed = pd.to_datetime(df["date"], errors="coerce")
            mask = parsed.notna() & parsed.gt(pd.Timestamp(result.snapshot))
        elif result.rule == "calendar_available_valid" and "available" in df.columns:
            values = df["available"].astype("string").str.strip().str.lower()
            mask = blank_violation_mask(values) | ~values.isin({"t", "f", "true", "false"})
        elif result.rule == "calendar_price_valid" and "price" in df.columns:
            values = parse_price(df["price"])
            mask = values.isna() | values.lt(0)
        elif result.rule == "review_dates_consistent" and {"first_review", "last_review"}.issubset(df.columns):
            first = pd.to_datetime(df["first_review"], errors="coerce")
            last = pd.to_datetime(df["last_review"], errors="coerce")
            mask = first.notna() & last.notna() & first.gt(last)
        elif result.rule == "review_comments_completeness" and "comments" in df.columns:
            missing = blank_violation_mask(df["comments"])
            threshold = _rule_threshold(result, "0.10")
            mask = pd.Series(False, index=df.index) if missing.mean() <= threshold else missing
        elif result.rule == "calendar_date_coverage" and {"listing_id", "date"}.issubset(df.columns):
            dates = pd.to_datetime(df["date"], errors="coerce")
            valid_rows = df["listing_id"].notna() & dates.notna()
            counts = df.loc[valid_rows].assign(_date=dates.loc[valid_rows]).groupby("listing_id")["_date"].nunique()
            threshold_match = re.search(r"thiếu (\d+) ngày", result.details)
            minimum_days = int(threshold_match.group(1)) if threshold_match else 365
            incomplete_ids = set(counts[counts.lt(minimum_days)].index.astype(str))
            mask = df["listing_id"].astype("string").isin(incomplete_ids)
        elif result.rule == "listing_reference_exists" and "listing_id" in df.columns:
            valid_ids = reference_ids or set()
            mask = ~df["listing_id"].astype("string").isin(valid_ids) if valid_ids else pd.Series(False, index=df.index)
        else:
            # Luật đã được ghi là bỏ qua vì thiếu cột. Không loại dòng.
            mask = pd.Series(False, index=df.index)
        excluded |= mask
    return excluded


def mark_for_kpi(
    df: pd.DataFrame,
    results: list[QAResult],
    price_factor: float = 10.0,
    reference_ids: set[str] | None = None,
) -> pd.DataFrame:
    """Trả về bản sao có cột decision cho từng dòng; không sửa đầu vào."""
    excluded = _kpi_exclusion_mask(df, results, price_factor, reference_ids)
    marked = df.copy()
    # Categorical giúp cột quyết định không chiếm quá nhiều RAM với calendar.
    marked["decision"] = pd.Categorical.from_codes(
        excluded.to_numpy(dtype=np.int8), categories=[KEEP, EXCLUDE_FROM_KPI]
    )
    return marked


def filter_for_kpi(
    df: pd.DataFrame,
    results: list[QAResult],
    price_factor: float = 10.0,
    reference_ids: set[str] | None = None,
) -> pd.DataFrame:
    """Trả về bản sao các dòng được giữ, bảo toàn cột và dữ liệu gốc."""
    excluded = _kpi_exclusion_mask(df, results, price_factor, reference_ids)
    return df.loc[~excluded].copy()


def load_kpi_decisions(
    report_path: Path,
    city: str,
    snapshot: str,
    table: str,
) -> list[QAResult]:
    """Đọc quyết định cho một bảng; báo cáo cũ/thiếu cần chạy lại QA."""
    report = pd.read_csv(report_path, dtype=str, keep_default_na=False)
    required = set(QAResult("", "", "", True, 0).to_row())
    if not required.issubset(report.columns):
        raise ValueError("Báo cáo QA thiếu cột, cần chạy lại qa.run(config)")
    selected = report.loc[
        report["city"].eq(city) & report["snapshot"].eq(snapshot) & report["table"].eq(table)
    ]
    if selected.empty:
        raise ValueError(f"Chưa có QA cho {city}/{snapshot}/{table}; hãy chạy lại QA")
    results = []
    for row in selected.to_dict("records"):
        if row["passed"].lower() not in {"true", "false"}:
            raise ValueError(f"passed không hợp lệ: {row['passed']!r}")
        row["passed"] = row["passed"].lower() == "true"
        row["n_violations"] = int(row["n_violations"])
        results.append(QAResult(**{key: row[key] for key in required}))
    return results


def load_for_kpi(
    path: Path,
    results: list[QAResult],
    columns: list[str],
    price_factor: float = 10.0,
    reference_ids: set[str] | None = None,
) -> pd.DataFrame:
    """Đọc và lọc một bảng raw; bảng bị loại trả về khung rỗng đúng cột.

    Không đọc lại file hỏng hoặc file thiếu cột đã được quyết định loại.
    Các cột phục vụ nhận diện review trùng phải được truyền trong columns.
    """
    if len({(r.city, r.snapshot, r.table) for r in results}) > 1:
        raise ValueError("Chỉ được xử lý một city/snapshot/table mỗi lần")
    if any(
        not r.passed and r.decision == EXCLUDE_FROM_KPI
        and r.rule in {"file_readable", "missing_columns", "row_count"}
        for r in results
    ):
        logger.warning("Loại cả bảng khỏi KPI theo quyết định QA: %s", path)
        return pd.DataFrame(columns=columns)
    df = read_kpi_input(path, columns)
    filtered = filter_for_kpi(df, results, price_factor, reference_ids)
    logger.info("QA → KPI %s: giữ %d/%d dòng", path, len(filtered), len(df))
    return filtered


def read_kpi_input(path: Path, columns: list[str]) -> pd.DataFrame:
    """Đọc các cột cần tính, bảo toàn ID và để trống cột đầu vào bị thiếu."""
    dtype = {c: str for c in ("id", "listing_id", "host_id", "reviewer_id", "price")
             if c in columns}
    df = pd.read_csv(path, usecols=lambda col: col in columns, dtype=dtype)
    missing = set(columns) - set(df.columns)
    for col in missing:
        df[col] = pd.NA
    return df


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
    s = pd.Series(ids).astype("string").str.strip()
    dup = s.duplicated()
    n_dup = int(dup.sum())
    n_null = int((s.isna() | s.eq("").fillna(False)).sum())
    total = int(id_violation_mask(s).sum())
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
    p = parse_price(pd.Series(prices))
    n_nan = int((p.isna() | ~np.isfinite(p)).sum())
    n_nonpos = int((p <= 0).sum())  # NaN so sánh -> False nên không đếm trùng
    valid = p[(p > 0) & np.isfinite(p)]
    if valid.empty:
        return QAResult(
            "price_range", table, snapshot, False, len(p), "Không có giá hợp lệ nào"
        )
    cap = valid.quantile(0.99) * factor
    n_high = int((p > cap).sum())
    total = int(price_violation_mask(pd.Series(prices), factor).sum())
    return QAResult(
        "price_range", table, snapshot, total == 0, total,
        f"NaN={n_nan}, <=0={n_nonpos}, >{cap:,.0f}={n_high}",
    )



def _skipped_result(rule: str, table: str, snapshot: str, column: str) -> QAResult:
    """Kết quả rõ ràng khi nguồn không có cột tùy chọn của một luật."""
    return QAResult(rule, table, snapshot, True, 0, f"Bỏ qua: thiếu cột {column}")


def _series_or_skip(
    df: pd.DataFrame, column: str, rule: str, snapshot: str, table: str,
) -> tuple[pd.Series | None, QAResult | None]:
    if column not in df.columns:
        return None, _skipped_result(rule, table, snapshot, column)
    return df[column], None


def _check_numeric_column(
    df: pd.DataFrame,
    column: str,
    rule: str,
    snapshot: str,
    table: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
    integer: bool = False,
    nullable: bool = True,
) -> QAResult:
    series, skipped = _series_or_skip(df, column, rule, snapshot, table)
    if skipped:
        return skipped
    numeric = pd.to_numeric(series, errors="coerce")
    nonblank = series.astype("string").str.strip().ne("").fillna(False)
    invalid = numeric.isna() & (nonblank | (not nullable))
    if minimum is not None:
        invalid |= numeric.notna() & numeric.lt(minimum)
    if maximum is not None:
        invalid |= numeric.notna() & numeric.gt(maximum)
    if integer:
        invalid |= numeric.notna() & numeric.mod(1).ne(0)
    return QAResult(rule, table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"{column} vi phạm={int(invalid.sum())}")


def check_neighbourhood_not_blank(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "neighbourhood_cleansed", "neighbourhood_not_blank", snapshot, table)
    if skipped:
        return skipped
    invalid = series.isna() | series.astype("string").str.strip().eq("")
    return QAResult("neighbourhood_not_blank", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"rỗng={int(invalid.sum())}")


def check_room_type_valid(
    df: pd.DataFrame, snapshot: str, table: str,
    allowed: set[str] | None = None,
) -> QAResult:
    series, skipped = _series_or_skip(df, "room_type", "room_type_valid", snapshot, table)
    if skipped:
        return skipped
    accepted = set(allowed or DEFAULT_ROOM_TYPES)
    values = series.astype("string").str.strip()
    invalid = values.isna() | values.eq("") | ~values.isin(accepted)
    return QAResult("room_type_valid", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"giá trị hợp lệ={sorted(accepted)}, vi phạm={int(invalid.sum())}")


def check_minimum_nights_valid(df: pd.DataFrame, snapshot: str, table: str,
                               maximum: int | None = None) -> QAResult:
    return _check_numeric_column(df, "minimum_nights", "minimum_nights_valid", snapshot, table,
                                 minimum=1, maximum=maximum, integer=True, nullable=False)


def check_maximum_nights_valid(df: pd.DataFrame, snapshot: str, table: str,
                               maximum: int | None = None) -> QAResult:
    return _check_numeric_column(df, "maximum_nights", "maximum_nights_valid", snapshot, table,
                                 minimum=1, maximum=maximum, integer=True, nullable=False)


def check_nights_range_consistent(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    if not {"minimum_nights", "maximum_nights"}.issubset(df.columns):
        missing = sorted({"minimum_nights", "maximum_nights"} - set(df.columns))
        return _skipped_result("nights_range_consistent", table, snapshot, ", ".join(missing))
    minimum = pd.to_numeric(df["minimum_nights"], errors="coerce")
    maximum = pd.to_numeric(df["maximum_nights"], errors="coerce")
    invalid = minimum.notna() & maximum.notna() & minimum.gt(maximum)
    return QAResult("nights_range_consistent", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"minimum_nights > maximum_nights={int(invalid.sum())}")


def check_accommodates_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "accommodates", "accommodates_valid", snapshot, table,
                                 minimum=1, integer=True, nullable=False)


def check_bedrooms_nonnegative(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "bedrooms", "bedrooms_nonnegative", snapshot, table,
                                 minimum=0, integer=False, nullable=True)


def check_beds_nonnegative(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "beds", "beds_nonnegative", snapshot, table,
                                 minimum=0, integer=False, nullable=True)


def check_latitude_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "latitude", "latitude_valid", snapshot, table,
                                 minimum=-90, maximum=90, nullable=False)


def check_longitude_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "longitude", "longitude_valid", snapshot, table,
                                 minimum=-180, maximum=180, nullable=False)


def check_review_scores_rating_valid(df: pd.DataFrame, snapshot: str, table: str,
                                     maximum: float = 100) -> QAResult:
    return _check_numeric_column(df, "review_scores_rating", "review_scores_rating_valid",
                                 snapshot, table, minimum=0, maximum=maximum, nullable=True)


def check_number_of_reviews_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _check_numeric_column(df, "number_of_reviews", "number_of_reviews_valid",
                                 snapshot, table, minimum=0, integer=True, nullable=False)


def _date_parse_mask(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    text = series.astype("string").str.strip()
    parsed = pd.to_datetime(text, errors="coerce")
    invalid = text.notna() & text.ne("") & parsed.isna()
    return parsed, invalid


def check_review_dates_consistent(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    if not {"first_review", "last_review"}.issubset(df.columns):
        missing = sorted({"first_review", "last_review"} - set(df.columns))
        return _skipped_result("review_dates_consistent", table, snapshot, ", ".join(missing))
    first = pd.to_datetime(df["first_review"], errors="coerce")
    last = pd.to_datetime(df["last_review"], errors="coerce")
    invalid = first.notna() & last.notna() & first.gt(last)
    return QAResult("review_dates_consistent", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"first_review > last_review={int(invalid.sum())}")


def check_calendar_listing_id_not_blank(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "listing_id", "calendar_listing_id_not_blank", snapshot, table)
    if skipped:
        return skipped
    invalid = blank_violation_mask(series)
    return QAResult("calendar_listing_id_not_blank", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"rỗng={int(invalid.sum())}")


def check_calendar_date_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "date", "calendar_date_valid", snapshot, table)
    if skipped:
        return skipped
    parsed, invalid = _date_parse_mask(series)
    invalid |= series.isna() | series.astype("string").str.strip().eq("")
    return QAResult("calendar_date_valid", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"ngày không hợp lệ={int(invalid.sum())}")


def check_calendar_available_valid(df: pd.DataFrame, snapshot: str, table: str,
                                   allowed: set[str] | None = None) -> QAResult:
    series, skipped = _series_or_skip(df, "available", "calendar_available_valid", snapshot, table)
    if skipped:
        return skipped
    accepted = {str(v).strip().lower() for v in (allowed or {"t", "f", "true", "false"})}
    values = series.astype("string").str.strip().str.lower()
    invalid = values.isna() | values.eq("") | ~values.isin(accepted)
    return QAResult("calendar_available_valid", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"giá trị hợp lệ={sorted(accepted)}, vi phạm={int(invalid.sum())}")


def check_calendar_price_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "price", "calendar_price_valid", snapshot, table)
    if skipped:
        return skipped
    values = parse_price(series)
    nonblank = series.astype("string").str.strip().ne("").fillna(False)
    invalid = values.isna() & nonblank
    invalid |= values.notna() & values.lt(0)
    return QAResult("calendar_price_valid", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"price không hợp lệ={int(invalid.sum())}")


def check_calendar_nights_consistent(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    return _calendar_nights_result(df, snapshot, table)


def _calendar_nights_result(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    if not {"minimum_nights", "maximum_nights"}.issubset(df.columns):
        missing = sorted({"minimum_nights", "maximum_nights"} - set(df.columns))
        return _skipped_result("calendar_nights_consistent", table, snapshot, ", ".join(missing))
    minimum = pd.to_numeric(df["minimum_nights"], errors="coerce")
    maximum = pd.to_numeric(df["maximum_nights"], errors="coerce")
    invalid = (minimum.isna() | maximum.isna() | minimum.lt(1) | maximum.lt(1) | minimum.gt(maximum))
    return QAResult("calendar_nights_consistent", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"min/max không hợp lệ={int(invalid.sum())}")


def check_calendar_date_coverage(path: Path, snapshot: str, table: str,
                                 minimum_days: int = 365,
                                 chunk_size: int = _CALENDAR_CHUNK) -> QAResult:
    header = list(pd.read_csv(path, nrows=0).columns)
    if not {"listing_id", "date"}.issubset(header):
        missing = sorted({"listing_id", "date"} - set(header))
        return _skipped_result("calendar_date_coverage", table, snapshot, ", ".join(missing))
    seen: set[tuple[str, str]] = set()
    for chunk in pd.read_csv(path, usecols=["listing_id", "date"], dtype=str, chunksize=chunk_size):
        dates = pd.to_datetime(chunk["date"], errors="coerce")
        valid = chunk["listing_id"].notna() & dates.notna()
        seen.update(zip(chunk.loc[valid, "listing_id"], dates.loc[valid].dt.strftime("%Y-%m-%d")))
    counts: dict[str, int] = {}
    for listing_id, _ in seen:
        counts[listing_id] = counts.get(listing_id, 0) + 1
    invalid = sum(days < minimum_days for days in counts.values())
    return QAResult("calendar_date_coverage", table, snapshot, invalid == 0, invalid,
                    f"listing thiếu {minimum_days} ngày={invalid}/{len(counts)}")


def check_calendar_listing_reference_exists(
    path: Path, valid_listing_ids: set[str], snapshot: str, table: str,
    chunk_size: int = _CALENDAR_CHUNK,
) -> QAResult:
    header = list(pd.read_csv(path, nrows=0).columns)
    if "listing_id" not in header:
        return _skipped_result("listing_reference_exists", table, snapshot, "listing_id")
    invalid = 0
    examples: list[str] = []
    for chunk in pd.read_csv(path, usecols=["listing_id"], dtype=str, chunksize=chunk_size):
        values = chunk["listing_id"].astype("string").str.strip()
        bad = blank_violation_mask(values) | ~values.isin(valid_listing_ids)
        invalid += int(bad.sum())
        if len(examples) < 5:
            examples.extend(values[bad].head(5 - len(examples)).tolist())
    return QAResult("listing_reference_exists", table, snapshot, invalid == 0, invalid,
                    f"listing_id không có trong listings={invalid}, ví dụ={examples}")


def check_review_listing_id_not_blank(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "listing_id", "review_listing_id_not_blank", snapshot, table)
    if skipped:
        return skipped
    invalid = series.isna() | series.astype("string").str.strip().eq("")
    return QAResult("review_listing_id_not_blank", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"rỗng={int(invalid.sum())}")


def check_review_date_valid(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "date", "review_date_valid", snapshot, table)
    if skipped:
        return skipped
    parsed, invalid = _date_parse_mask(series)
    invalid |= series.isna() | series.astype("string").str.strip().eq("")
    return QAResult("review_date_valid", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"ngày không hợp lệ={int(invalid.sum())}")


def check_review_date_not_future(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "date", "review_date_not_future", snapshot, table)
    if skipped:
        return skipped
    parsed = pd.to_datetime(series, errors="coerce")
    invalid = parsed.notna() & parsed.gt(pd.Timestamp(snapshot))
    return QAResult("review_date_not_future", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"review sau snapshot={int(invalid.sum())}")


def check_reviewer_id_not_blank(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    series, skipped = _series_or_skip(df, "reviewer_id", "reviewer_id_not_blank", snapshot, table)
    if skipped:
        return skipped
    invalid = series.isna() | series.astype("string").str.strip().eq("")
    return QAResult("reviewer_id_not_blank", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"rỗng={int(invalid.sum())}")


def check_review_comments_completeness(df: pd.DataFrame, snapshot: str, table: str,
                                       max_missing_rate: float = 0.10) -> QAResult:
    series, skipped = _series_or_skip(df, "comments", "review_comments_completeness", snapshot, table)
    if skipped:
        return skipped
    missing = series.isna() | series.astype("string").str.strip().eq("")
    rate = float(missing.mean()) if len(series) else 0.0
    passed = rate <= max_missing_rate
    return QAResult("review_comments_completeness", table, snapshot, passed, int(missing.sum()),
                    f"rỗng={int(missing.sum())}/{len(series)} ({rate:.2%}), ngưỡng={max_missing_rate:.2%}")


def check_listing_reference_exists(ids: pd.Series, valid_listing_ids: set[str],
                                   snapshot: str, table: str) -> QAResult:
    values = ids.astype("string").str.strip()
    invalid = values.isna() | values.eq("") | ~values.isin(valid_listing_ids)
    return QAResult("listing_reference_exists", table, snapshot, not bool(invalid.any()), int(invalid.sum()),
                    f"listing_id không có trong listings={int(invalid.sum())}")


def check_duplicate_reviews(df: pd.DataFrame, snapshot: str, table: str) -> QAResult:
    """Luật QA: review trùng id, hoặc trùng nội dung."""
    n_id = int(df["id"].duplicated().sum())
    content_cols = [
        c for c in ("listing_id", "reviewer_id", "date", "comments") if c in df.columns
    ]
    n_content = int(df.duplicated(subset=content_cols).sum()) if content_cols else 0
    total = int(duplicate_review_mask(df).sum())
    return QAResult(
        "duplicate_reviews", table, snapshot, total == 0, total,
        f"trùng id={n_id}, trùng nội dung({content_cols})={n_content}",
    )


def check_calendar_unique_listing_date(
    path: Path,
    snapshot: str,
    table: str,
    chunk_size: int = _CALENDAR_CHUNK,
) -> QAResult:
    """Luật QA: cặp (listing_id, date) trong calendar phải duy nhất.

    Calendar là lịch trống theo ngày của TỪNG listing: mỗi listing phải có
    đúng một dòng cho mỗi ngày. Vì calendar rất nặng (hàng triệu dòng), luật
    này đọc theo chunk và tích luỹ các khoá đã gặp để tránh nạp cả bảng vào RAM.

    Chỉ ĐÁNH DẤU (flag) khi phát hiện trùng; KHÔNG xoá dòng nào.

    Args:
        path: Đường dẫn tới calendar.csv.gz.
        snapshot: Mốc snapshot đang kiểm tra.
        table: Tên bảng.
        chunk_size: Số dòng mỗi lần đọc.

    Returns:
        QAResult của luật calendar_unique_listing_date.
    """
    header = list(pd.read_csv(path, nrows=0).columns)
    key_cols = [c for c in ("listing_id", "date") if c in header]
    if len(key_cols) < 2:
        return QAResult(
            "calendar_unique_listing_date", table, snapshot, False, 0,
            f"Thiếu cột khoá để kiểm: cần (listing_id, date), có {list(header)}",
        )

    seen: set[str] = set()   # các khoá "listing_id|date" đã gặp
    n_dup = 0
    n_rows = 0
    examples: list[str] = []
    for chunk in pd.read_csv(path, usecols=key_cols, dtype=str, chunksize=chunk_size):
        keys = chunk["listing_id"].fillna("") + "|" + chunk["date"].fillna("")
        n_rows += len(keys)
        for k in keys:
            if k in seen:
                n_dup += 1
                if len(examples) < 5:
                    examples.append(k)
            else:
                seen.add(k)

    return QAResult(
        "calendar_unique_listing_date", table, snapshot, n_dup == 0, n_dup,
        f"Tổng {n_rows} dòng, {len(seen)} cặp (listing_id,date) duy nhất, "
        f"trùng={n_dup} (vd: {examples})",
    )


# ----------------------------------------------------------------------
# Đọc dữ liệu phục vụ QA từ toàn bộ dữ liệu raw
# ----------------------------------------------------------------------
def _check_calendar_rules(
    path: Path,
    snapshot: str,
    table: str,
    rules: set[str],
    valid_listing_ids: set[str],
    minimum_days: int,
    chunk_size: int = _CALENDAR_CHUNK,
) -> list[QAResult]:
    """Kiểm tất cả luật calendar trong một lần đọc chunk."""
    header = list(pd.read_csv(path, nrows=0).columns)
    specs = {
        "calendar_listing_id_not_blank": (check_calendar_listing_id_not_blank, ["listing_id"]),
        "calendar_date_valid": (check_calendar_date_valid, ["date"]),
        "calendar_available_valid": (check_calendar_available_valid, ["available"]),
        "calendar_price_valid": (check_calendar_price_valid, ["price"]),
        "calendar_nights_consistent": (check_calendar_nights_consistent, ["minimum_nights", "maximum_nights"]),
    }
    active: dict[str, tuple[Any, list[str]]] = {
        name: spec for name, spec in specs.items() if name in rules and set(spec[1]).issubset(header)
    }
    skipped = {
        name: _skipped_result(name, table, snapshot, ", ".join(sorted(set(cols) - set(header))))
        for name, (_, cols) in specs.items()
        if name in rules and not set(cols).issubset(header)
    }
    violations = {name: 0 for name in active}
    if "calendar_unique_listing_date" in rules and {"listing_id", "date"}.issubset(header):
        violations["calendar_unique_listing_date"] = 0
    reference_violations = 0
    pair_db_path: str | None = None
    pair_db: sqlite3.Connection | None = None
    if ("calendar_unique_listing_date" in rules or "calendar_date_coverage" in rules) and {"listing_id", "date"}.issubset(header):
        handle = tempfile.NamedTemporaryFile(prefix="qa_calendar_", suffix=".sqlite3", delete=False)
        pair_db_path = handle.name
        handle.close()
        pair_db = sqlite3.connect(pair_db_path)
        pair_db.execute("PRAGMA journal_mode=OFF")
        pair_db.execute("PRAGMA synchronous=OFF")
        pair_db.execute("CREATE TABLE pairs (listing_id TEXT NOT NULL, date TEXT NOT NULL, PRIMARY KEY (listing_id, date)) WITHOUT ROWID")
    if not {"listing_id", "date"}.issubset(header):
        missing = ", ".join(sorted({"listing_id", "date"} - set(header)))
        results = list(skipped.values())
        for name in rules.intersection({"calendar_unique_listing_date", "calendar_date_coverage", "listing_reference_exists"}):
            results.append(_skipped_result(name, table, snapshot, missing))
        return results
    usecols = sorted({column for _, columns in active.values() for column in columns} | {"listing_id", "date"})
    for chunk in pd.read_csv(path, usecols=usecols, dtype=str, chunksize=chunk_size):
        dates = pd.to_datetime(chunk["date"], errors="coerce")
        valid = chunk["listing_id"].notna() & dates.notna()
        for name, (check, _) in active.items():
            violations[name] += check(chunk, snapshot, table).n_violations
        if pair_db is not None:
            keys = list(zip(
                chunk.loc[valid, "listing_id"].astype(str),
                dates.loc[valid].dt.strftime("%Y-%m-%d"),
            ))
            before = pair_db.total_changes
            pair_db.executemany("INSERT OR IGNORE INTO pairs(listing_id, date) VALUES (?, ?)", keys)
            pair_db.commit()
            inserted = pair_db.total_changes - before
            if "calendar_unique_listing_date" in rules:
                violations["calendar_unique_listing_date"] = violations.get("calendar_unique_listing_date", 0) + len(keys) - inserted
        if "listing_reference_exists" in rules:
            values = chunk["listing_id"].astype("string").str.strip()
            reference_violations += int((blank_violation_mask(values) | ~values.isin(valid_listing_ids)).sum())
    results = [
        QAResult(name, table, snapshot, count == 0, count, f"vi phạm={count}")
        for name, count in violations.items()
    ]
    results.extend(skipped.values())
    if "calendar_date_coverage" in rules and pair_db is not None:
        listing_count, incomplete = pair_db.execute(
            "SELECT COUNT(*), SUM(CASE WHEN n_days < ? THEN 1 ELSE 0 END) FROM (SELECT listing_id, COUNT(*) AS n_days FROM pairs GROUP BY listing_id)",
            (minimum_days,),
        ).fetchone()
        incomplete = int(incomplete or 0)
        listing_count = int(listing_count or 0)
        results.append(QAResult(
            "calendar_date_coverage", table, snapshot, incomplete == 0, incomplete,
            f"listing thiếu {minimum_days} ngày={incomplete}/{listing_count}",
        ))
    if pair_db is not None:
        pair_db.close()
        if pair_db_path:
            Path(pair_db_path).unlink(missing_ok=True)
    if "listing_reference_exists" in rules:
        results.append(QAResult(
            "listing_reference_exists", table, snapshot, reference_violations == 0,
            reference_violations, f"listing_id không có trong listings={reference_violations}",
        ))
    return results


def _check_calendar_chunks(
    path: Path, snapshot: str, table: str, rule_fn: Any, columns: list[str],
    chunk_size: int = _CALENDAR_CHUNK,
) -> QAResult:
    """Áp dụng một luật dạng DataFrame theo từng chunk của calendar."""
    header = list(pd.read_csv(path, nrows=0).columns)
    if not set(columns).issubset(header):
        missing = sorted(set(columns) - set(header))
        return _skipped_result(rule_fn.__name__.removeprefix("check_"), table, snapshot, ", ".join(missing))
    violations = 0
    for chunk in pd.read_csv(path, usecols=columns, dtype=str, chunksize=chunk_size):
        violations += rule_fn(chunk, snapshot, table).n_violations
    rule = rule_fn(pd.DataFrame(columns=columns), snapshot, table).rule
    return QAResult(rule, table, snapshot, violations == 0, violations, f"vi phạm={violations}")


def _load(path: Path, table: str) -> tuple[pd.DataFrame | None, list[str], int]:
    """Đọc header và dữ liệu cần thiết để QA trên TOÀN BỘ dữ liệu gốc.

    QA kiểm toàn bộ dữ liệu của thành phố.

    Args:
        path: Đường dẫn file bảng.
        table: Tên bảng.

    Returns:
        (df, header, n_rows). Với calendar (rất nặng) df là None; số dòng được
        đếm đầy đủ trên toàn bộ dữ liệu.
    """
    header = list(pd.read_csv(path, nrows=0).columns)

    if table.startswith("calendar"):
        use = [c for c in ("listing_id",) if c in header] or header[:1]
        n_rows = 0
        for chunk in pd.read_csv(path, usecols=use, dtype=str, chunksize=_CALENDAR_CHUNK):
            n_rows += len(chunk)
        return None, header, n_rows

    if table.startswith("listings"):
        want = [
            "id", "price", "neighbourhood_cleansed", "room_type",
            "minimum_nights", "maximum_nights", "accommodates", "bedrooms",
            "beds", "latitude", "longitude", "review_scores_rating",
            "number_of_reviews", "first_review", "last_review", "host_id",
            "estimated_revenue_l365d",
        ]
    else:  # reviews
        want = ["id", "listing_id", "reviewer_id", "date", "comments"]
    use = [c for c in want if c in header]
    # id, listing_id, reviewer_id, price đều đọc dạng chuỗi (tránh làm tròn id lớn)
    dtype = {c: str for c in ("id", "listing_id", "reviewer_id", "price") if c in use}
    df = pd.read_csv(path, usecols=use, dtype=dtype)
    return df, header, len(df)


# ----------------------------------------------------------------------
# Điều phối
# ----------------------------------------------------------------------
def _input_path(
    name: str, snapshot: str, table: str, raw_dir: Path
) -> Path:
    """Chọn đường dẫn tới bảng trong dữ liệu raw đầy đủ."""
    return raw_dir / name / snapshot / table


def run(config: dict[str, Any]) -> None:
    """Chạy toàn bộ các luật QA trên TOÀN BỘ dữ liệu gốc → reports/qa_report.csv.

    Trình tự:
        1. Với mỗi snapshot/bảng của main + control city: đọc TOÀN BỘ dữ liệu
           gốc trong ``data/raw`` rồi chạy các luật QA.
        2. Ghi tổng hợp mọi QAResult ra ``reports/qa_report.csv``.

    Args:
        config: Dict cấu hình đã qua load_config().
    """
    qa_cfg = config.get("qa") or {}
    rules = set(qa_cfg.get("rules") or ALL_RULES)
    drop_thr = qa_cfg.get("row_drop_threshold", 0.3)
    price_factor = qa_cfg.get("price_factor", 10.0)
    decisions = qa_cfg.get("decisions") or {}
    for rule, decision in decisions.items():
        if decision not in VALID_DECISIONS:
            raise ValueError(f"Quyết định không hợp lệ cho luật {rule}: {decision!r}")

    raw_dir = Path(config["paths"]["raw_dir"])
    out_path = Path(config["paths"]["reports_dir"]) / "qa_report.csv"

    results: list[QAResult] = []

    city = config["city"]["main"]
    name = city["name"]
    tables = city.get("tables", config["download"]["tables"])
    prev_rows: dict[str, int] = {}  # table -> số dòng snapshot trước

    for snapshot in sorted(city["snapshots"]):  # chuỗi ISO nên sort = theo thời gian
        listing_path = _input_path(name, snapshot, "listings.csv.gz", raw_dir)
        try:
            listing_ids = set(pd.read_csv(listing_path, usecols=["id"], dtype=str)["id"].dropna().astype(str).str.strip())
        except Exception:
            listing_ids = set()
        for table in tables:
            path = _input_path(name, snapshot, table, raw_dir)
            rs: list[QAResult] = []
            try:
                df, header, n_rows = _load(path, table)
            except Exception as exc:  # file thiếu/hỏng -> ghi lại, không sập pipeline
                logger.warning("Không đọc được %s: %s", path, exc)
                rs.append(QAResult("file_readable", table, snapshot, False, 1, str(exc)))
                results += [
                    dataclasses.replace(resolve_decision(r, decisions), city=name) for r in rs
                ]
                continue

            # --- BỘ QUY TẮC QA (trên TOÀN BỘ dữ liệu gốc) ---
            if "missing_columns" in rules:
                rs.append(check_missing_columns(
                    header, _KEY_COLUMNS.get(table, set()), snapshot, table))
            if "row_count" in rules:
                rs.append(check_row_count(
                    n_rows, snapshot, table, prev_rows.get(table), drop_thr))
            prev_rows[table] = n_rows

            if df is not None and table.startswith("listings"):
                allowed_rooms = set(qa_cfg.get("allowed_room_types") or DEFAULT_ROOM_TYPES)
                listing_checks = {
                    "id_uniqueness": lambda: check_id_uniqueness(df["id"], snapshot, table),
                    "price_range": lambda: check_price_range(df["price"], snapshot, table, price_factor),
                    "neighbourhood_not_blank": lambda: check_neighbourhood_not_blank(df, snapshot, table),
                    "room_type_valid": lambda: check_room_type_valid(df, snapshot, table, allowed_rooms),
                    "minimum_nights_valid": lambda: check_minimum_nights_valid(df, snapshot, table, qa_cfg.get("minimum_nights_max", 365)),
                    "maximum_nights_valid": lambda: check_maximum_nights_valid(df, snapshot, table, qa_cfg.get("maximum_nights_max", 3650)),
                    "nights_range_consistent": lambda: check_nights_range_consistent(df, snapshot, table),
                    "accommodates_valid": lambda: check_accommodates_valid(df, snapshot, table),
                    "bedrooms_nonnegative": lambda: check_bedrooms_nonnegative(df, snapshot, table),
                    "beds_nonnegative": lambda: check_beds_nonnegative(df, snapshot, table),
                    "latitude_valid": lambda: check_latitude_valid(df, snapshot, table),
                    "longitude_valid": lambda: check_longitude_valid(df, snapshot, table),
                    "review_scores_rating_valid": lambda: check_review_scores_rating_valid(df, snapshot, table, qa_cfg.get("review_score_max", 100)),
                    "number_of_reviews_valid": lambda: check_number_of_reviews_valid(df, snapshot, table),
                    "review_dates_consistent": lambda: check_review_dates_consistent(df, snapshot, table),
                }
                for rule_name, check in listing_checks.items():
                    if rule_name in rules:
                        rs.append(check())
            elif df is not None and table.startswith("reviews"):
                review_checks = {
                    "id_uniqueness": lambda: check_id_uniqueness(df["id"], snapshot, table),
                    "duplicate_reviews": lambda: check_duplicate_reviews(df, snapshot, table),
                    "review_listing_id_not_blank": lambda: check_review_listing_id_not_blank(df, snapshot, table),
                    "review_date_valid": lambda: check_review_date_valid(df, snapshot, table),
                    "review_date_not_future": lambda: check_review_date_not_future(df, snapshot, table),
                    "reviewer_id_not_blank": lambda: check_reviewer_id_not_blank(df, snapshot, table),
                    "review_comments_completeness": lambda: check_review_comments_completeness(df, snapshot, table, qa_cfg.get("max_comment_missing_rate", 0.10)),
                }
                for rule_name, check in review_checks.items():
                    if rule_name in rules and (rule_name != "duplicate_reviews" or {"id", "comments"}.issubset(df.columns)):
                        rs.append(check())
                if "listing_reference_exists" in rules and "listing_id" in df.columns:
                    rs.append(check_listing_reference_exists(df["listing_id"], listing_ids, snapshot, table))
                elif "listing_reference_exists" in rules:
                    rs.append(_skipped_result("listing_reference_exists", table, snapshot, "listing_id"))
            elif table.startswith("calendar"):
                # Calendar lớn nên mọi luật được kiểm trong một lần đọc theo chunk.
                rs.extend(_check_calendar_rules(
                    path, snapshot, table, rules, listing_ids,
                    qa_cfg.get("calendar_min_days", 365),
                ))

            results += [
                dataclasses.replace(resolve_decision(r, decisions), city=name) for r in rs
            ]
            logger.info("QA %s/%s/%s: %d luật", name, snapshot, table, len(rs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r.to_row() for r in results]).to_csv(
        out_path, index=False, encoding="utf-8")
    n_fail = sum(not r.passed for r in results)
    logger.info("QA xong: %d luật, %d không đạt -> %s", len(results), n_fail, out_path)
