"""Vẽ bản đồ, xu hướng thời gian và kết quả LLM; lưu PNG, không mở cửa sổ."""

from __future__ import annotations

import logging
from calendar import month_abbr
from pathlib import Path
from typing import Any

import pandas as pd
import geopandas as gpd
import seaborn as sns
import matplotlib

from src.kpi import HOST_GROUPS, valid_prices
from src.qa import filter_for_kpi, load_kpi_decisions, read_kpi_input
from src.sentiment import LABEL_ALIASES, LABELS

# Chạy không cần màn hình (server/CI) trước khi import pyplot
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import PercentFormatter  # noqa: E402

logger = logging.getLogger(__name__)
BLUE, ORANGE, GRAY = "#0072B2", "#D55E00", "#777777"


def save_figure(fig: Any, path: str | Path) -> None:
    """Tạo thư mục, lưu hình ở 150 dpi rồi đóng để giải phóng bộ nhớ."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("Đã lưu hình: %s", path)


def _read_kpis(config: dict[str, Any]) -> pd.DataFrame:
    city = config["city"]["main"]["name"]
    return pd.read_csv(Path(config["paths"]["processed_dir"]) / f"kpi_{city}.csv",
                       dtype={"group": str})


def _metric(data: pd.DataFrame, name: str, key: str = "group") -> pd.Series:
    return data.loc[data["kpi"].eq(name)].set_index(key)["value"]


def plot_spatial(config: dict[str, Any]) -> None:
    """Vẽ giá trung vị theo khu vực ở snapshot mới nhất có KPI."""
    city = config["city"]["main"]
    df = pd.read_csv(Path(config["paths"]["processed_dir"]) / f"kpi_{city['name']}.csv")
    data = df[df["kpi"] == "median_price_by_area"].copy()
    if data.empty:
        return
    snapshot = data["snapshot"].max()
    data = data[data["snapshot"] == snapshot]
    geo_path = Path(config["paths"]["raw_dir"]) / city["name"] / snapshot
    geo_path = geo_path / config["download"]["geojson"]
    if not geo_path.is_file():
        raise FileNotFoundError(geo_path)
    geo = gpd.read_file(geo_path)
    geo = geo.merge(data, left_on="neighbourhood", right_on="group", how="left")
    fig, ax = plt.subplots(figsize=(10, 8))
    geo.plot(
        column="value",
        cmap="YlOrRd",
        legend=True,
        edgecolor="white",
        missing_kwds={"color": "lightgrey"},
        legend_kwds={"label": f"Price ({city['currency']}/night)"},
        ax=ax,
    )
    ax.set_title(f"{city['name'].title()}: median price by neighbourhood ({snapshot})")
    ax.set_axis_off()
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "spatial_median_price.png")


def plot_room_type_proportion(config: dict[str, Any]) -> None:
    """Vẽ heatmap cơ cấu loại phòng qua các snapshot."""
    city = config["city"]["main"]
    df = pd.read_csv(Path(config["paths"]["processed_dir"]) / f"kpi_{city['name']}.csv")
    data = df[df["kpi"] == "room_type_proportion"]
    if data.empty:
        return
    shares = data.pivot(index="snapshot", columns="group", values="value")
    shares = shares.reindex(sorted(city["snapshots"]))
    if shares.isna().any().any():
        logger.warning("Thiếu tỷ lệ loại phòng, bỏ qua biểu đồ cơ cấu phòng.")
        return
    # Hàng = loại phòng, cột = snapshot; tỷ lệ tính bằng %.
    shares = shares.T * 100
    shares = shares.sort_values(by=shares.columns[-1], ascending=False)
    fig, ax = plt.subplots(figsize=(11, 5))
    sns.heatmap(
        shares, annot=True, fmt=".2f", cmap="Blues", vmin=0, vmax=100,
        linewidths=1, ax=ax, cbar_kws={"label": "Share of listings (%)"},
    )
    ax.set_title(f"{city['name'].title()}: room type share (%)")
    ax.set_xlabel("Snapshot")
    ax.set_ylabel("")
    ax.tick_params(axis="y", rotation=0)
    fig.tight_layout()
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "temporal_room_type_proportion.png")


def plot_monthly_reviews(config: dict[str, Any]) -> None:
    """Vẽ số review theo tháng từ snapshot mới nhất có KPI review."""
    city = config["city"]["main"]
    df = pd.read_csv(Path(config["paths"]["processed_dir"]) / f"kpi_{city['name']}.csv")
    data = df[df["kpi"] == "review_activity"].copy()
    if data.empty:
        return
    # Mỗi snapshot chứa lại lịch sử review: chỉ dùng bản mới nhất.
    data = data[data["snapshot"] == data["snapshot"].max()].copy()
    data["group"] = pd.to_datetime(data["group"])  # Cột group lưu tháng review.
    data = data.sort_values("group")
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(data["group"], data["value"], marker="o")
    ax.set_title(f"{city['name'].title()}: Number of reviews")
    ax.set_xlabel("Month")
    ax.set_ylabel("Number of reviews")
    fig.autofmt_xdate()
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "temporal_review_activity.png")


def plot_price_trend(config: dict[str, Any]) -> None:
    """Vẽ phân vị, IQR và chỉ số giá sau QA, giữ khoảng trống khi thiếu giá."""
    city = config["city"]["main"]
    snapshots = sorted(city["snapshots"])
    data = _read_kpis(config)
    metrics = ["median_price", "price_p75", "price_p90", "price_iqr",
               "price_index_vs_first_snapshot"]
    values = data.loc[data["kpi"].isin(metrics)].pivot(index="snapshot", columns="kpi", values="value").reindex(
        index=snapshots, columns=metrics
    )
    if not values.notna().any().any():
        logger.warning("Không có giá hợp lệ, bỏ qua hình xu hướng giá.")
        return

    dates = pd.to_datetime(snapshots)
    fig, (ax_price, ax_iqr, ax_index, ax_supply) = plt.subplots(
        4, 1, figsize=(10, 9), sharex=True, layout="constrained",
        gridspec_kw={"height_ratios": [2, 1, 1, 1.6]},
    )
    for metric, label, color in zip(metrics[:3], ["Median", "P75", "P90"],
                                    ["#0072B2", "#009E73", "#D55E00"]):
        ax_price.plot(dates, values[metric], marker="o", label=label, color=color)
    ax_price.legend(ncols=3, loc="upper left")
    ax_price.set_ylabel(f"{city['currency']}/night")
    ax_iqr.plot(dates, values["price_iqr"], marker="o", color="#6A4C93")
    ax_iqr.set_ylabel(f"IQR ({city['currency']})")
    ax_index.plot(dates, values["price_index_vs_first_snapshot"], marker="o", color="#0072B2")
    ax_index.axhline(100, color="#888888", linewidth=1, linestyle="--")
    ax_index.set_ylabel("Price index")
    ax_index.set_ylabel(f"Median index\n({snapshots[0]} = 100)")
    for metric, label, color in (("listing_count", "All listings", GRAY),
                                 ("priced_listing_count", "Listings with a valid price", BLUE)):
        ax_supply.plot(dates, _metric(data, metric, "snapshot").reindex(snapshots),
                       marker="o", color=color, label=label)
    ax_supply.set_ylim(bottom=0)
    ax_supply.legend(ncols=2, loc="lower right")
    ax_supply.set_ylabel("Listings")
    ax_supply.set_xticks(dates, snapshots)
    ax_supply.set_xlabel("Snapshot")
    for date in dates[values["median_price"].isna()]:
        ax_price.annotate("No valid prices", (date, 0.07), xycoords=("data", "axes fraction"),
                          ha="center", fontsize=9, color="#555555")
    fig.suptitle(f"{city['name'].title()}: nightly price distribution after QA")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "temporal_price_distribution.png")


def plot_review_seasonality(config: dict[str, Any]) -> None:
    city = config["city"]["main"]
    snapshot = max(city["snapshots"])
    data = _read_kpis(config).loc[lambda df: df["snapshot"].eq(snapshot)]
    monthly = _metric(data, "review_seasonality_monthly_count")
    if monthly.empty:
        return
    monthly.index = pd.PeriodIndex(monthly.index, freq="M")
    baseline = _metric(data, "review_seasonality_jan_feb_count")
    spring = _metric(data, "review_seasonality_apr_may_count").reindex(baseline.index)
    ratios = _metric(data, "review_seasonality_apr_may_ratio").reindex(baseline.index)
    n_listings = _metric(data, "review_seasonality_listing_count").iloc[0]

    fig, (ax_month, ax_compare) = plt.subplots(1, 2, figsize=(12, 5), layout="constrained",
                                               gridspec_kw={"width_ratios": [1.5, 1]})
    for year, counts in monthly.groupby(monthly.index.year):
        ax_month.plot(counts.index.month, counts, marker="o", label=str(year))
    ax_month.set_xticks(range(1, 13), month_abbr[1:])
    ax_month.set_ylabel("Posted reviews")
    ax_month.set_title("Monthly activity", loc="left")
    ax_month.set_ylim(bottom=0)
    ax_month.legend()
    if not baseline.empty:
        x = range(len(baseline))
        ax_compare.bar([i - 0.19 for i in x], baseline, width=0.36, label="Jan–Feb", color=BLUE)
        bars = ax_compare.bar([i + 0.19 for i in x], spring, width=0.36,
                              label="Apr–May", color=ORANGE)
        ax_compare.bar_label(bars, [f"{r:.2f}×" if pd.notna(r) else "" for r in ratios], padding=3)
        ax_compare.margins(y=0.26)
        ax_compare.set_xticks(x, baseline.index)
        ax_compare.set_ylabel("Posted reviews per two months")
        ax_compare.set_title("Apr–May relative to Jan–Feb", loc="left")
        ax_compare.legend(loc="upper center", ncols=2)
    else:
        ax_compare.set_visible(False)
    last_month = monthly.index.max().strftime("%b %Y")
    fig.suptitle(f"{city['name'].title()}: review seasonality in {n_listings:,.0f} fixed listings\n"
                 f"Complete months through {last_month} · reviews collected {snapshot}")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "review_seasonality.png")


def plot_host_concentration(config: dict[str, Any]) -> None:
    city = config["city"]["main"]
    snapshots = sorted(city["snapshots"])
    data = _read_kpis(config)
    latest = data.loc[data["snapshot"].eq(snapshots[-1])]
    host_share = _metric(latest, "host_share_by_size").reindex(HOST_GROUPS)
    if host_share.isna().all():
        return
    listing_share = _metric(latest, "listing_share_by_host_size").reindex(HOST_GROUPS)
    large = data.loc[data["group"].eq("5+")]
    large_listings = _metric(large, "listing_share_by_host_size", "snapshot").reindex(snapshots)
    n_hosts = _metric(latest, "host_count_by_size").sum()
    n_listings = _metric(latest, "listing_count_by_host_size").sum()

    fig, (ax_share, ax_time) = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    x = range(len(HOST_GROUPS))
    for offset, values, label, color in ((-0.2, host_share, f"Hosts (n={n_hosts:,.0f})", BLUE),
                                          (0.2, listing_share, f"Listings (n={n_listings:,.0f})", ORANGE)):
        bars = ax_share.bar([i + offset for i in x], values, 0.37, label=label, color=color)
        ax_share.bar_label(bars, fmt=lambda value: f"{value:.1%}", padding=3)
    ax_share.set_xticks(x, HOST_GROUPS)
    ax_share.set_xlabel("Listings per host")
    ax_share.set_title(f"Host and listing shares ({snapshots[-1]})", loc="left")
    ax_share.legend()
    x_time = range(len(snapshots))
    ax_time.plot(x_time, large_listings, marker="o", color=ORANGE)
    for i, share in enumerate(large_listings):
        if pd.notna(share):
            ax_time.annotate(f"{share:.1%}", (i, share), xytext=(0, 8),
                             textcoords="offset points", ha="center")
    ax_time.set_xticks(x_time, snapshots)
    ax_time.set_xlabel("Snapshot")
    ax_time.set_title("Listing share of hosts with 5+ listings", loc="left")
    for ax in (ax_share, ax_time):
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    fig.suptitle(f"{city['name'].title()}: how listings are distributed across hosts\n"
                 "Shares use listings with a known host ID")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "host_concentration.png")


def plot_short_stay(config: dict[str, Any]) -> None:
    city = config["city"]["main"]
    snapshots = sorted(city["snapshots"])
    data = _read_kpis(config)
    shares = _metric(data, "short_stay_share", "snapshot").reindex(snapshots)
    if shares.isna().all():
        return
    valid_counts = _metric(data, "minimum_nights_valid_count", "snapshot").reindex(snapshots)
    latest = data.loc[data["snapshot"].eq(snapshots[-1])]
    sizes = _metric(latest, "short_stay_paired_host_count").reindex(HOST_GROUPS).dropna()
    change = _metric(latest, "minimum_nights_paired_change_count")
    fig, (ax_trend, ax_groups) = plt.subplots(1, 2, figsize=(12, 5.5), layout="constrained")
    x = range(len(snapshots))
    ax_trend.plot(x, shares, marker="o", color=BLUE)
    for i, share in enumerate(shares):
        if pd.notna(share):
            ax_trend.annotate(f"{share:.1%}", (i, share), xytext=(0, 8),
                              textcoords="offset points", ha="center")
    ax_trend.set_xticks(x, [f"{date}\nn={n:,.0f}" if pd.notna(n) else date
                            for date, n in valid_counts.items()])
    ax_trend.set_xlabel("Snapshot and number with valid minimum nights")
    ax_trend.set_title("All listings with valid minimum nights", loc="left")
    if not change.empty:
        ax_trend.text(0.04, 0.1, f"{change.sum():,.0f} listings matched by ID and room type\n"
                      f"{change['lower']:,.0f} lower · {change['same']:,.0f} unchanged · {change['higher']:,.0f} higher",
                      transform=ax_trend.transAxes, fontsize=9)
    if not sizes.empty:
        x = range(len(sizes))
        for endpoint, offset, date, color in (("first", -0.2, snapshots[0], BLUE),
                                               ("last", 0.2, snapshots[-1], ORANGE)):
            values = _metric(latest, f"short_stay_paired_host_share_{endpoint}").reindex(sizes.index)
            bars = ax_groups.bar([i + offset for i in x], values, 0.37, label=date, color=color)
            ax_groups.bar_label(bars, fmt=lambda value: f"{value:.1%}", padding=3)
        ax_groups.set_xticks(x, [f"{g}\nn={n:,.0f}" for g, n in sizes.items()])
        ax_groups.set_xlabel("Listings per host · same host, room type and size group")
        ax_groups.set_title("Same listings by host size", loc="left")
        ax_groups.legend(loc="upper left", ncols=2)
    else:
        ax_groups.set_visible(False)
    for ax in (ax_trend, ax_groups):
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(PercentFormatter(1))
    fig.suptitle(f"{city['name'].title()}: share of listings with a 1–2 night minimum")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "short_stay_policies.png")


def plot_short_stay_calendar(config: dict[str, Any]) -> None:
    city = config["city"]["main"]
    data = _read_kpis(config)
    days = _metric(data, "short_stay_calendar_days_avg").sort_index()
    if days.empty:
        return
    window = config["kpi"]["short_stay_calendar_window"]
    dates = pd.date_range(window["start"], periods=window["days"])
    counts = _metric(data, "short_stay_calendar_change_count").reindex(["more", "same", "fewer"])
    eligible = _metric(data, "short_stay_calendar_eligible_count").iloc[0]
    n = counts.sum()
    fig, (ax_days, ax_counts) = plt.subplots(1, 2, figsize=(11, 5), layout="constrained")
    bars = ax_days.bar(days.index, days, color=[BLUE, ORANGE], width=0.6)
    ax_days.bar_label(bars, fmt="%.2f", padding=4)
    ax_days.set_ylim(0, min(len(dates) * 1.15, max(days.max() * 1.25, 1)))
    ax_days.set_ylabel(f"Days per listing (out of {len(dates)})")
    ax_days.set_xlabel("Snapshot")
    ax_days.set_title("Mean days with a 1–2 night minimum", loc="left")
    bars = ax_counts.barh(["More days", "Same", "Fewer days"], counts,
                          color=[ORANGE, GRAY, BLUE])
    ax_counts.bar_label(bars, [f"{value:,.0f} ({value/n:.1%})" for value in counts], padding=4)
    ax_counts.invert_yaxis()
    ax_counts.set_xlim(0, counts.max() * 1.35)
    ax_counts.set_xlabel("Listings")
    ax_counts.set_title("Change per listing", loc="left")
    fig.suptitle(f"{city['name'].title()}: short-stay rules for the same check-in dates\n"
                 f"{dates[0]:%d %b}–{dates[-1]:%d %b %Y} · {n:,.0f} of {eligible:,.0f} with complete calendars\n"
                 "Listings lowered their published minimum from 3+ to 1–2 nights, with the same host and room type")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "short_stay_calendar.png")


def plot_qa_comparison(config: dict[str, Any]) -> None:
    """Đối chiếu cùng KPI trước và sau khi áp dụng quyết định QA."""
    city = config["city"]["main"]
    snapshots = sorted(city["snapshots"])
    audit = pd.read_csv(Path(config["paths"]["reports_dir"]) / "qa_kpi_comparison.csv")
    audit = audit.loc[audit["city"].eq(city["name"])]
    if audit.empty:
        return
    panels = [
        ("median_price", "Median nightly price", f"{city['currency']}/night", 1),
        ("avg_price", "Mean nightly price", f"{city['currency']}/night", 1),
        ("occupancy_rate", "Unavailable nights (90-day proxy)", "% of nights", 100),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True, layout="constrained")
    positions = list(range(len(snapshots)))
    for ax, (kpi, title, unit, scale) in zip(axes, panels):
        data = audit.loc[audit["kpi"].eq(kpi)].set_index("snapshot").reindex(snapshots)
        before, after = data["before"] * scale, data["after"] * scale
        for x, a, b in zip(positions, before, after):
            if pd.notna(a) and pd.notna(b):
                ax.plot([x - 0.1, x + 0.1], [a, b], color="#BBBBBB", zorder=1)
            if pd.isna(a) and pd.isna(b):
                ax.annotate("No data", (x, 0.08), xycoords=("data", "axes fraction"),
                            ha="center", fontsize=9, color="#555555")
        ax.scatter([x - 0.1 for x in positions], before, color="#0072B2",
                   marker="o", label="Before QA", zorder=2)
        ax.scatter([x + 0.1 for x in positions], after, color="#D55E00",
                   marker="D", label="After QA", zorder=2)
        ax.set_title(title, loc="left")
        ax.set_ylabel(unit)
        if kpi == "occupancy_rate":
            ax.set_ylim(0, 100)
    axes[0].legend(loc="best", ncols=2)
    axes[-1].set_xticks(positions, snapshots)
    axes[-1].set_xlim(-0.4, len(snapshots) - 0.6)
    axes[-1].set_xlabel("Snapshot")
    fig.suptitle(f"{city['name'].title()}: KPI sensitivity to QA decisions")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "qa_before_after.png")


def plot_price_by_room_type(config: dict[str, Any]) -> None:
    """Vẽ phân bố giá theo loại phòng, chỉ dùng snapshot mới nhất."""
    city = config["city"]["main"]
    snapshot = max(city["snapshots"])
    path = Path(config["paths"]["raw_dir"]) / city["name"] / snapshot
    qa_report = Path(config["paths"]["reports_dir"]) / "qa_report.csv"
    decisions = load_kpi_decisions(qa_report, city["name"], snapshot, "listings.csv.gz")
    if any(r.rule == "file_readable" and not r.passed for r in decisions):
        logger.warning("Không đọc được listings, bỏ qua boxplot giá.")
        return
    df = read_kpi_input(path / "listings.csv.gz", ["id", "room_type", "price"])
    df["room_type"] = df["room_type"].fillna("Unknown")
    price_factor = (config.get("qa") or {}).get("price_factor", 10.0)
    listings = filter_for_kpi(df, [r for r in decisions if r.rule != "price_range"])
    totals = listings["room_type"].value_counts()
    priced = filter_for_kpi(df, decisions, price_factor)
    prices = valid_prices(priced["price"])
    data = priced.loc[prices.index].assign(price=prices)
    if data.empty:
        logger.warning("Không có giá hợp lệ, bỏ qua boxplot giá theo loại phòng.")
        return
    counts = data["room_type"].value_counts()
    order = totals.index.tolist()
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.boxplot(
        data=data, x="room_type", y="price", order=order,
        color="#8cb9d9", fliersize=2, ax=ax,
    )
    # Thang log giúp nhìn rõ hộp và các ngoại lệ còn lại sau QA.
    ax.set_yscale("log")
    ax.set_title(f"{city['name'].title()}: price by room type ({snapshot})")
    ax.set_ylabel(f"Price ({city['currency']}/night, log scale)")
    ax.set_xlabel("Room type (prices used after QA / listings)")
    ax.set_xticks(range(len(order)), labels=[
        f"{room}\n{counts.get(room, 0):,} / {totals[room]:,}" for room in order
    ])
    fig.tight_layout()
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "price_by_room_type.png")


def plot_llm_results(config: dict[str, Any]) -> None:
    """Vẽ sentiment và số review khen/chê từng khía cạnh từ cache LLM."""
    from src.llm import DEFAULT_MODEL, PROMPT_VERSION

    df = pd.read_parquet(config["llm"]["cache_file"])
    required = {"model", "prompt_version", "review_id", "sentiment", "aspects_positive", "aspects_negative"}
    if not required.issubset(df.columns):
        logger.warning("Cache LLM thiếu cột cần thiết, bỏ qua biểu đồ LLM.")
        return
    model = config["llm"].get("model", DEFAULT_MODEL)
    df = df.loc[df["model"].eq(model) & df["prompt_version"].eq(PROMPT_VERSION)]
    if df.empty:
        logger.warning("Không có kết quả LLM cùng model/prompt hiện tại, bỏ qua biểu đồ LLM.")
        return
    df = df.drop_duplicates("review_id", keep="last")
    output_dir = Path(config["paths"]["figures_dir"])
    counts = df["sentiment"].map(LABEL_ALIASES).value_counts().reindex(
        LABELS, fill_value=0
    )
    fig, ax = plt.subplots(figsize=(7, 5))
    counts.plot.bar(ax=ax, color=["#55a868", "#e5ae38", "#c44e52"], rot=0)
    ax.set_title(f"LLM sentiment ({len(df)} reviews)")
    ax.set_xlabel("Sentiment")
    ax.set_ylabel("Number of reviews")
    save_figure(fig, output_dir / "llm_sentiment.png")

    # explode tách danh sách khía cạnh thành các dòng để đếm.
    aspects = pd.DataFrame({
        "Positive": df["aspects_positive"].explode().value_counts(),
        "Negative": df["aspects_negative"].explode().value_counts(),
    }).fillna(0)
    if aspects.empty:
        return
    aspects = aspects.loc[aspects.sum(axis=1).sort_values().index]
    aspects = aspects.rename(index={
        "accur": "Accuracy", "amen": "Amenities", "bldg": "Building",
        "checkin": "Check-in", "clean": "Cleanliness", "comfort": "Comfort",
        "decor": "Decor", "hood": "Neighbourhood", "host": "Host",
        "loc": "Location", "noise": "Noise", "space": "Space",
        "value": "Value", "view": "View",
    })
    fig, ax = plt.subplots(figsize=(10, 7))
    aspects.plot.barh(ax=ax, color=["#55a868", "#c44e52"])
    ax.set_title("LLM: positive and negative aspects")
    ax.set_xlabel("Number of reviews mentioning the aspect")
    ax.set_ylabel("Aspect")
    save_figure(fig, output_dir / "llm_aspects.png")


def run(config: dict[str, Any]) -> None:
    """Chạy các nhóm trong viz.groups; báo và bỏ qua nhóm thiếu file đầu vào."""
    sns.set_theme(style="whitegrid")
    plots = {
        "spatial": plot_spatial,
        "room_type_proportion": plot_room_type_proportion,
        "monthly_reviews": plot_monthly_reviews,
        "price_by_room_type": plot_price_by_room_type,
        "price_trend": plot_price_trend,
        "qa_comparison": plot_qa_comparison,
        "review_seasonality": plot_review_seasonality,
        "host_concentration": plot_host_concentration,
        "short_stay": plot_short_stay,
        "short_stay_calendar": plot_short_stay_calendar,
        "llm": plot_llm_results,
    }
    for group in config["viz"]["groups"]:
        plot = plots.get(group)
        if plot is None:
            logger.warning("Nhóm hình không hỗ trợ: %s", group)
            continue
        try:
            plot(config)
        except FileNotFoundError as exc:
            logger.warning("Bỏ qua nhóm %s vì thiếu file: %s", group, exc)
