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

HOST_GROUPS = ("1", "2-4", "5+")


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


def room_type_revenue_metrics(listings: pd.DataFrame):
    """Doanh thu ước tính 365 ngày theo loại hình, dùng median làm thước đo chính."""
    required = {"room_type", "estimated_revenue_l365d"}
    if not required.issubset(listings.columns):
        return
    revenue = pd.to_numeric(listings["estimated_revenue_l365d"], errors="coerce")
    data = listings.loc[revenue.notna(), ["room_type"]].copy()
    data["revenue"] = revenue.loc[data.index]
    for room_type, group in data.groupby("room_type", dropna=False):
        label = "Unknown" if pd.isna(room_type) else str(room_type)
        yield label, float(group["revenue"].median())


def valid_minimum_nights(values: pd.Series) -> pd.Series:
    nights = pd.to_numeric(values, errors="coerce")
    return nights.where(nights.between(1, 365) & nights.mod(1).eq(0))


def listing_policies(listings: pd.DataFrame) -> pd.DataFrame:
    """Gắn nhóm host theo toàn bộ ID listing ở mốc này, trước khi lọc số đêm."""
    policies = (
        listings[["id", "host_id", "room_type", "minimum_nights"]]
        .dropna(subset=["id"]).drop_duplicates("id").copy()
    )
    policies["minimum_nights"] = valid_minimum_nights(policies["minimum_nights"])
    sizes = policies.groupby("host_id")["id"].transform("size")
    policies["host_group"] = pd.cut(sizes, [0, 1, 4, np.inf], labels=HOST_GROUPS)
    return policies


def host_size_metrics(policies: pd.DataFrame):
    known = policies.dropna(subset=["host_id"])
    if known.empty:
        return
    hosts = known.drop_duplicates("host_id")
    for group in HOST_GROUPS:
        host_count = hosts["host_group"].eq(group).sum()
        listing_count = known["host_group"].eq(group).sum()
        yield "host_count_by_size", group, host_count
        yield "host_share_by_size", group, host_count / len(hosts)
        yield "listing_count_by_host_size", group, listing_count
        yield "listing_share_by_host_size", group, listing_count / len(known)


def paired_policy_metrics(first: pd.DataFrame, last: pd.DataFrame):
    """So sánh cùng listing, rồi siết điều kiện ghép cho so sánh theo nhóm host."""
    left = first.dropna(subset=["minimum_nights", "room_type"])
    right = last.dropna(subset=["minimum_nights", "room_type"])
    paired = left.merge(right, on=["id", "room_type"], suffixes=("_first", "_last"))
    before, after = paired["minimum_nights_first"], paired["minimum_nights_last"]
    if not paired.empty:
        yield "minimum_nights_paired_count", "", len(paired)
        for group, mask in (("lower", after.lt(before)), ("same", after.eq(before)),
                            ("higher", after.gt(before))):
            yield "minimum_nights_paired_change_count", group, mask.sum()

    stable_host = paired["host_id_first"].notna() & paired["host_id_first"].eq(paired["host_id_last"])
    stable_size = paired["host_group_first"].eq(paired["host_group_last"])
    for group in HOST_GROUPS:
        mask = stable_host & stable_size & paired["host_group_first"].eq(group)
        if mask.any():
            yield "short_stay_paired_host_count", group, mask.sum()
            yield "short_stay_paired_host_share_first", group, before.loc[mask].le(2).mean()
            yield "short_stay_paired_host_share_last", group, after.loc[mask].le(2).mean()


def review_seasonality_metrics(reviews: pd.DataFrame, priced_ids: set[str],
                               snapshot: str, start_year: int):
    """Dùng cùng listing có giá hợp lệ ở mọi mốc có giá và có review trước kỳ."""
    start = pd.Timestamp(year=start_year, month=1, day=1)
    cutoff = pd.Timestamp(snapshot).replace(day=1)
    dates = pd.to_datetime(reviews["date"], errors="coerce")
    cohort = priced_ids.intersection(reviews.loc[dates.lt(start), "listing_id"])
    if not cohort or cutoff <= start:
        return
    yield "review_seasonality_listing_count", "", len(cohort)
    observed = dates.loc[reviews["listing_id"].isin(cohort) & dates.ge(start) & dates.lt(cutoff)]
    months = pd.period_range(start, cutoff - pd.Timedelta(days=1), freq="M")
    counts = observed.dt.to_period("M").value_counts().reindex(months, fill_value=0)
    for month, count in counts.items():
        yield "review_seasonality_monthly_count", str(month), count
    for year in range(start_year, cutoff.year + 1):
        if pd.Timestamp(year=year, month=6, day=1) <= cutoff:
            jan_feb = counts.loc[f"{year}-01":f"{year}-02"].sum()
            apr_may = counts.loc[f"{year}-04":f"{year}-05"].sum()
            yield "review_seasonality_jan_feb_count", str(year), jan_feb
            yield "review_seasonality_apr_may_count", str(year), apr_may
            if jan_feb:
                yield "review_seasonality_apr_may_ratio", str(year), apr_may / jan_feb


