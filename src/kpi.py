"""Tính các chỉ số KPI của thị trường Airbnb (chỉ trên dữ liệu đã qua QA).

Các KPI chính (định nghĩa trong configs/<city>.yaml -> kpi.metrics):
    - median_price        : giá trung vị mỗi đêm theo snapshot (listings).
    - avg_price           : giá trung bình mỗi đêm theo snapshot (listings).
    - room_type_proportion: tỷ lệ loại phòng theo snapshot (listings).
    - occupancy_rate      : tỷ lệ đêm có khách theo quy ước 90 ngày (calendar).
    - listing_growth      : tăng trưởng số listing giữa các snapshot.
    - review_activity     : số review mới theo tháng (reviews).
    - minimum_nights_avg  : số đêm tối thiểu trung bình (listings).

QUAN TRỌNG (phạm vi dữ liệu): bước ``filter`` (src/filter.py) CHỈ phục vụ
module LLM — giữ đúng phần dữ liệu được phân công để gọi LLM. Mọi bước còn
lại (QA, KPI, baseline, evaluate, viz) vẫn chạy trên TOÀN BỘ dữ liệu gốc đã
qua QA, KHÔNG lọc theo phân công. Module này vì vậy chỉ đọc dữ liệu đầy đủ
trong data/raw (hoặc bản QA), không dùng bản filtered của filter.py.

Với control city: CHỈ tính các KPI tổng hợp (aggregate) để so sánh,
không phân tích sâu.

Lưu ý dữ liệu:
    - price trong calendar/listings thường dạng chuỗi "$1,234.00" -> cần làm sạch.
    - ngày trong calendar dạng "YYYY-MM-DD"; available: 't'/'f'.
    - reviews có date + listing_id (không có text — text nằm trong reviews.csv.gz).

TODO (member phụ trách KPI): triển khai từng hàm tính KPI bằng pandas,
     kết quả ghi ra data/processed/ dưới dạng parquet/csv.
"""

from __future__ import annotations

import pandas as pd
import logging
from typing import Any

logger = logging.getLogger(__name__)


def parse_price(series: Any) -> Any:
    """Chuyển cột giá dạng chuỗi "$1,234.00" thành số thực.

    Args:
        series: pandas Series chứa giá dạng chuỗi.

    Returns:
        Series kiểu float đã làm sạch.

    TODO: Thực hiện bằng pandas str.replace('$','').str.replace(',','')
          rồi astype(float); xử lý NaN cẩn thận.
    """
    cleaned = (series.astype(str).str.replace('$','').str.replace(',',''))
    return pd.to_numeric(cleaned, errors="coerce")


def kpi_median_price(listings: Any) -> float:
    """Tính giá trung vị mỗi đêm từ bảng listings.

    Args:
        listings: DataFrame listings đã qua QA.

    Returns:
        Giá trung vị (float).

    TODO (member phụ trách KPI): parse_price rồi lấy median; loại outlier
          nếu nhóm thống nhất quy ước (ghi rõ quy ước vào docstring).
    """
    prices = parse_price(listings["price"])
    """Quy ước: Loại giá NaN và giá âm, không cắt outlier."""
    valid = prices[prices > 0]

    # Nếu không có giá trị hợp lệ, in ra NaN
    if valid.empty:
        logger.warning("Không có giá hợp lệ!")
        return float("nan")
    return float(valid.median())


def kpi_occupancy_rate(calendar: Any, window_days: int = 90) -> float:
    """Tính tỷ lệ lấp đầy (occupancy) theo quy ước 90 ngày tới.

    Quy ước: với mỗi listing, xem xét 90 ngày đầu của calendar;
    một đêm bị đánh dấu không sẵn sàng ('f') được coi là "có khách".
    Occupancy = tổng đêm 'f' / (số listing * 90).

    Args:
        calendar: DataFrame calendar đã qua QA.
        window_days: Số ngày trong cửa sổ (mặc định 90).

    Returns:
        Tỷ lệ occupancy (0..1).

    TODO (member phụ trách KPI): triển khai bằng pandas groupby;
          cân nhắc loại các listing có window ngắn hơn 90 ngày.
    """

    # Kiểm tra và lấy các cột listing_id, date, available
    required = {"listing_id", "date", "available"}
    missing = required - set(calendar.columns)
    if missing:
        raise KeyError(f"Bảng calendar thiếu cột: {missing}")
    df = calendar[["listing_id", "date", "available"]].copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])

    # Tìm ngày sớm nhất và chỉ lấy các dòng trong 90 ngày kể từ ngày đó
    start = df.groupby("listing_id")["date"].transform("min")
    in_window = df["date"] < start + pd.Timedelta(days=window_days)
    df = df[in_window]

    # Đếm số đêm có khách, số đêm quan sát được cho mỗi listing và xử lý listing có window_days <= 90
    per_listing = df.groupby("listing_id").agg(
        booked=("available", lambda s: (s == "f").sum()),
        nights=("date", "nunique"),
    )
    per_listing = per_listing[per_listing["nights"] >= window_days]

    # Tính tỷ lệ
    n_listings = len(per_listing)
    if n_listings == 0:
        logger.warning("Không có listing nào đủ %d ngày!", window_days)
        return float("nan")
    return float(per_listing["booked"].sum() / (n_listings * window_days))

