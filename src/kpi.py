"""Tính KPI thị trường và so sánh độ nhạy với các quyết định QA."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .qa import (
    EXCLUDE_FROM_KPI,
    QAResult,
    filter_for_kpi,
    load_for_kpi,
    load_kpi_decisions,
    parse_price,
    read_kpi_input,
)

logger = logging.getLogger(__name__)


def valid_prices(series: pd.Series) -> pd.Series:
    """Giá hữu hạn, dương để tính thống kê. QA có thể loại thêm giá ngoại lai."""
    prices = parse_price(series)
    return prices.loc[np.isfinite(prices) & prices.gt(0)].astype(float)


def price_summary(prices: pd.Series) -> dict[str, float]:
    """Thống kê nhiều phân vị trên cùng một tập giá hợp lệ."""
    p25, p50, p75, p90 = prices.quantile([0.25, 0.5, 0.75, 0.9]).tolist()
    return {
        "median_price": p50,
        "avg_price": prices.mean(),
        "price_p75": p75,
        "price_p90": p90,
        "price_iqr": p75 - p25,
    }


def kpi_median_price(listings: pd.DataFrame) -> float:
    return float(valid_prices(listings["price"]).median())


def kpi_avg_price(listings: pd.DataFrame) -> float:
    return float(valid_prices(listings["price"]).mean())


def occupancy_summary(calendar: pd.DataFrame, window_days: int = 90) -> tuple[float, int]:
    """Tỷ lệ ngày không sẵn sàng và số listing có đủ 90 ngày quan sát.

    Cửa sổ bắt đầu từ ngày sớm nhất của từng listing. Mỗi cặp listing/ngày
    chỉ tính một lần và giữ dòng đầu. Ngày không sẵn sàng có thể do host chặn.
    """
    if calendar.empty or not calendar["available"].notna().any():
        return float("nan"), 0
    date = pd.to_datetime(calendar["date"], errors="coerce")
    start = date.groupby(calendar["listing_id"], sort=False).transform("min")
    in_window = date.lt(start + pd.Timedelta(days=window_days))
    df = calendar.loc[in_window, ["listing_id", "available"]].assign(date=date[in_window])
    df = df.drop_duplicates(subset=["listing_id", "date"])
    df["unavailable"] = df["available"].isin(["f", False])
    per_listing = df.groupby("listing_id", sort=False).agg(
        unavailable=("unavailable", "sum"), nights=("date", "size")
    )
    complete = per_listing.loc[per_listing["nights"].eq(window_days)]
    n_listings = len(complete)
    if n_listings == 0:
        return float("nan"), 0
    return float(complete["unavailable"].sum() / (n_listings * window_days)), n_listings


def kpi_occupancy_rate(calendar: pd.DataFrame, window_days: int = 90) -> float:
    return occupancy_summary(calendar, window_days)[0]


def kpi_listing_growth(listings_by_snapshot: dict[str, pd.DataFrame]) -> dict[str, float]:
    """Tăng trưởng số ID duy nhất giữa hai snapshot liên tiếp có dữ liệu."""
    growth = {}
    prev = 0
    for snapshot, listings in sorted(listings_by_snapshot.items()):
        count = listings["id"].nunique()
        growth[snapshot] = (count - prev) / prev if count and prev else float("nan")
        prev = count
    return growth


def kpi_review_activity(reviews: pd.DataFrame) -> pd.Series:
    """Đếm review theo tháng ghi trong cột date."""
    months = pd.to_datetime(reviews["date"], errors="coerce").dt.strftime("%Y-%m")
    return months.value_counts().sort_index()


def kpi_room_type_proportion(listings: pd.DataFrame) -> dict[str, float]:
    return listings["room_type"].value_counts(normalize=True).to_dict()


def kpi_minimum_nights_avg(listings: pd.DataFrame) -> float:
    nights = pd.to_numeric(listings["minimum_nights"], errors="coerce")
    return float(nights[nights <= 365].mean())


def _read_for_comparison(
    path: Path, decisions: list[QAResult], columns: list[str],
) -> pd.DataFrame:
    if any(r.rule == "file_readable" and not r.passed for r in decisions):
        return pd.DataFrame(columns=columns)
    return read_kpi_input(path, columns)


def _compare_occupancy(
    path: Path, decisions: list[QAResult],
) -> tuple[tuple[float, int], tuple[float, int]]:
    calendar = _read_for_comparison(path, decisions, ["listing_id", "date", "available"])
    before = occupancy_summary(calendar)
    if not any(not r.passed and r.decision == EXCLUDE_FROM_KPI for r in decisions):
        return before, before
    return before, occupancy_summary(filter_for_kpi(calendar, decisions))


def run(config: dict[str, Any]) -> None:
    """Ghi KPI sau QA và bảng so sánh trước/sau trên từng snapshot."""
    raw_dir = Path(config["paths"]["raw_dir"])
    out_dir = Path(config["paths"]["processed_dir"])
    reports_dir = Path(config["paths"]["reports_dir"])
    qa_report = reports_dir / "qa_report.csv"
    price_factor = (config.get("qa") or {}).get("price_factor", 10.0)
    city = config["city"]["main"]["name"]
    rows = []
    comparison = []
    listings_by_snapshot = {}
    base_median = float("nan")

    snapshots = sorted(config["city"]["main"]["snapshots"])
    for snapshot in snapshots:
        logger.info("Tính KPI %s/%s", city, snapshot)
        folder = raw_dir / city / snapshot
        listing_rules = load_kpi_decisions(qa_report, city, snapshot, "listings.csv.gz")
        raw_listings = _read_for_comparison(
            folder / "listings.csv.gz", listing_rules,
            ["id", "price", "room_type", "minimum_nights", "neighbourhood_cleansed"],
        )
        # Giá thiếu hoặc ngoại lai chỉ ảnh hưởng KPI cần cột giá.
        listings = filter_for_kpi(raw_listings, [r for r in listing_rules if r.rule != "price_range"])
        priced = filter_for_kpi(raw_listings, listing_rules, price_factor)
        listings_by_snapshot[snapshot] = listings[["id"]]
        before_prices = valid_prices(raw_listings["price"])
        after_prices = valid_prices(priced["price"])
        summary = price_summary(after_prices)
        if snapshot == snapshots[0]:
            base_median = summary["median_price"]
        summary["price_index_vs_first_snapshot"] = (
            100 * summary["median_price"] / base_median if pd.notna(base_median) else float("nan")
        )
        summary["listing_count"] = listings["id"].nunique() if not listings.empty else float("nan")
        summary["minimum_nights_avg"] = kpi_minimum_nights_avg(listings)

        occupancy_before, occupancy_after = _compare_occupancy(
            folder / "calendar.csv.gz",
            load_kpi_decisions(qa_report, city, snapshot, "calendar.csv.gz"),
        )
        summary["occupancy_rate"] = occupancy_after[0]
        rows.extend((city, snapshot, kpi, "", value) for kpi, value in summary.items())
        comparison.extend([
            (city, snapshot, "median_price", before_prices.median(), summary["median_price"],
             len(before_prices), len(after_prices)),
            (city, snapshot, "avg_price", before_prices.mean(), summary["avg_price"],
             len(before_prices), len(after_prices)),
            (city, snapshot, "occupancy_rate", occupancy_before[0], occupancy_after[0],
             occupancy_before[1], occupancy_after[1]),
        ])

        for room, share in kpi_room_type_proportion(listings).items():
            rows.append((city, snapshot, "room_type_proportion", room, share))
        areas = priced.loc[after_prices.index, "neighbourhood_cleansed"]
        for area, prices in after_prices.groupby(areas):
            rows.append((city, snapshot, "median_price_by_area", area, prices.median()))

        reviews = load_for_kpi(
            folder / "reviews.csv.gz",
            load_kpi_decisions(qa_report, city, snapshot, "reviews.csv.gz"),
            ["id", "listing_id", "reviewer_id", "date", "comments"],
        )
        for month, count in kpi_review_activity(reviews).items():
            rows.append((city, snapshot, "review_activity", month, count))
        del reviews

    for snapshot, growth in kpi_listing_growth(listings_by_snapshot).items():
        rows.append((city, snapshot, "listing_growth", "", growth))

    out_dir.mkdir(parents=True, exist_ok=True)
    result = pd.DataFrame(rows, columns=["city", "snapshot", "kpi", "group", "value"])
    result.to_csv(out_dir / f"kpi_{city}.csv", index=False)
    reports_dir.mkdir(parents=True, exist_ok=True)
    audit = pd.DataFrame(comparison, columns=[
        "city", "snapshot", "kpi", "before", "after", "n_before", "n_after",
    ])
    audit["delta"] = audit["after"] - audit["before"]
    audit.to_csv(reports_dir / "qa_kpi_comparison.csv", index=False)
