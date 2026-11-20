"""Vẽ bản đồ, xu hướng thời gian và kết quả LLM; lưu PNG, không mở cửa sổ."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import geopandas as gpd
import seaborn as sns
import matplotlib

from src.kpi import valid_prices
from src.qa import filter_for_kpi, load_kpi_decisions, read_kpi_input
from src.sentiment import LABEL_ALIASES, LABELS

# Chạy không cần màn hình (server/CI) trước khi import pyplot
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger(__name__)


def save_figure(fig: Any, path: str | Path) -> None:
    """Tạo thư mục, lưu hình ở 150 dpi rồi đóng để giải phóng bộ nhớ."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("Đã lưu hình: %s", path)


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
    data = pd.read_csv(Path(config["paths"]["processed_dir"]) / f"kpi_{city['name']}.csv")
    metrics = ["median_price", "price_p75", "price_p90", "price_iqr",
               "price_index_vs_first_snapshot"]
    data = data.loc[data["kpi"].isin(metrics)]
    values = data.pivot(index="snapshot", columns="kpi", values="value").reindex(
        index=snapshots, columns=metrics
    )
    if not values.notna().any().any():
        logger.warning("Không có giá hợp lệ, bỏ qua hình xu hướng giá.")
        return

    dates = pd.to_datetime(snapshots)
    fig, (ax_price, ax_iqr, ax_index) = plt.subplots(
        3, 1, figsize=(10, 8), sharex=True, layout="constrained",
        gridspec_kw={"height_ratios": [2, 1, 1]},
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
    ax_index.set_xlabel(f"Snapshot ({snapshots[0]} = 100)")
    ax_index.set_xticks(dates, snapshots)
    for date in dates[values["median_price"].isna()]:
        ax_price.annotate("No valid prices", (date, 0.07), xycoords=("data", "axes fraction"),
                          ha="center", fontsize=9, color="#555555")
    fig.suptitle(f"{city['name'].title()}: nightly price distribution after QA")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "temporal_price_distribution.png")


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
    df = pd.read_parquet(config["llm"]["cache_file"])
    if df.empty:
        logger.warning("Cache LLM rỗng, bỏ qua biểu đồ LLM.")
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
    for group in config["viz"]["groups"]:
        try:
            if group == "spatial":
                plot_spatial(config)
            elif group == "room_type_proportion":
                plot_room_type_proportion(config)
            elif group == "monthly_reviews":
                plot_monthly_reviews(config)
            elif group == "price_by_room_type":
                plot_price_by_room_type(config)
            elif group == "price_trend":
                plot_price_trend(config)
            elif group == "qa_comparison":
                plot_qa_comparison(config)
            elif group == "llm":
                plot_llm_results(config)
            else:
                logger.warning("Nhóm hình không hỗ trợ: %s", group)
        except FileNotFoundError as exc:
            logger.warning("Bỏ qua nhóm %s vì thiếu file: %s", group, exc)
