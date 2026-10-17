"""Làm sạch (clean) + kiểm tra chất lượng (QA) theo các luật rule-based.

Module này chịu TRÁCH NHIỆM KÉP (theo yêu cầu đề BTL):

    1. LÀM SẠCH DỮ LIỆU (data cleaning): chuẩn hoá kiểu dữ liệu và định dạng
       cột cho 3 bảng (listings / calendar / reviews) của dữ liệu ĐÃ LỌC theo
       phân công (``data/processed/<city>/<snapshot>/``), rồi ghi bản đã sạch
       trở lại ``data/processed/`` để các bước sau (KPI, LLM, baseline, viz)
       chỉ dùng dữ liệu sạch:
         - listings : parse ``price`` → float (bỏ ký hiệu $, €, dấu phẩy);
                      chuẩn hoá chuỗi rỗng → NA; ép ``id``/``listing_id`` về str.
         - calendar : parse ``date`` → datetime; ``available`` (t/f) → bool;
                      ``price``/``adjusted_price`` → float; ép id về str.
         - reviews  : parse ``date`` → datetime; chuẩn hoá ``comments``;
                      ép ``id``/``listing_id``/``reviewer_id`` về str.

    2. BỘ QUY TẮC QA (rule-based): mỗi luật nhận dữ liệu và trả về một
       QAResult: (city, luật, bảng, snapshot, pass/fail, số vi phạm, mô tả).
       Kết quả tổng hợp ghi ra ``reports/qa_report.csv``.
       KPI CHỈ được tính trên dữ liệu đã qua QA.

Nguyên tắc quan trọng (flag-not-delete): các luật QA chỉ ĐÁNH DẤU (flag) các
dòng/giá trị lỗi trong qa_report.csv — KHÔNG BAO GIỜ tự động XÓA dữ liệu; mọi
quyết định loại bỏ phải do nhóm xem xét và ghi rõ lý do. Bước làm sạch chỉ
CHUẨN HOÁ KIỂU ĐỊNH DẠNG (không thay đổi số dòng), không loại bỏ bản ghi.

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
    path: Path, snapshot: str, table: str, chunk_size: int = _CALENDAR_CHUNK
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
# LÀM SẠCH DỮ LIỆU (data cleaning)
# ----------------------------------------------------------------------
# Nguyên tắc: CHỈ chuẩn hoá kiểu dữ liệu / định dạng cột, KHÔNG đổi số dòng và
# KHÔNG tự động xoá bản ghi (mọi loại bỏ phải qua xem xét + ghi lý do).
# ----------------------------------------------------------------------
def clean_price_series(series: Any) -> Any:
    """Chuẩn hoá một cột giá tiền về dạng số thực (float).

    Ví dụ: ``"$1,234.00"`` → ``1234.0``; chuỗi rỗng / không parse được → ``NaN``.

    Args:
        series: Series/giá trị giá tiền dạng chuỗi (có thể chứa $, €, dấu phẩy).

    Returns:
        Series kiểu float64 (giá không hợp lệ → NaN). KHÔNG xoá dòng nào.
    """
    return pd.to_numeric(
        pd.Series(series).astype(str).str.replace(r"[$,€\s]", "", regex=True),
        errors="coerce",
    )


def _as_str_id(series: Any) -> Any:
    """Ép cột id về chuỗi, bỏ phần đuôi ``.0`` để không hỏng id số nguyên lớn."""
    s = pd.Series(series).astype("string").str.strip()
    return s.str.replace(r"\.0$", "", regex=True)


def clean_listings(df: pd.DataFrame) -> pd.DataFrame:
    """Làm sạch bảng listings (dữ liệu ĐÃ LỌC theo phân công).

    Việc làm sạch (không đổi số dòng):
        - ``id`` → chuỗi (str) để giữ đúng id số nguyên lớn.
        - ``price`` → float (bỏ $, €, dấu phẩy); chuỗi rỗng → NaN.
        - chuỗi rỗng/toàn khoảng trắng trong các cột object → NA.

    Args:
        df: DataFrame listings đã lọc.

    Returns:
        DataFrame listings đã làm sạch (copy).

    TODO (member phụ trách QA): bổ sung các bước làm sạch cần thiết khác
          (ví dụ chuẩn hoá ``neighbourhood_cleansed``, ép ``host_id`` về str).
    """
    out = df.copy()
    if "id" in out.columns:
        out["id"] = _as_str_id(out["id"])
    if "price" in out.columns:
        out["price"] = clean_price_series(out["price"])
    # chuỗi rỗng -> NA cho các cột object còn lại
    obj_cols = out.select_dtypes(include="object").columns
    out[obj_cols] = out[obj_cols].replace(r"^\s*$", pd.NA, regex=True)
    return out


def clean_calendar(df: pd.DataFrame) -> pd.DataFrame:
    """Làm sạch bảng calendar (dữ liệu ĐÃ LỌC theo phân công).

    Việc làm sạch (không đổi số dòng):
        - ``listing_id`` → chuỗi (str).
        - ``date`` → datetime (chuẩn ISO ``YYYY-MM-DD``).
        - ``available`` (``t``/``f``) → bool.
        - ``price`` / ``adjusted_price`` → float.

    Args:
        df: DataFrame calendar đã lọc.

    Returns:
        DataFrame calendar đã làm sạch (copy).
    """
    out = df.copy()
    if "listing_id" in out.columns:
        out["listing_id"] = _as_str_id(out["listing_id"])
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
    if "available" in out.columns:
        out["available"] = (
            out["available"].astype("string").str.lower().map({"t": True, "f": False})
        )
    for col in ("price", "adjusted_price"):
        if col in out.columns:
            out[col] = clean_price_series(out[col])
    return out


def clean_reviews(df: pd.DataFrame) -> pd.DataFrame:
    """Làm sạch bảng reviews (dữ liệu ĐÃ LỌC theo phân công).

    Việc làm sạch (không đổi số dòng):
        - ``id`` / ``listing_id`` / ``reviewer_id`` → chuỗi (str).
        - ``date`` → datetime.
        - ``comments`` → chuỗi (đã strip), chuỗi rỗng → NA.

    Args:
        df: DataFrame reviews đã lọc.

    Returns:
        DataFrame reviews đã làm sạch (copy).
    """
    out = df.copy()
    for col in ("id", "listing_id", "reviewer_id"):
        if col in out.columns:
            out[col] = _as_str_id(out[col])
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce")
    if "comments" in out.columns:
        out["comments"] = out["comments"].astype("string").str.strip()
        out["comments"] = out["comments"].replace(r"^\s*$", pd.NA, regex=True)
    return out


def _clean_table(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """Điều phối làm sạch theo loại bảng (listings / calendar / reviews)."""
    if table.startswith("listings"):
        return clean_listings(df)
    if table.startswith("calendar"):
        return clean_calendar(df)
    if table.startswith("reviews"):
        return clean_reviews(df)
    return df


def _read_full(path: Path, table: str) -> pd.DataFrame:
    """Đọc TOÀN BỘ một bảng để làm sạch (giữ mọi cột cần cho cleaning).

    Khác ``_load`` (chỉ đọc cột phục vụ QA), hàm này đọc các cột cần cho bước
    làm sạch. Với calendar (rất nặng) sẽ đọc theo chunk rồi nối lại.

    Args:
        path: Đường dẫn file bảng (csv.gz).
        table: Tên bảng (dùng để chọn cột cần đọc).

    Returns:
        DataFrame đầy đủ các cột cần cho việc làm sạch.
    """
    header = list(pd.read_csv(path, nrows=0).columns)

    if table.startswith("calendar"):
        want = ["listing_id", "date", "available", "price", "adjusted_price"]
    elif table.startswith("listings"):
        want = ["id", "price"]
    else:  # reviews
        want = ["id", "listing_id", "reviewer_id", "date", "comments"]
    use = [c for c in want if c in header] or header

    # các cột id/price đọc dạng chuỗi để tránh làm tròn id lớn
    dtype = {c: str for c in use if c in ("id", "listing_id", "reviewer_id", "price",
                                           "adjusted_price")}

    if table.startswith("calendar"):  # đọc theo chunk để tiết kiệm RAM
        parts = []
        for chunk in pd.read_csv(path, usecols=use, dtype=dtype,
                                 chunksize=_CALENDAR_CHUNK):
            parts.append(chunk)
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=use)

    return pd.read_csv(path, usecols=use, dtype=dtype)


def _load(path: Path, table: str) -> tuple[pd.DataFrame | None, list[str], int]:
    """Đọc header trước, rồi chỉ đọc các cột cần thiết.

    Returns:
        (df, header, n_rows). Với calendar (rất nặng) df là None; chỉ đếm dòng
        theo chunk để tiết kiệm RAM.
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
    """Chọn nguồn đọc cho một bảng: ưu tiên dữ liệu ĐÃ LỌC trong processed/.

    Bước ``filter`` ghi dữ liệu đã lọc vào ``processed/<city>/<snapshot>/``.
    Nếu có, QA/làm sạch đọc trên tập đã lọc (đúng phần phân công); nếu chưa có
    (ví dụ chạy riêng QA), quay về đọc dữ liệu gốc trong ``raw/``.
    """
    filtered = processed_dir / name / snapshot / table
    if filtered.is_file():
        return filtered
    return raw_dir / name / snapshot / table


