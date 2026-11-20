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

Các luật QA:
    - row_count                  : số dòng > 0; giảm quá ngưỡng so với snapshot trước thì cảnh báo
    - id_uniqueness              : id trong listings / reviews không trùng, không rỗng
    - price_range                : price > 0, không quá ngưỡng (99th percentile x hệ số)
    - missing_columns            : các cột bắt buộc phải tồn tại
    - duplicate_reviews          : review trùng id hoặc trùng nội dung
    - calendar_unique_listing_date : cặp (listing_id, date) trong calendar phải duy nhất

Lưu ý: dùng `neighbourhood_cleansed` thay vì `neighbourhood`; đọc id bằng
dtype=str để pandas không làm tròn số nguyên lớn.
"""

from __future__ import annotations

import dataclasses
import logging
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
    "row_count",
    "id_uniqueness",
    "price_range",
    "missing_columns",
    "duplicate_reviews",
    "calendar_unique_listing_date",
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


def id_violation_mask(ids: pd.Series) -> pd.Series:
    """Đánh dấu ID trống và các lần xuất hiện trùng sau bản ghi đầu tiên."""
    normalized = ids.astype("string").str.strip()
    return normalized.isna() | normalized.eq("").fillna(False) | normalized.duplicated()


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
    return df["id"].duplicated() | df.duplicated(subset=content_cols)


def calendar_duplicate_mask(df: pd.DataFrame) -> pd.Series:
    """Giữ lần đầu tiên của mỗi cặp (listing_id, date)."""
    return df.duplicated(subset=["listing_id", "date"])


def _kpi_exclusion_mask(
    df: pd.DataFrame,
    results: list[QAResult],
    price_factor: float = 10.0,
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
        if result.rule == "id_uniqueness":
            mask = id_violation_mask(df["id"])
        elif result.rule == "price_range":
            mask = price_violation_mask(df["price"], price_factor)
        elif result.rule == "duplicate_reviews":
            mask = duplicate_review_mask(df)
        elif result.rule == "calendar_unique_listing_date":
            mask = calendar_duplicate_mask(df)
        else:
            raise ValueError(f"Chưa có hàm xử lý luật {result.rule!r}")
        excluded |= mask
    return excluded


def mark_for_kpi(
    df: pd.DataFrame,
    results: list[QAResult],
    price_factor: float = 10.0,
) -> pd.DataFrame:
    """Trả về bản sao có cột decision cho từng dòng; không sửa đầu vào."""
    excluded = _kpi_exclusion_mask(df, results, price_factor)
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
) -> pd.DataFrame:
    """Trả về bản sao các dòng được giữ, bảo toàn cột và dữ liệu gốc."""
    excluded = _kpi_exclusion_mask(df, results, price_factor)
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
    filtered = filter_for_kpi(df, results, price_factor)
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
        want = ["id", "price", "neighbourhood_cleansed"]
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
                if "id_uniqueness" in rules and "id" in df:
                    rs.append(check_id_uniqueness(df["id"], snapshot, table))
                if "price_range" in rules and "price" in df:
                    rs.append(check_price_range(df["price"], snapshot, table, price_factor))
            elif df is not None and table.startswith("reviews"):
                if "id_uniqueness" in rules and "id" in df:
                    rs.append(check_id_uniqueness(df["id"], snapshot, table))
                if "duplicate_reviews" in rules and {"id", "comments"}.issubset(df.columns):
                    rs.append(check_duplicate_reviews(df, snapshot, table))
            elif table.startswith("calendar"):
                # calendar đọc theo chunk (df=None) -> kiểm riêng, không nạp cả bảng vào RAM.
                if "calendar_unique_listing_date" in rules:
                    rs.append(check_calendar_unique_listing_date(
                        path, snapshot, table))

            results += [
                dataclasses.replace(resolve_decision(r, decisions), city=name) for r in rs
            ]
            logger.info("QA %s/%s/%s: %d luật", name, snapshot, table, len(rs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r.to_row() for r in results]).to_csv(
        out_path, index=False, encoding="utf-8")
    n_fail = sum(not r.passed for r in results)
    logger.info("QA xong: %d luật, %d không đạt -> %s", len(results), n_fail, out_path)