def _calendar_policies(path: Path, decisions: list[QAResult], ids: set[str],
                       dates: pd.DatetimeIndex) -> pd.DataFrame:
    columns = ["listing_id", "date", "minimum_nights"]
    if any(not r.passed and (r.rule == "file_readable" or (
        r.decision == EXCLUDE_FROM_KPI and r.rule in {"missing_columns", "row_count"}
    )) for r in decisions):
        return pd.DataFrame(columns=columns)
    date_strings = dates.strftime("%Y-%m-%d")
    parts = []
    with pd.read_csv(path, usecols=lambda col: col in columns, dtype=str,
                     chunksize=500_000) as chunks:
        for chunk in chunks:
            if not set(columns).issubset(chunk.columns):
                return pd.DataFrame(columns=columns)
            parts.append(chunk.loc[chunk["listing_id"].isin(ids) & chunk["date"].isin(date_strings)])
    if not parts:
        return pd.DataFrame(columns=columns)
    # Mỗi listing/ngày có một điều kiện để ghép. Giữ lần xuất hiện đầu như QA.
    calendar = pd.concat(parts, ignore_index=True).drop_duplicates(["listing_id", "date"])
    calendar["minimum_nights"] = valid_minimum_nights(calendar["minimum_nights"])
    return calendar.dropna(subset=["minimum_nights"])


def calendar_policy_metrics(first: pd.DataFrame, last: pd.DataFrame, folder: Path,
                            snapshots: list[str], qa_report: Path, window: dict):
    dates = pd.date_range(window["start"], periods=window["days"])
    if dates.empty or dates[0] < pd.Timestamp(snapshots[-1]):
        raise ValueError("Cửa sổ calendar cần có ngày và bắt đầu từ snapshot cuối trở đi")
    keys = ["id", "room_type", "host_id"]
    earlier = first.loc[first["minimum_nights"].gt(2)].dropna(subset=keys)
    later = last.loc[last["minimum_nights"].le(2)].dropna(subset=keys)
    ids = set(earlier.merge(later, on=keys)["id"])
    if not ids:
        return
    calendars = []
    for snapshot in (snapshots[0], snapshots[-1]):
        decisions = load_kpi_decisions(qa_report, folder.name, snapshot, "calendar.csv.gz")
        calendars.append(_calendar_policies(folder / snapshot / "calendar.csv.gz", decisions, ids, dates))
    left, right = calendars
    if left.empty or right.empty:
        return
    paired = left.merge(right, on=["listing_id", "date"], suffixes=("_first", "_last"))
    per_listing = paired.assign(
        first=paired["minimum_nights_first"].le(2),
        last=paired["minimum_nights_last"].le(2),
    ).groupby("listing_id").agg(days=("date", "size"), first=("first", "sum"), last=("last", "sum"))
    complete = per_listing.loc[per_listing["days"].eq(len(dates))]
    yield "short_stay_calendar_eligible_count", "", len(ids)
    yield "short_stay_calendar_paired_count", "", len(complete)
    if not complete.empty:
        before, after = complete["first"], complete["last"]
        yield "short_stay_calendar_days_avg", snapshots[0], before.mean()
        yield "short_stay_calendar_days_avg", snapshots[-1], after.mean()
        for group, mask in (("more", after.gt(before)), ("same", after.eq(before)),
                            ("fewer", after.lt(before))):
            yield "short_stay_calendar_change_count", group, mask.sum()


def _read_for_comparison(
    path: Path, decisions: list[QAResult], columns: list[str],
) -> pd.DataFrame:
    if any(r.rule == "file_readable" and not r.passed for r in decisions):
        return pd.DataFrame(columns=columns)
    return read_kpi_input(path, columns)


