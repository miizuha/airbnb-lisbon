"""Vẽ bản đồ, xu hướng thời gian và kết quả LLM; lưu PNG, không mở cửa sổ."""

from __future__ import annotations

import logging
import ast
import unicodedata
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


def _normalise_area(value: Any) -> str:
    """Chuẩn hoá tên khu vực để ghép listings với GeoJSON."""
    text = "" if pd.isna(value) else str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.casefold().split())


def plot_spatial(config: dict[str, Any]) -> None:
    """Vẽ choropleth giá trung vị theo khu vực ở snapshot mới nhất.

    Bản đồ tính trực tiếp từ listings đã qua các quyết định QA. Đây là bảng
    hỗ trợ diễn giải cho KPI giá, nên không tạo thêm một nhóm KPI thứ chín.
    """
    city = config["city"]["main"]
    snapshot = max(city["snapshots"])
    folder = Path(config["paths"]["raw_dir"]) / city["name"] / snapshot
    geo_path = folder / config["download"]["geojson"]
    listings_path = folder / "listings.csv.gz"
    qa_report = Path(config["paths"]["reports_dir"]) / "qa_report.csv"
    if not geo_path.is_file() or not listings_path.is_file():
        raise FileNotFoundError(geo_path if not geo_path.is_file() else listings_path)

    decisions = load_kpi_decisions(qa_report, city["name"], snapshot, "listings.csv.gz")
    listings = read_kpi_input(
        listings_path, ["id", "price", "neighbourhood_cleansed"]
    )
    listings = filter_for_kpi(
        listings, [rule for rule in decisions if rule.rule != "price_range"]
    )
    prices = valid_prices(listings["price"])
    data = listings.loc[prices.index, ["neighbourhood_cleansed"]].copy()
    data["price"] = prices
    data["area_key"] = data["neighbourhood_cleansed"].map(_normalise_area)
    summary = (
        data.dropna(subset=["area_key"])
        .groupby("area_key")
        .agg(median_price=("price", "median"), listing_count=("price", "size"))
        .reset_index()
    )
    # Các vùng có quá ít listing dễ tạo ra median cực đoan. Chỉ tô màu các
    # vùng có tối thiểu 20 giá hợp lệ, nhưng vẫn giữ tất cả polygons trên bản đồ.
    summary.loc[summary["listing_count"] < 20, "median_price"] = pd.NA

    geo = gpd.read_file(geo_path)
    geo["area_key"] = geo["neighbourhood"].map(_normalise_area)
    geo = geo.merge(summary, on="area_key", how="left")
    reports_dir = Path(config["paths"]["reports_dir"])
    reports_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(reports_dir / "neighbourhood_price_summary.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 8))
    geo.plot(
        column="median_price",
        cmap="YlOrRd",
        legend=True,
        edgecolor="white",
        linewidth=0.35,
        missing_kwds={"color": "#E6E6E6", "label": "<20 valid listings"},
        legend_kwds={"label": f"Median price ({city['currency']}/night)"},
        ax=ax,
    )
    covered = int(summary["median_price"].notna().sum())
    ax.set_title(
        f"{city['name'].title()}: neighbourhood median price ({snapshot})\n"
        f"{covered} areas with at least 20 valid listings"
    )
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
    pandemic_month = pd.Timestamp("2020-04-01")
    pandemic = data.loc[data["group"].eq(pandemic_month)]
    if not pandemic.empty:
        value = float(pandemic["value"].iloc[0])
        ax.axvline(pandemic_month, color="#D55E00", linestyle="--", linewidth=1.2, alpha=0.8)
        ax.annotate(
            f"04/2020: {value:,.0f}",
            xy=(pandemic_month, value),
            xytext=(10, 18),
            textcoords="offset points",
            color="#8C3D00",
            arrowprops={"arrowstyle": "->", "color": "#8C3D00"},
        )
    fig.autofmt_xdate()
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "temporal_review_activity.png")


