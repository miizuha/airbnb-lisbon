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
    # Loại bỏ ký tự không phải số, dấu chấm hoặc dấu trừ. Giá AirBnb ở Lisbon có đơn vị Euro nên hàm cần bỏ mọi ký tự không phải số.
    cleaned = series.astype(str).str.replace(r"[^0-9.\-]", "", regex=True) 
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
    # Loại bỏ các dòng có date NaT và duplicate (listing_id, date) bởi Calendar có thể có nhiều dòng cho cùng một listing_id và date (ví dụ, do cập nhật dữ liệu).
    df = df.dropna(subset=["date"]).drop_duplicates(subset=["listing_id", "date"])
    df["booked"] = df["available"].isin(["f", False])  # Đánh dấu booked là True nếu available là 'f' hoặc False. Cần sửa do bản gốc chỉ so với f, chưa xử lý False.
    
    # Tìm ngày sớm nhất và chỉ lấy các dòng trong 90 ngày kể từ ngày đó
    start = df.groupby("listing_id")["date"].transform("min")
    in_window = df["date"] < start + pd.Timedelta(days=window_days)
    df = df[in_window]

    # Đếm số đêm có khách, số đêm quan sát được cho mỗi listing và xử lý listing có window_days <= 90
    per_listing = df.groupby("listing_id").agg(
        # booked là tổng số đêm booked (True = 1, False = 0)
        booked=("booked", "sum"),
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
    # growth là một dict để lưu trữ tỷ lệ tăng trưởng cho từng snapshot. prev là biến lưu số lượng listing của snapshot trước đó.
    growth: dict[str, float] = {}
    # snapshot gốc là none, vì vậy tỷ lệ tăng trưởng của snapshot đầu tiên sẽ là NaN.
    prev = None
    for snapshot in sorted(listings_by_snapshot):  # "YYYY-MM-DD" sắp xếp đúng theo thời gian
        # Đếm số listing duy nhất trong snapshot hiện tại
        n = listings_by_snapshot[snapshot]["id"].nunique()
        # Tính tỷ lệ tăng trưởng so với snapshot trước đó. Nếu prev là None (snapshot đầu tiên), tỷ lệ tăng trưởng sẽ là NaN.
        growth[snapshot] = (n - prev) / prev if prev else float("nan")
        prev = n # Cập nhật prev cho snapshot tiếp theo
    return growth # Trả về dict growth chứa tỷ lệ tăng trưởng cho từng snapshot


def kpi_review_activity(reviews: Any) -> Any:
    """Đếm số review mới theo tháng.

    Args:
        reviews: DataFrame reviews đã qua QA (có cột date).

    Returns:
        Series/DataFrame số review theo "YYYY-MM".

    TODO (member phụ trách KPI): parse cột date, groupby theo tháng.
    """
    # Chuyển định dạng cột date sang datetime, sau đó định dạng lại thành "YYYY-MM" để nhóm theo tháng. 
    # Cuối cùng, đếm số lượng review cho mỗi tháng và sắp xếp theo chỉ số tháng.
    months = pd.to_datetime(reviews["date"], errors="coerce").dt.strftime("%Y-%m")
    return months.value_counts().sort_index()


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
    # Dùng hàm parse price nhằm làm sạch giá từ chuỗi sang số thực. 
    # Sau đó, lọc ra các giá hợp lệ (lớn hơn 0) và tính trung bình. 
    # Nếu không có giá hợp lệ, trả về NaN.
    prices = parse_price(listings["price"])
    valid = prices[prices > 0]
    return float(valid.mean()) if not valid.empty else float("nan")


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
    # Trả về tỷ lệ các loại phòng bằng cách sử dụng value_counts với normalize=True để nhận được tỷ lệ phần trăm.
    # Kết quả được chuyển đổi thành dict.
    return listings["room_type"].value_counts(normalize=True).to_dict()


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
    # Chuyển cột minimum_nights sang dạng số thực, bỏ qua các giá trị không thể chuyển đổi (errors="coerce" sẽ chuyển chúng thành NaN).
    nights = pd.to_numeric(listings["minimum_nights"], errors="coerce")
    # Trả về giá trị trung bình của các giá trị hợp lệ (<= 365) để loại bỏ các outlier. 
    # Nếu không có giá trị hợp lệ, trả về NaN.
    return float(nights[nights <= 365].mean())

def run(config: dict[str, Any]) -> None:
    """Tính tất cả KPI cho main city và control city rồi lưu ra data/processed/.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách KPI): nạp dữ liệu đã QA (TOÀN BỘ, không lọc),
          gọi các hàm kpi_*, gộp kết quả và ghi parquet/csv; đảm bảo dùng
          seed từ config cho mọi bước chọn mẫu.
    """
    logger.info("Bước KPI — TODO: triển khai đầy đủ.")
    # raw_dir và out_dir được xác định từ cấu hình, nơi lưu trữ dữ liệu gốc và dữ liệu đã xử lý.
    raw_dir = Path(config["paths"]["raw_dir"])
    out_dir = Path(config["paths"]["processed_dir"])
    rows = []  # mỗi phần tử: (city, snapshot, kpi, group, value)

    # Lặp qua 2 thành phố: "main" (Lisbon, phân tích đầy đủ) rồi "control"
    # (Porto, chỉ KPI tổng hợp để so sánh). Tên và danh sách snapshot lấy từ
    # config -> đổi thành phố/snapshot chỉ cần sửa yaml, không sửa code.
    for role in ("main", "control"):
        city = config["city"][role]["name"]
        # Lưu listings của từng snapshot để cuối vòng tính listing_growth
        # (tăng trưởng cần so sánh nhiều snapshot với nhau).
        listings_by_snapshot = {}

        # sorted(): snapshot dạng "YYYY-MM-DD" nên sắp xếp chuỗi = sắp xếp
        # theo thời gian, từ cũ đến mới.
        for snapshot in sorted(config["city"][role]["snapshots"]):
            # Thư mục dữ liệu gốc, ví dụ data/raw/lisbon/2026-06-23/
            folder = raw_dir / city / snapshot
            # dtype={"id": str}: id Airbnb dài ~18 chữ số, đọc thành số
            # sẽ bị làm tròn -> đếm sai số listing.
            listings = pd.read_csv(folder / "listings.csv.gz", dtype={"id": str})
            # calendar có hàng triệu dòng -> usecols chỉ đọc 3 cột cần
            # cho occupancy để tiết kiệm RAM.
            calendar = pd.read_csv(folder / "calendar.csv.gz",
                                   usecols=["listing_id", "date", "available"])
            listings_by_snapshot[snapshot] = listings

            # KPI tổng hợp: tính cho cả main và control city.
            # Mỗi KPI ở đây cho ra MỘT con số cho mỗi snapshot.
            summary = {
                "median_price": kpi_median_price(listings),
                "avg_price": kpi_avg_price(listings),
                "minimum_nights_avg": kpi_minimum_nights_avg(listings),
                "occupancy_rate": kpi_occupancy_rate(calendar),
            }
            # Mỗi KPI thành một dòng (city, snapshot, kpi, group, value);
            # group để trống "" vì KPI này không chia nhóm.
            for kpi, value in summary.items():
                rows.append((city, snapshot, kpi, "", value))
            # Tỷ lệ loại phòng trả về nhiều giá trị (mỗi room_type một tỷ lệ)
            # -> mỗi loại phòng một dòng, tên loại phòng đặt vào cột group.
            for room, share in kpi_room_type_proportion(listings).items():
                rows.append((city, snapshot, "room_type_proportion", room, share))

            # KPI chi tiết: chỉ main city (đề bài: control city chỉ cần KPI tổng hợp)
            if role == "main":
                # KPI theo khu vực: chia listings theo khu (neighbourhood_cleansed),
                # mỗi khu tính giá trung vị bằng chính hàm kpi_median_price.
                for area, group in listings.groupby("neighbourhood_cleansed"):
                    rows.append((city, snapshot, "median_price_by_area", area, kpi_median_price(group)))
                # KPI theo thời gian: số review mỗi tháng; chỉ đọc cột id, date
                # (bỏ cột comments rất nặng). group = tháng "YYYY-MM".
                reviews = pd.read_csv(folder / "reviews.csv.gz", usecols=["id", "date"])
                for month, count in kpi_review_activity(reviews).items():
                    rows.append((city, snapshot, "review_activity", month, count))

        # Hết vòng snapshot mới tính được tăng trưởng: so số listing của mỗi
        # snapshot với snapshot ngay trước nó (snapshot đầu tiên = NaN).
        for snapshot, growth in kpi_listing_growth(listings_by_snapshot).items():
            rows.append((city, snapshot, "listing_growth", "", growth))

    # KPI dùng kết quả LLM: chỉ main city, chỉ khi đã chạy bước llm.
    # Đọc file cache của bước llm (đường dẫn trong config llm.cache_file).
    main = config["city"]["main"]
    llm_file = Path(config["llm"]["cache_file"])
    if llm_file.is_file():
        # isin(...) cho True/False từng review; .mean() của True/False = tỷ lệ True
        # -> tỷ lệ review bị LLM gắn nhãn tiêu cực.
        share = pd.read_parquet(llm_file)["sentiment"].isin(["neg", "negative"]).mean()
        # Gắn vào snapshot mới nhất (max của chuỗi "YYYY-MM-DD" = ngày gần nhất).
        rows.append((main["name"], max(main["snapshots"]), "negative_review_share", "", share))
    else:
        # Chưa chạy bước llm thì chỉ cảnh báo, các KPI khác vẫn được ghi.
        logger.warning("Chưa có %s -> bỏ qua negative_review_share", llm_file)

    # Ghi mỗi thành phố ra một file
    # parents=True: tạo cả thư mục cha nếu thiếu; exist_ok=True: có rồi thì thôi.
    out_dir.mkdir(parents=True, exist_ok=True)
    # Ghép toàn bộ dòng của cả 2 thành phố thành 1 bảng.
    result = pd.DataFrame(rows, columns=["city", "snapshot", "kpi", "group", "value"])
    # Tách bảng theo cột city -> data/processed/kpi_lisbon.csv và kpi_porto.csv.
    for city, part in result.groupby("city"):
        part.to_csv(out_dir / f"kpi_{city}.csv", index=False)
        logger.info("Đã ghi kpi_%s.csv (%d dòng)", city, len(part))