def _compare_occupancy(
    path: Path, decisions: list[QAResult], reference_ids: set[str] | None = None,
) -> tuple[tuple[float, int], tuple[float, int]]:
    calendar = _read_for_comparison(
        path, decisions, ["listing_id", "date", "available", "minimum_nights", "maximum_nights", "price"]
    )
    before = occupancy_summary(calendar)
    if not any(not r.passed and r.decision == EXCLUDE_FROM_KPI for r in decisions):
        return before, before
    return before, occupancy_summary(filter_for_kpi(calendar, decisions, reference_ids=reference_ids))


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
    policy_endpoints = {}
    priced_cohort = None
    analysis = config.get("kpi", {})
    base_median = float("nan")

    snapshots = sorted(config["city"]["main"]["snapshots"])
    for snapshot in snapshots:
        logger.info("Tính KPI %s/%s", city, snapshot)
        folder = raw_dir / city / snapshot
        listing_rules = load_kpi_decisions(qa_report, city, snapshot, "listings.csv.gz")
        raw_listings = _read_for_comparison(
            folder / "listings.csv.gz", listing_rules,
            [
                "id", "price", "room_type", "minimum_nights", "maximum_nights",
                "accommodates", "bedrooms", "beds", "latitude", "longitude",
                "review_scores_rating", "number_of_reviews", "first_review", "last_review",
                "host_id", "neighbourhood_cleansed", "estimated_revenue_l365d",
            ],
        )
        reference_ids = set(raw_listings["id"].dropna().astype(str).str.strip())
        # Giá thiếu hoặc ngoại lai chỉ ảnh hưởng KPI cần cột giá.
        listings = filter_for_kpi(raw_listings, [r for r in listing_rules if r.rule != "price_range"])
        priced = filter_for_kpi(raw_listings, listing_rules, price_factor)
        listings_by_snapshot[snapshot] = listings[["id"]]
        before_prices = valid_prices(raw_listings["price"])
        after_prices = valid_prices(priced["price"])
        priced_ids = set(priced.loc[after_prices.index, "id"].dropna())
        if priced_ids:
            priced_cohort = priced_ids if priced_cohort is None else priced_cohort & priced_ids
        summary = price_summary(after_prices)
        if snapshot == snapshots[0]:
            base_median = summary["median_price"]
        summary["price_index_vs_first_snapshot"] = (
            100 * summary["median_price"] / base_median if pd.notna(base_median) else float("nan")
        )
        summary["listing_count"] = listings["id"].nunique() if not listings.empty else float("nan")
        summary["priced_listing_count"] = len(priced_ids)
        policies = listing_policies(listings)
        if snapshot in (snapshots[0], snapshots[-1]):
            policy_endpoints[snapshot] = policies
        nights = policies["minimum_nights"].dropna()
        summary["minimum_nights_valid_count"] = len(nights)
        summary["short_stay_count"] = nights.le(2).sum()
        summary["short_stay_share"] = nights.le(2).mean()
        rows.extend((city, snapshot, *metric) for metric in host_size_metrics(policies))

        occupancy_before, occupancy_after = _compare_occupancy(
            folder / "calendar.csv.gz",
            load_kpi_decisions(qa_report, city, snapshot, "calendar.csv.gz"),
            reference_ids,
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
        for room, revenue in room_type_revenue_metrics(listings):
            rows.append((city, snapshot, "estimated_revenue_by_room_type", room, revenue))
        areas = priced.loc[after_prices.index, "neighbourhood_cleansed"]
        for area, prices in after_prices.groupby(areas):
            rows.append((city, snapshot, "median_price_by_area", area, prices.median()))

        reviews = load_for_kpi(
            folder / "reviews.csv.gz",
            load_kpi_decisions(qa_report, city, snapshot, "reviews.csv.gz"),
            ["id", "listing_id", "reviewer_id", "date", "comments"],
            reference_ids=reference_ids,
        )
        for month, count in kpi_review_activity(reviews).items():
            rows.append((city, snapshot, "review_activity", month, count))
        start_year = analysis.get("review_seasonality_start_year")
        if snapshot == snapshots[-1] and priced_cohort and start_year is not None:
            seasonality = review_seasonality_metrics(reviews, priced_cohort, snapshot, start_year)
            for metric, group, value in seasonality:
                if metric == "review_seasonality_apr_may_ratio":
                    rows.append((city, snapshot, "review_seasonality_ratio", group, value))
        del reviews

    # Các phép ghép listing vẫn được dùng để kiểm tra luận điểm trong code và báo cáo QA,
    # nhưng không xuất thành KPI riêng để bảng KPI giữ được 8 nhóm chỉ số chính.

    # Chỉ giữ 8 nhóm KPI phục vụ báo cáo. Các số đếm thành phần được gắn vào
    # cùng nhóm host_concentration để vẫn kiểm tra được mẫu số khi đọc bảng.
    result = pd.DataFrame(rows, columns=["city", "snapshot", "kpi", "group", "value"])
    host_metric_names = {
        "host_share_by_size": "host_share",
        "listing_share_by_host_size": "listing_share",
        "host_count_by_size": "host_count",
        "listing_count_by_host_size": "listing_count",
    }
    host_mask = result["kpi"].isin(host_metric_names)
    result.loc[host_mask, "group"] = (
        result.loc[host_mask, "kpi"].map(host_metric_names).astype(str)
        + ":" + result.loc[host_mask, "group"].astype(str)
    )
    result.loc[host_mask, "kpi"] = "host_concentration"
    keep = {"median_price", "avg_price", "listing_count", "occupancy_rate", "review_activity", "short_stay_share",
            "host_concentration", "room_type_proportion", "review_seasonality_ratio",
            "estimated_revenue_by_room_type"}
    result = result.loc[result["kpi"].isin(keep)].copy()
    out_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(out_dir / f"kpi_{city}.csv", index=False)
    reports_dir.mkdir(parents=True, exist_ok=True)
    audit = pd.DataFrame(comparison, columns=[
        "city", "snapshot", "kpi", "before", "after", "n_before", "n_after",
    ])
    audit["delta"] = audit["after"] - audit["before"]
    audit.to_csv(reports_dir / "qa_kpi_comparison.csv", index=False)