def run(config: dict[str, Any]) -> None:
    """LÀM SẠCH dữ liệu rồi chạy toàn bộ các luật QA → reports/qa_report.csv.

    Trình tự:
        1. Với mỗi snapshot/bảng (ưu tiên dữ liệu ĐÃ LỌC trong ``data/processed``):
           - đọc dữ liệu, LÀM SẠCH (chuẩn hoá kiểu/định dạng cột) và ghi bản đã
             sạch ra ``data/processed/<city>/<snapshot>/clean_<table>``
             (chỉ khi ``qa.clean.enabled`` = true).
           - chạy các luật QA trên dữ liệu đã làm sạch.
        2. Ghi tổng hợp mọi QAResult ra ``reports/qa_report.csv``.

    Args:
        config: Dict cấu hình đã qua load_config().
    """
    qa_cfg = config.get("qa") or {}
    rules = set(qa_cfg.get("rules") or ALL_RULES)
    drop_thr = qa_cfg.get("row_drop_threshold", 0.3)
    price_factor = qa_cfg.get("price_factor", 10.0)

    clean_cfg = qa_cfg.get("clean") or {}
    do_clean: bool = bool(clean_cfg.get("enabled", True))
    clean_suffix: str = clean_cfg.get("suffix", "clean_")
    clean_compression = clean_cfg.get("compression", "gzip")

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

                try:
                    df, header, n_rows = _load(path, table)
                except Exception as exc:  # file thiếu/hỏng -> ghi lại, không sập pipeline
                    logger.warning("Không đọc được %s: %s", path, exc)
                    rs.append(QAResult("file_readable", table, snapshot, False, 1, str(exc)))
                    results += [dataclasses.replace(r, city=name) for r in rs]
                    continue

                # --- 1) LÀM SẠCH ---
                if do_clean:
                    try:
                        cleaned = _clean_table(
                            _read_full(path, table), table
                        )
                        out_clean = (
                            processed_dir / name / snapshot / f"{clean_suffix}{table}"
                        )
                        out_clean.parent.mkdir(parents=True, exist_ok=True)
                        cleaned.to_csv(
                            out_clean, index=False, compression=clean_compression
                        )
                        logger.info("Làm sạch %s/%s: %d dòng -> %s",
                                    name, snapshot, len(cleaned), out_clean.name)
                    except Exception as exc:  # làm sạch lỗi -> ghi lại, không sập
                        logger.warning("Làm sạch thất bại %s: %s", path, exc)
                        rs.append(QAResult(
                            "clean_failed", table, snapshot, False, 1, str(exc)))

                # --- 2) BỘ QUY TẮC QA ---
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
                    # calendar đọc theo chunk (df=None) -> kiểm riêng, không nạp cả bảng vào RAM
                    if "calendar_unique_listing_date" in rules:
                        rs.append(check_calendar_unique_listing_date(
                            path, snapshot, table))

                results += [dataclasses.replace(r, city=name) for r in rs]
                logger.info("QA %s/%s/%s: %d luật", name, snapshot, table, len(rs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r.to_row() for r in results]).to_csv(
        out_path, index=False, encoding="utf-8")
    n_fail = sum(not r.passed for r in results)
    logger.info("QA xong: %d luật, %d không đạt -> %s", len(results), n_fail, out_path)
