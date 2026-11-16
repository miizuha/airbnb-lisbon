"""Vẽ bản đồ, xu hướng thời gian và kết quả LLM; lưu PNG, không mở cửa sổ."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import geopandas as gpd
import seaborn as sns
import matplotlib

from src.kpi import parse_price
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


def plot_price_by_room_type(config: dict[str, Any]) -> None:
    """Vẽ phân bố giá theo loại phòng, chỉ dùng snapshot mới nhất."""
    city = config["city"]["main"]
    snapshot = max(city["snapshots"])
    path = Path(config["paths"]["raw_dir"]) / city["name"] / snapshot
    df = pd.read_csv(path / "listings.csv.gz", usecols=["room_type", "price"])
    df["room_type"] = df["room_type"].fillna("Unknown")
    df["price"] = parse_price(df["price"])
    totals = df["room_type"].value_counts()
    data = df[df["price"] > 0]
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
    # Thang log giúp nhìn rõ hộp khi có giá rất cao; vẫn giữ các điểm ngoại lệ.
    ax.set_yscale("log")
    ax.set_title(f"{city['name'].title()}: price by room type ({snapshot})")
    ax.set_ylabel(f"Price ({city['currency']}/night, log scale)")
    ax.set_xlabel("Room type (valid price / total listings)")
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
            elif group == "llm":
                plot_llm_results(config)
            else:
                logger.warning("Nhóm hình không hỗ trợ: %s", group)
        except FileNotFoundError as exc:
            logger.warning("Bỏ qua nhóm %s vì thiếu file: %s", group, exc)
