"""Kiểm tra chất lượng dữ liệu (QA) rule-based.

Module này chịu MỘT trách nhiệm duy nhất (SRP): chạy BỘ QUY TẮC QA trên dữ liệu
gốc đầy đủ, mỗi luật nhận dữ liệu và trả về một QAResult:
(city, luật, bảng, snapshot, pass/fail, số vi phạm, mô tả). Kết quả tổng hợp
ghi ra ``reports/qa_report.csv``. KPI CHỈ được tính trên dữ liệu đã qua QA.

QUAN TRỌNG (phạm vi dữ liệu): bước ``filter`` (src/filter.py) CHỈ phục vụ
module LLM — giữ đúng phần dữ liệu được phân công để giới hạn chi phí gọi LLM.
Mọi bước còn lại (QA, KPI, baseline, evaluate, viz) đều chạy trên TOÀN BỘ dữ
liệu gốc (``data/raw``), KHÔNG lọc theo phân công. Vì vậy module QA NÀY không
dùng danh sách ID phân công, mà đọc và kiểm toàn bộ dữ liệu nguyên bản của
main city và control city.

Nguyên tắc quan trọng (flag-not-delete): các luật QA chỉ ĐÁNH DẤU (flag) các
dòng/giá trị lỗi trong qa_report.csv — KHÔNG BAO GIỜ tự động XÓA dữ liệu; mọi
quyết định loại bỏ phải do nhóm xem xét và ghi rõ lý do.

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

import pandas as pd

# Lọc theo phân công (SRP) được tách sang module riêng src/filter.py.
try:
    from . import filter as filter_mod
    from .filter import Assignment, filter_frame, norm_id
except ImportError:  # chạy file đơn lẻ / không phải package
    import filter as filter_mod  # type: ignore
    from filter import Assignment, filter_frame, norm_id  # type: ignore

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
# LỌC THEO PHÂN CÔNG — uỷ quyền cho module chuyên trách src/filter.py (SRP)
# ----------------------------------------------------------------------
# Toàn bộ logic đọc danh sách ID phân công và lọc dữ liệu nằm ở src/filter.py.
# Ở đây chỉ giữ bí danh tương thích ngược để QA vẫn dùng được như trước.
Assignment = Assignment              # tái xuất (re-export) từ src/filter.py
_norm_id = norm_id                   # chuẩn hoá id (dùng nội bộ khi đọc chunk)
_load_assignment_workbook = filter_mod._load_assignment_workbook
_load_assignment_csv = filter_mod._load_assignment_csv
load_assignment = filter_mod.load_assignment
_filter_assigned = filter_frame      # lọc DataFrame theo bảng + phân công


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


def check_calendar_unique_listing_date(
    path: Path,
    snapshot: str,
    table: str,
    chunk_size: int = _CALENDAR_CHUNK,
    listing_ids: set[str] | None = None,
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
        listing_ids: Nếu khác None, chỉ kiểm các dòng có ``listing_id`` thuộc
            tập này (tức phần ĐƯỢC PHÂN CÔNG của nhóm) — bỏ qua hàng triệu dòng
            của các listing không thuộc nhóm.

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
        if listing_ids is not None:
            chunk = chunk[chunk["listing_id"].map(_norm_id).isin(listing_ids)]
            if chunk.empty:
                continue
        keys = chunk["listing_id"].fillna("") + "|" + chunk["date"].fillna("")
        n_rows += len(keys)
        for k in keys:
            if k in seen:
                n_dup += 1
                if len(examples) < 5:
                    examples.append(k)
            else:
                seen.add(k)

    scope = "" if listing_ids is None else f" (chỉ {len(listing_ids)} listing phân công)"
    return QAResult(
        "calendar_unique_listing_date", table, snapshot, n_dup == 0, n_dup,
        f"Tổng {n_rows} dòng{scope}, {len(seen)} cặp (listing_id,date) duy nhất, "
        f"trùng={n_dup} (vd: {examples})",
    )


# ----------------------------------------------------------------------
# Đọc dữ liệu phục vụ QA (TOÀN BỘ dữ liệu gốc, không lọc theo phân công)
# ----------------------------------------------------------------------
def _load(
    path: Path, table: str, assign: Assignment | None = None
) -> tuple[pd.DataFrame | None, list[str], int]:
    """Đọc header và dữ liệu cần thiết để QA trên TOÀN BỘ dữ liệu gốc.

    KHÔNG lọc theo phân công: bước ``filter`` chỉ dành cho LLM, còn QA phải
    kiểm toàn bộ dữ liệu của thành phố. Tham số ``assign`` giữ để tương thích
    với lời gọi cũ nhưng ở đây luôn bỏ qua (không dùng).

    Args:
        path: Đường dẫn file bảng.
        table: Tên bảng.
        assign: Để tương thích; không được dùng để lọc (QA chạy toàn bộ).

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
    name: str, snapshot: str, table: str, raw_dir: Path, processed_dir: Path
) -> Path:
    """Chọn nguồn đọc cho một bảng: luôn đọc dữ liệu GỐC đầy đủ trong ``raw/``.

    QA chạy trên TOÀN BỘ dữ liệu gốc (không phải bản đã lọc theo phân công —
    bản lọc đó chỉ phục vụ bước LLM). Tham số ``processed_dir`` giữ để tương
    thích nhưng không dùng trong kiến trúc này.
    """
    return raw_dir / name / snapshot / table


