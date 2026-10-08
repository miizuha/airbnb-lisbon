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
def run(config: dict[str, Any]) -> None:
    """Chạy toàn bộ các luật QA và ghi reports/qa_report.csv.

    Args:
        config: Dict cấu hình đã qua load_config().
    """
    qa_cfg = config.get("qa") or {}
    rules = set(qa_cfg.get("rules") or ALL_RULES)
    drop_thr = qa_cfg.get("row_drop_threshold", 0.3)
    price_factor = qa_cfg.get("price_factor", 10.0)
    raw_dir = Path(config["paths"]["raw_dir"])
    out_path = Path(config["paths"]["reports_dir"]) / "qa_report.csv"

    results: list[QAResult] = []

    for role in ("main", "control"):
        city = config["city"][role]
        name = city["name"]
        tables = city.get("tables", config["download"]["tables"])
        prev_rows: dict[str, int] = {}  # table -> số dòng snapshot trước

        for snapshot in sorted(city["snapshots"]):  # chuỗi ISO nên sort = theo thời gian
            for table in tables:
                path = raw_dir / name / snapshot / table
                rs: list[QAResult] = []

                try:
                    df, header, n_rows = _load(path, table)
                except Exception as exc:  # file thiếu/hỏng -> ghi lại, không sập pipeline
                    logger.warning("Không đọc được %s: %s", path, exc)
                    rs.append(QAResult("file_readable", table, snapshot, False, 1, str(exc)))
                    results += [dataclasses.replace(r, city=name) for r in rs]
                    continue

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

                results += [dataclasses.replace(r, city=name) for r in rs]
                logger.info("QA %s/%s/%s: %d luật", name, snapshot, table, len(rs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r.to_row() for r in results]).to_csv(
        out_path, index=False, encoding="utf-8")
    n_fail = sum(not r.passed for r in results)
    logger.info("QA xong: %d luật, %d không đạt -> %s", len(results), n_fail, out_path)
