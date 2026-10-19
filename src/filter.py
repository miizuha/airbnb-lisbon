"""Lọc dữ liệu toàn thành phố về ĐÚNG PHẦN ĐƯỢC PHÂN CÔNG của nhóm.

Module này giữ **một trách nhiệm duy nhất** (SRP): xác định danh sách ID nhóm
được giao (sheet «Listing» / «Review» trong workbook phân công của giảng viên,
hoặc CSV fallback trong ``data/assignments/``) rồi LỌC 3 bảng của mỗi snapshot
về đúng tập con đó, ghi ra ``data/processed/<city>/<snapshot>/``.

Quy tắc lọc (đúng đề bài BTL):

    - ``listings`` : giữ dòng có ``id`` nằm trong sheet «Listing».
    - ``calendar`` : giữ dòng có ``listing_id`` nằm trong sheet «Listing».
    - ``reviews``  : giữ dòng có ``id`` (review_id) nằm trong sheet «Review»
                     — KHÔNG lọc reviews theo ``listing_id``.

Nguyên tắc:
    - Bước lọc chỉ CHỌN tập con dữ liệu được phân công; KHÔNG BAO GIỜ sửa/xoá
      dữ liệu gốc trong ``data/raw/``.
    - Đọc id bằng ``dtype=str`` để pandas không làm tròn id số nguyên lớn.

Các thành phần chính:
    - ``Assignment``        : dataclass chứa listing_ids / review_ids / areas.
    - ``load_assignment()`` : nạp danh sách ID (workbook Excel hoặc CSV fallback).
    - ``filter_frame()``    : lọc một DataFrame theo bảng + tập ID phân công.
    - ``run(config)``       : điều phối lọc toàn bộ snapshot -> ``data/processed/``.
"""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# ---- Cấu hình nguồn danh sách phân công -----------------------------------
# Workbook phân công của giảng viên (ngoài repo). Có thể override bằng khoá
# filter.assignment.workbook trong YAML, hoặc biến môi trường
# FILTER_ASSIGNMENT_WORKBOOK (tương thích ngược: QA_ASSIGNMENT_WORKBOOK).
_DEFAULT_ASSIGNMENT_WORKBOOK = (
    "/mnt/data/backs/Downloads/Phân công thành phố cho project cuối kỳ.xlsx"
)
# Cặp (Lớp, Nhóm) mặc định của nhóm 13 lớp C07 (mã dữ liệu DSE2049-C07-G13-lisbon).
_DEFAULT_KLASS = "C07"
_DEFAULT_GROUP = "13"
_ASSIGNMENT_SUBDIR = "assignments"  # thư mục CSV fallback trong data/

_READ_CHUNK = 500_000  # số dòng mỗi chunk khi đọc csv.gz — an toàn với RAM nhỏ


# ----------------------------------------------------------------------
# Kiểu dữ liệu phân công
# ----------------------------------------------------------------------
@dataclass
class Assignment:
    """Danh sách ID nhóm được phân công (sheet «Listing» / «Review»).

    Attributes:
        listing_ids: Tập ``listing_id`` (str) cần giữ ở listings & calendar.
        review_ids: Tập ``review_id`` (cột ``id``) cần giữ ở reviews. Rỗng =
            không lọc reviews (khi workbook/CSV không cung cấp).
        areas: Map ``listing_id`` → ``analysis_area`` (tuỳ chọn, dùng để gắn
            khu vực phân tích cho listings).
    """

    listing_ids: set[str] = field(default_factory=set)
    review_ids: set[str] = field(default_factory=set)
    areas: dict[str, str] = field(default_factory=dict)

    def __bool__(self) -> bool:
        """True khi có ít nhất danh sách listing hoặc review để lọc."""
        return bool(self.listing_ids) or bool(self.review_ids)