def run(config: dict[str, Any]) -> None:
    """Chạy toàn bộ các luật QA trên TOÀN BỘ dữ liệu gốc → reports/qa_report.csv.

    Trình tự:
        1. Với mỗi snapshot/bảng của main + control city: đọc TOÀN BỘ dữ liệu
           gốc trong ``data/raw`` (KHÔNG lọc theo phân công — ``filter`` chỉ
           dành cho LLM) rồi chạy các luật QA.
        2. Ghi tổng hợp mọi QAResult ra ``reports/qa_report.csv``.

    Args:
        config: Dict cấu hình đã qua load_config().
    """
    qa_cfg = config.get("qa") or {}
    rules = set(qa_cfg.get("rules") or ALL_RULES)
    drop_thr = qa_cfg.get("row_drop_threshold", 0.3)
    price_factor = qa_cfg.get("price_factor", 10.0)

    raw_dir = Path(config["paths"]["raw_dir"])
    processed_dir = Path(config["paths"].get("processed_dir", "data/processed"))
    out_path = Path(config["paths"]["reports_dir"]) / "qa_report.csv"

    results: list[QAResult] = []

    for role in ("main", "control"):
        city = config["city"][role]
        name = city["name"]
        tables = city.get("tables", config["download"]["tables"])
        prev_rows: dict[str, int] = {}  # table -> số dòng snapshot trước

        for snapshot in sorted(city["snapshots"]):  # chuỗi ISO nên sort = theo thời gian
            for table in tables:
                path = _input_path(name, snapshot, table, raw_dir, processed_dir)
                rs: list[QAResult] = []
                # QA chạy TOÀN BỘ dữ liệu của cả main lẫn control city;
                # không lọc theo phân công (filter chỉ dành cho bước LLM).
                tbl_assign = None

                try:
                    df, header, n_rows = _load(path, table, tbl_assign)
                except Exception as exc:  # file thiếu/hỏng -> ghi lại, không sập pipeline
                    logger.warning("Không đọc được %s: %s", path, exc)
                    rs.append(QAResult("file_readable", table, snapshot, False, 1, str(exc)))
                    results += [dataclasses.replace(r, city=name) for r in rs]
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
                    if "duplicate_reviews" in rules and "id" in df:
                        rs.append(check_duplicate_reviews(df, snapshot, table))
                elif table.startswith("calendar"):
                    # calendar đọc theo chunk (df=None) -> kiểm riêng, không nạp cả bảng vào RAM.
                    # QA chạy trên TOÀN BỘ dữ liệu nên không lọc theo listing phân công.
                    if "calendar_unique_listing_date" in rules:
                        rs.append(check_calendar_unique_listing_date(
                            path, snapshot, table, listing_ids=None))

                results += [dataclasses.replace(r, city=name) for r in rs]
                logger.info("QA %s/%s/%s: %d luật", name, snapshot, table, len(rs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r.to_row() for r in results]).to_csv(
        out_path, index=False, encoding="utf-8")
    n_fail = sum(not r.passed for r in results)
    logger.info("QA xong: %d luật, %d không đạt -> %s", len(results), n_fail, out_path)