def plot_price_trend(config: dict[str, Any]) -> None:
    """Vẽ giá trung vị và số listing qua các snapshot."""
    city = config["city"]["main"]
    snapshots = sorted(city["snapshots"])
    data = _read_kpis(config)
    values = data.loc[data["kpi"].isin(["median_price", "listing_count"])].pivot(
        index="snapshot", columns="kpi", values="value"
    ).reindex(snapshots)
    if values.empty:
        return
    dates = pd.to_datetime(snapshots)
    fig, (ax_price, ax_supply) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, layout="constrained")
    ax_price.plot(dates, values.get("median_price"), marker="o", color=BLUE, linewidth=2)
    ax_price.set_ylabel(f"Median price ({city['currency']}/night)")
    ax_price.set_title("Nightly price", loc="left")
    for date in dates[values["median_price"].isna()]:
        ax_price.annotate("No valid prices", (date, 0.08), xycoords=("data", "axes fraction"),
                          ha="center", fontsize=9, color="#555555")
    ax_supply.plot(dates, values.get("listing_count"), marker="o", color=ORANGE, linewidth=2)
    ax_supply.set_ylabel("Listings")
    ax_supply.set_title("Observed supply", loc="left")
    ax_supply.set_ylim(bottom=0)
    ax_supply.set_xticks(dates, snapshots)
    ax_supply.set_xlabel("Snapshot")
    fig.suptitle(f"{city['name'].title()}: price and observed supply after QA")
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
    """Vẽ tỷ trọng listing theo quy mô host tại snapshot mới nhất."""
    city = config["city"]["main"]
    data = _read_kpis(config)
    latest = data.loc[(data["snapshot"] == max(city["snapshots"])) & data["kpi"].eq("host_concentration")].copy()
    shares = latest.loc[latest["group"].str.startswith("listing_share:")].copy()
    if shares.empty:
        return
    shares["host_group"] = shares["group"].str.replace("listing_share:", "", regex=False)
    shares = shares.set_index("host_group").reindex(HOST_GROUPS)
    fig, ax = plt.subplots(figsize=(8, 5))
    bars = ax.bar(shares.index, shares["value"], color=ORANGE)
    ax.bar_label(bars, labels=[f"{v:.1%}" if pd.notna(v) else "" for v in shares["value"]], padding=3)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylim(0, 0.65)
    ax.set_xlabel("Listings per host")
    ax.set_ylabel("Share of listings")
    ax.set_title(f"{city['name'].title()}: supply concentration by host size")
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "host_concentration.png")


def plot_room_type_revenue(config: dict[str, Any]) -> None:
    """So sánh doanh thu ước tính 365 ngày theo loại hình ở snapshot mới nhất."""
    city = config["city"]["main"]
    data = _read_kpis(config)
    latest = data.loc[(data["snapshot"] == max(city["snapshots"])) & data["kpi"].eq("estimated_revenue_by_room_type")].copy()
    if latest.empty:
        return
    latest = latest.sort_values("value", ascending=False)
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(latest["group"], latest["value"], color=BLUE)
    ax.bar_label(bars, labels=[f"${v:,.0f}" for v in latest["value"]], padding=3)
    ax.set_ylabel("Median estimated revenue over 365 days (USD)")
    ax.set_xlabel("Room type")
    ax.set_title(f"{city['name'].title()}: estimated revenue by room type")
    ax.tick_params(axis="x", rotation=12)
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "room_type_revenue.png")


def plot_short_stay(config: dict[str, Any]) -> None:
    """Vẽ tỷ lệ listing công bố minimum nights từ 1 đến 2 đêm."""
    city = config["city"]["main"]
    data = _read_kpis(config)
    values = data.loc[data["kpi"].eq("short_stay_share")].set_index("snapshot").reindex(sorted(city["snapshots"]))
    if values.empty:
        return
    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.bar(values.index, values["value"], color=BLUE)
    ax.bar_label(bars, labels=[f"{v:.1%}" if pd.notna(v) else "" for v in values["value"]], padding=3)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.set_ylim(0, 0.85)
    ax.set_ylabel("Share of listings")
    ax.set_xlabel("Snapshot")
    ax.set_title(f"{city['name'].title()}: listings allowing 1–2 night stays")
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
    from src.llm import PROMPT_VERSION

    df = pd.read_parquet(config["llm"]["cache_file"])
    required = {"model", "prompt_version", "review_id", "sentiment", "aspects_positive", "aspects_negative"}
    if not required.issubset(df.columns):
        logger.warning("Cache LLM thiếu cột cần thiết, bỏ qua biểu đồ LLM.")
        return
    model = str(config["llm"].get("model", "")).strip()
    if not model:
        logger.warning("Thiếu llm.model trong config, bỏ qua biểu đồ LLM.")
        return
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
    ax.set_title(f"LLM sentiment ({len(df):,} reviews)")
    ax.set_xlabel("Sentiment")
    ax.set_ylabel("Number of reviews")
    save_figure(fig, output_dir / "llm_sentiment.png")

    # explode tách danh sách khía cạnh thành các dòng để đếm.
    positive = df["aspects_positive"].map(_parse_aspects).explode().dropna().value_counts()
    negative = df["aspects_negative"].map(_parse_aspects).explode().dropna().value_counts()
    aspects = pd.DataFrame({"Positive": positive, "Negative": negative}).fillna(0)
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



def _parse_aspects(value: Any) -> list[str]:
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if hasattr(value, "tolist"):
        converted = value.tolist()
        return converted if isinstance(converted, list) else []
    if value is None or (isinstance(value, str) and not value.strip()):
        return []
    try:
        parsed = ast.literal_eval(str(value))
        return parsed if isinstance(parsed, list) else []
    except (ValueError, SyntaxError):
        return []