# ----------------------------------------------------------------------
# Chuẩn hoá khoá / id
# ----------------------------------------------------------------------
def norm_id(value: Any) -> str:
    """Chuẩn hoá một id về chuỗi, bỏ đuôi ``.0`` để khớp đúng id số nguyên lớn."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip().removesuffix(".0")


def _norm_key(value: Any) -> str:
    """Chuẩn hoá khoá Lớp/Nhóm về số để so khớp.

    Ví dụ: ``"C07"`` → ``"7"``, ``"UET.DSE2049 7"`` → ``"7"``, ``"G13"`` → ``"13"``.
    """
    s = str(value).strip().upper()
    # Dạng đầy đủ trong workbook: "UET.DSE2049 7" -> lấy token số cuối.
    tokens = s.split()
    if len(tokens) > 1 and tokens[-1].isdigit():
        s = tokens[-1]
    if s.startswith("C") and s[1:].isdigit():
        s = s[1:]
    if s.startswith("G") and s[1:].isdigit():
        s = s[1:]
    return str(int(s)) if s.isdigit() else s


def _filter_klass_group(df: pd.DataFrame, klass: str, group: str) -> pd.DataFrame:
    """Lọc một sheet theo cặp (Lớp, Nhóm) nếu hai cột này tồn tại."""
    out = df
    if "Lớp" in out.columns:
        out = out[out["Lớp"].map(_norm_key) == _norm_key(klass)]
    if "Nhóm" in out.columns:
        out = out[out["Nhóm"].map(_norm_key) == _norm_key(group)]
    return out


def _assignment_code(klass: str, group: str) -> str:
    """Tạo mã dữ liệu dạng ``DSE2049-C07-G13`` (bỏ phần tên thành phố)."""
    k, g = _norm_key(klass), _norm_key(group)
    try:
        return f"DSE2049-C{int(k):02d}-G{int(g):02d}".upper()
    except ValueError:  # khoá không phải số -> ghép thô
        return f"DSE2049-{klass}-G{group}".upper()


def _filter_by_code(df: pd.DataFrame, code: str) -> pd.DataFrame:
    """Lọc sheet theo cột ``Mã dữ liệu`` bắt đầu bằng ``code`` — chính xác nhất."""
    if "Mã dữ liệu" not in df.columns:
        return df.iloc[0:0]
    mask = df["Mã dữ liệu"].astype(str).str.upper().str.startswith(code, na=False)
    return df[mask]


def _read_id_column(df: pd.DataFrame, col: str) -> set[str]:
    """Lấy tập id (str) không rỗng từ một cột của DataFrame."""
    if col not in df.columns:
        return set()
    return {v for v in df[col].map(norm_id) if v and v.lower() != "nan"}


# ----------------------------------------------------------------------
# Nạp danh sách phân công
# ----------------------------------------------------------------------
def _load_assignment_workbook(path: Path, klass: str, group: str) -> Assignment:
    """Đọc sheet «Listing» / «Review» của workbook phân công và lọc theo nhóm.

    Thứ tự ưu tiên khi lọc:
        1. Cột ``Mã dữ liệu`` (``DSE2049-C07-G13-...``) — chính xác nhất;
        2. Cặp (Lớp, Nhóm) — kể cả dạng ``UET.DSE2049 7``;
        3. Toàn bộ sheet — chỉ khi cả hai cách trên không khớp dòng nào.
    """
    listing_full = pd.read_excel(
        path, sheet_name="Listing",
        usecols=["Lớp", "Nhóm", "Mã dữ liệu", "listing_id", "analysis_area"],
    )
    review_full = pd.read_excel(
        path, sheet_name="Review",
        usecols=["Lớp", "Nhóm", "Mã dữ liệu", "review_id"],
    )

    code = _assignment_code(klass, group)
    listing_sel = _filter_by_code(listing_full, code)
    review_sel = _filter_by_code(review_full, code)
    if listing_sel.empty:
        listing_sel = _filter_klass_group(listing_full, klass, group)
    if review_sel.empty:
        review_sel = _filter_klass_group(review_full, klass, group)

    # Nếu vẫn không khớp gì (workbook thiếu cột phân loại), dùng toàn sheet.
    listing_sel = listing_sel if len(listing_sel) else listing_full
    review_sel = review_sel if len(review_sel) else review_full

    listing_ids = _read_id_column(listing_sel, "listing_id")
    review_ids = _read_id_column(review_sel, "review_id")
    areas: dict[str, str] = {}
    if "analysis_area" in listing_sel.columns:
        areas = {
            norm_id(k): str(v)
            for k, v in zip(listing_sel["listing_id"], listing_sel["analysis_area"])
            if pd.notna(v)
        }
    return Assignment(listing_ids, review_ids, areas)


def _load_assignment_csv(data_dir: Path, klass: str, group: str) -> Assignment:
    """Fallback: đọc CSV phân công nhỏ trong ``data/assignments/``.

    Ví dụ ``listings_C07_G13.csv`` (cột ``listing_id``[, ``analysis_area``]) và
    ``reviews_C07_G13.csv`` (cột ``review_id``). Dùng khi KHÔNG có workbook Excel
    (ví dụ trên máy khác / CI).

    Args:
        data_dir: Thư mục ``data/`` của project (chứa ``assignments/``).
        klass: Lớp, ví dụ ``"C07"``.
        group: Nhóm, ví dụ ``"13"``.
    """
    assign_dir = data_dir / _ASSIGNMENT_SUBDIR

    def _first(*candidates: Path) -> Path | None:
        """Trả về file đầu tiên tồn tại trong danh sách ứng viên."""
        for c in candidates:
            if c.is_file():
                return c
        return None

    # Chấp nhận cả 2 quy ước đặt tên: C07_G13 (chuẩn repo) và C07_13.
    listing_csv = _first(
        assign_dir / f"listings_{klass}_G{group}.csv",
        assign_dir / f"listings_{klass}_{group}.csv",
    )
    review_csv = _first(
        assign_dir / f"reviews_{klass}_G{group}.csv",
        assign_dir / f"reviews_{klass}_{group}.csv",
    )

    listing_ids: set[str] = set()
    review_ids: set[str] = set()
    areas: dict[str, str] = {}
    if listing_csv is not None:
        ld = pd.read_csv(listing_csv, dtype=str)
        listing_ids = _read_id_column(ld, "listing_id")
        if "analysis_area" in ld.columns:
            areas = {
                norm_id(k): str(v)
                for k, v in zip(ld["listing_id"], ld["analysis_area"])
                if pd.notna(v)
            }
    if review_csv is not None:
        rd = pd.read_csv(review_csv, dtype=str)
        review_ids = _read_id_column(rd, "review_id")
    return Assignment(listing_ids, review_ids, areas)


def load_assignment(
    root: Path,
    cfg: dict[str, Any] | None = None,
    klass: str | None = None,
    group: str | None = None,
) -> Assignment | None:
    """Nạp danh sách ID nhóm được phân công từ workbook (hoặc CSV fallback).

    Thứ tự ưu tiên nguồn workbook:
        1. ``filter.assignment.workbook`` trong config (tuyệt đối/tương đối);
        2. biến môi trường ``FILTER_ASSIGNMENT_WORKBOOK`` (hoặc
           ``QA_ASSIGNMENT_WORKBOOK`` để tương thích ngược);
        3. đường dẫn mặc định ``/mnt/data/backs/Downloads/Phân công ... .xlsx``.
    Nếu không đọc được workbook (thiếu file/lỗi), quay về CSV trong
    ``<root>/data/assignments/``. Trả ``None`` nếu không có nguồn nào.

    Args:
        root: Thư mục gốc project (dùng cho CSV fallback + đường dẫn tương đối).
        cfg: Khối ``filter.assignment`` trong config (có thể chứa ``workbook``,
            ``klass``/``class``, ``group``).
        klass: Ghi đè Lớp (ví dụ ``"C07"``).
        group: Ghi đè Nhóm (ví dụ ``"13"``).

    Returns:
        ``Assignment`` hoặc ``None`` nếu không tìm được danh sách phân công.
    """
    cfg = cfg or {}
    klass = str(klass or cfg.get("klass") or cfg.get("class") or _DEFAULT_KLASS).strip()
    group = str(group or cfg.get("group") or _DEFAULT_GROUP).strip()

    env_wb = os.environ.get("FILTER_ASSIGNMENT_WORKBOOK") or os.environ.get(
        "QA_ASSIGNMENT_WORKBOOK"
    )
    candidates: list[Path] = []
    for raw in (cfg.get("workbook"), env_wb, _DEFAULT_ASSIGNMENT_WORKBOOK):
        if raw:
            p = Path(raw)
            candidates.append(p if p.is_absolute() else root / p)

    for wb in candidates:
        if wb.is_file():
            try:
                assign = _load_assignment_workbook(wb, klass, group)
                logger.info("Phân công: %d listing / %d review (%s-%s) từ %s",
                            len(assign.listing_ids), len(assign.review_ids),
                            klass, group, wb.name)
                return assign
            except Exception as exc:  # noqa: BLE001 — thiếu sheet/cột -> thử nguồn khác
                logger.warning("Không đọc được workbook phân công %s: %s", wb, exc)

    fallback = _load_assignment_csv(root / "data", klass, group)
    if fallback:
        logger.info("Phân công (CSV fallback): %d listing / %d review (%s-%s)",
                    len(fallback.listing_ids), len(fallback.review_ids), klass, group)
        return fallback
    logger.warning("Không tìm thấy danh sách phân công; sẽ dùng TOÀN BỘ dữ liệu.")
    return None


# ----------------------------------------------------------------------
# Lọc DataFrame theo phân công
# ----------------------------------------------------------------------
def filter_frame(
    df: pd.DataFrame, table: str, assign: Assignment | None
) -> pd.DataFrame:
    """Giữ LẠI các dòng thuộc phần phân công của nhóm.

    - listings : giữ dòng có ``id`` thuộc ``assign.listing_ids`` (gắn thêm cột
      ``analysis_area`` nếu workbook cung cấp).
    - calendar : giữ dòng có ``listing_id`` thuộc ``assign.listing_ids``.
    - reviews  : giữ dòng có ``id`` (review_id) thuộc ``assign.review_ids``.
      (KHÔNG lọc reviews theo listing_id — đúng yêu cầu đề bài.)

    Việc lọc này là BƯỚC CHỌN PHẦN DỮ LIỆU ĐƯỢC PHÂN CÔNG, không xoá dữ liệu gốc.
    """
    if assign is None or df is None or df.empty:
        return df

    if table.startswith("listings") and assign.listing_ids and "id" in df.columns:
        keep = df["id"].map(norm_id).isin(assign.listing_ids)
        out = df[keep].copy()
        # Gắn analysis_area theo sheet «Listing» (nếu có và chưa tồn tại).
        if assign.areas and "analysis_area" not in out.columns:
            out["analysis_area"] = out["id"].map(norm_id).map(assign.areas)
        return out

    if table.startswith("calendar") and assign.listing_ids and "listing_id" in df.columns:
        return df[df["listing_id"].map(norm_id).isin(assign.listing_ids)].copy()

    if table.startswith("reviews") and assign.review_ids and "id" in df.columns:
        return df[df["id"].map(norm_id).isin(assign.review_ids)].copy()

    return df


def filter_ids(series: Any, ids: set[str] | None) -> Any:
    """Trả về mask bool: True cho các giá trị ``series`` thuộc tập ``ids``.

    Dùng cho đọc theo chunk (calendar) để tránh nạp cả bảng vào RAM.
    Với ``ids`` = None trả về mask toàn True.
    """
    s = pd.Series(series).map(norm_id)
    if ids is None:
        return pd.Series(True, index=s.index)
    return s.isin(ids)


# ----------------------------------------------------------------------
# Điều phối: lọc 3 bảng của mọi snapshot -> data/processed/
# ----------------------------------------------------------------------
def _read_table(path: Path, table: str, assign: Assignment | None) -> pd.DataFrame:
    """Đọc một bảng (csv.gz) theo chunk rồi LỌC theo phân công — an toàn RAM.

    Reviews/calendar giải nén có thể vượt 1 GB; đọc theo chunk đảm bảo mỗi lần
    chỉ nạp `_READ_CHUNK` dòng vào bộ nhớ, chỉ giữ lại phần thuộc phân công.
    """
    parts: list[pd.DataFrame] = []
    for chunk in pd.read_csv(path, dtype=str, chunksize=_READ_CHUNK,
                             low_memory=False):
        chunk = filter_frame(chunk, table, assign)
        if not chunk.empty:
            parts.append(chunk)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def run(config: dict[str, Any]) -> None:
    """Lọc 3 bảng của mọi snapshot về phần ĐƯỢC PHÂN CÔNG -> ``data/processed/``.

    Với mỗi thành phố (main + control) và mỗi snapshot, lọc listings / calendar
    / reviews từ ``data/raw/<city>/<snapshot>/<table>`` sang
    ``data/processed/<city>/<snapshot>/<table>``. Chỉ thành phố CHÍNH (main) mới
    áp danh sách phân công; control city giữ toàn bộ (chỉ cần KPI tổng hợp).

    Args:
        config: Dict cấu hình đã qua ``load_config()``.
    """
    filt_cfg = config.get("filter") or {}
    enabled = bool(filt_cfg.get("enabled", True))

    raw_dir = Path(config["paths"]["raw_dir"])
    processed_dir = Path(config["paths"].get("processed_dir", "data/processed"))
    root = Path(__file__).resolve().parent.parent

    assign: Assignment | None = None
    if enabled:
        assign = load_assignment(root, filt_cfg.get("assignment"))
        if assign is None:
            logger.warning("Không có danh sách phân công: bỏ qua bước lọc (giữ toàn bộ).")
            enabled = False

    for role in ("main", "control"):
        city = config["city"][role]
        name = city["name"]
        tables = city.get("tables", config["download"]["tables"])
        # Chỉ thành phố chính mới lọc theo phân công.
        city_assign = assign if (enabled and role == "main") else None

        for snapshot in sorted(city["snapshots"]):
            for table in tables:
                src = raw_dir / name / snapshot / table
                if not src.is_file():
                    logger.warning("Thiếu nguồn để lọc: %s", src)
                    continue

                dest = processed_dir / name / snapshot / table
                dest.parent.mkdir(parents=True, exist_ok=True)

                # Không lọc (control city / lọc tắt): sao chép nguyên bản thay vì
                # nạp cả bảng lớn vào RAM một cách không cần thiết.
                if city_assign is None:
                    shutil.copyfile(src, dest)
                    logger.info("Sao chép %s/%s/%s (không lọc) -> %s",
                                name, snapshot, table,
                                dest.relative_to(processed_dir.parent))
                    continue

                try:
                    filtered = _read_table(src, table, city_assign)
                except Exception as exc:  # noqa: BLE001 — không sập pipeline
                    logger.warning("Lọc thất bại %s: %s", src, exc)
                    continue

                filtered.to_csv(dest, index=False, compression="gzip")
                logger.info(
                    "Lọc %s/%s/%s: %d dòng -> %s",
                    name, snapshot, table, len(filtered),
                    dest.relative_to(processed_dir.parent),
                )