def kpi_listing_growth(listings_by_snapshot: dict[str, Any]) -> dict[str, float]:
    """Tính tốc độ tăng trưởng số listing giữa các snapshot.

    Args:
        listings_by_snapshot: Dict {snapshot: DataFrame listings}.

    Returns:
        Dict {snapshot: tỷ lệ tăng trưởng so với snapshot trước}.

    TODO (member phụ trách KPI): sắp xếp snapshot theo thời gian rồi tính
          (n_t - n_{t-1}) / n_{t-1}.
    """
    raise NotImplementedError("TODO: kpi_listing_growth() chưa được triển khai.")


def kpi_review_activity(reviews: Any) -> Any:
    """Đếm số review mới theo tháng.

    Args:
        reviews: DataFrame reviews đã qua QA (có cột date).

    Returns:
        Series/DataFrame số review theo "YYYY-MM".

    TODO (member phụ trách KPI): parse cột date, groupby theo tháng.
    """
    raise NotImplementedError("TODO: kpi_review_activity() chưa được triển khai.")


# ---------------------------------------------------------------------------
# Các KPI bổ sung (gợi ý)
# ---------------------------------------------------------------------------


def kpi_avg_price(listings: Any) -> float:
    """Tính giá trung bình mỗi đêm từ bảng listings.

    Bổ sung cho kpi_median_price: khoảng cách giữa avg và median
    phản ánh mức độ bất bình đẳng giá (nếu avg >> median thì
    có nhiều listing giá rất cao kéo trung bình lên).

    Args:
        listings: DataFrame listings đã qua QA (toàn bộ dữ liệu, không lọc).
        listings: DataFrame listings đã qua QA.

    Returns:
        Giá trung bình (float).

    TODO (member phụ trách KPI): parse_price rồi lấy mean;
          cân nhắc loại outlier nếu đã thống nhất quy ước.
    """
    raise NotImplementedError("TODO: kpi_avg_price() chưa được triển khai.")


def kpi_room_type_proportion(listings: Any) -> dict[str, float]:
    """Tính tỷ lệ các loại phòng (room_type) trong thị trường.

    Các loại điển hình: 'Entire home/apt', 'Private room', 'Shared room'.
    Chỉ số này cho thấy sự thay đổi cấu trúc thị trường theo thời gian:
    - Tăng Entire home/apt -> chuyên nghiệp hoá (multi-listings host).
    - Tăng Private room   -> nhiều host lẻ cho thuê phòng trống.

    Args:
        listings: DataFrame listings đã qua QA (toàn bộ dữ liệu, không lọc).
        listings: DataFrame listings đã qua QA (có cột room_type).

    Returns:
        Dict {room_type: tỷ lệ (0..1)}.

    TODO (member phụ trách KPI): groupby room_type, đếm rồi chia tổng.
    """
    raise NotImplementedError("TODO: kpi_room_type_proportion() chưa được triển khai.")


def kpi_minimum_nights_avg(listings: Any) -> float:
    """Tính số đêm tối thiểu trung bình của các listing.

    Minimum nights là ràng buộc quan trọng:
    - Giá trị thấp (~1-3)  -> thị trường du lịch ngắn ngày.
    - Giá trị cao (>7)     -> dấu hiệu tác động từ quy định pháp lý
      (nhiều thành phố giới hạn cho thuê ngắn hạn) hoặc chuyển dịch
      sang cho thuê dài hạn.

    Args:
        listings: DataFrame listings đã qua QA (toàn bộ dữ liệu, không lọc).
        listings: DataFrame listings đã qua QA (có cột minimum_nights).

    Returns:
        Số đêm tối thiểu trung bình (float).

    TODO (member phụ trách KPI): lấy cột minimum_nights, xử lý NaN,
          tính mean; có thể loại outlier (ví dụ minimum_nights > 365).
    """
    raise NotImplementedError("TODO: kpi_minimum_nights_avg() chưa được triển khai.")


def run(config: dict[str, Any]) -> None:
    """Tính tất cả KPI cho main city và control city rồi lưu ra data/processed/.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách KPI): nạp dữ liệu đã QA (TOÀN BỘ, không lọc),
          gọi các hàm kpi_*, gộp kết quả và ghi parquet/csv; đảm bảo dùng
          seed từ config cho mọi bước chọn mẫu.
    """
    logger.info("Bước KPI — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: kpi.run() chưa được triển khai.")