def plot_review_analysis(config: dict[str, Any]) -> None:
    """Tạo dashboard tương thích cho các lời gọi cũ của nhóm hình review."""
    baseline_path = Path(config["paths"]["reports_dir"]) / "baseline_results.parquet"
    llm_path = Path(config["llm"]["cache_file"])
    if not baseline_path.is_file():
        logger.warning("Thiếu baseline_results.parquet, bỏ qua biểu đồ review.")
        return
    baseline = pd.read_parquet(baseline_path)
    baseline_counts = baseline["predicted_label"].value_counts()
    llm = pd.read_parquet(llm_path) if llm_path.is_file() else pd.DataFrame()
    if not llm.empty and "review_id" in llm.columns:
        llm = llm.drop_duplicates("review_id", keep="last")
        llm_sentiment = llm["sentiment"].map(LABEL_ALIASES).fillna(llm["sentiment"])
        llm_counts = llm_sentiment.value_counts().reindex(LABELS, fill_value=0)
    else:
        llm_counts = pd.Series(0, index=LABELS, dtype="int64")

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    axes[0, 0].bar(
        list(LABELS),
        [baseline_counts.get(label, 0) for label in LABELS],
        color=["#55a868", "#e5ae38", "#c44e52"],
    )
    axes[0, 0].set_title(f"Baseline labels ({len(baseline):,} reviews)", loc="left")
    axes[0, 0].set_ylabel("Reviews")
    axes[0, 0].set_xlabel("Predicted label")

    axes[0, 1].bar(
        list(LABELS), llm_counts.tolist(),
        color=["#55a868", "#e5ae38", "#c44e52"],
    )
    axes[0, 1].set_title(f"LLM sentiment ({len(llm):,} completed)", loc="left")
    axes[0, 1].set_ylabel("Reviews")
    axes[0, 1].set_xlabel("Sentiment")

    if not llm.empty:
        positive = llm["aspects_positive"].map(_parse_aspects).explode().dropna().value_counts()
        negative = llm["aspects_negative"].map(_parse_aspects).explode().dropna().value_counts()
        aspects = pd.DataFrame({"Positive": positive, "Negative": negative}).fillna(0)
        aspects = aspects.sort_values(["Positive", "Negative"]).tail(8)
        aspects = aspects.rename(index={
            "amen": "Amenities", "checkin": "Check-in", "clean": "Cleanliness",
            "comfort": "Comfort", "hood": "Neighbourhood", "host": "Host",
            "loc": "Location", "noise": "Noise", "space": "Space",
            "view": "View", "bldg": "Building", "decor": "Decor",
            "value": "Value", "accur": "Accuracy",
        })
    else:
        aspects = pd.DataFrame(columns=["Positive", "Negative"])
    if not aspects.empty:
        aspects.plot.barh(
            ax=axes[1, 0], color=["#55a868", "#c44e52"],
            title="LLM aspects in completed cache",
        )
        axes[1, 0].set_xlabel("Reviews mentioning aspect")
        axes[1, 0].set_ylabel("Aspect")
    else:
        axes[1, 0].text(0.5, 0.5, "No completed LLM aspects", ha="center", va="center")
        axes[1, 0].set_axis_off()

    evaluation = Path(config["paths"]["reports_dir"]) / "evaluation_report.csv"
    scores = pd.read_csv(evaluation).set_index("method") if evaluation.is_file() else pd.DataFrame()
    lines = [
        "Review pipeline status",
        f"Baseline coverage: {len(baseline) / len(baseline):.1%}" if len(baseline) else "Baseline coverage: n/a",
        f"LLM cache coverage: {len(llm) / len(baseline):.1%}" if len(baseline) else "LLM cache coverage: n/a",
    ]
    if not scores.empty and {"llm", "baseline"}.issubset(scores.index):
        lines.extend([
            f"LLM hand-label accuracy: {scores.loc['llm', 'accuracy']:.1%}",
            f"Baseline hand-label accuracy: {scores.loc['baseline', 'accuracy']:.1%}",
            f"LLM macro F1: {scores.loc['llm', 'f1']:.1%}",
            f"Baseline macro F1: {scores.loc['baseline', 'f1']:.1%}",
        ])
    axes[1, 1].axis("off")
    axes[1, 1].text(0.02, 0.95, "\n".join(lines), va="top", fontsize=11)
    fig.suptitle("Lisbon review analysis: baseline versus LLM", fontsize=14)
    save_figure(fig, Path(config["paths"]["figures_dir"]) / "review_analysis_baseline_llm.png")

def run(config: dict[str, Any]) -> None:
    """Chạy các nhóm trong viz.groups; báo và bỏ qua nhóm thiếu file đầu vào."""
    sns.set_theme(style="whitegrid")
    plots = {
        "spatial": plot_spatial,
        "spatial_price": plot_spatial,
        "room_type_proportion": plot_room_type_proportion,
        "monthly_reviews": plot_monthly_reviews,
        "room_type_revenue": plot_room_type_revenue,
        "price_trend": plot_price_trend,
        "host_concentration": plot_host_concentration,
        "short_stay": plot_short_stay,
        "price_by_room_type": plot_price_by_room_type,
        "llm_results": plot_llm_results,
        "review_analysis": plot_review_analysis,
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
