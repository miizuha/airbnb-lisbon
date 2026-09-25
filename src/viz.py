"""Trực quan hoá: vẽ 4 nhóm hình từ kết quả pipeline.

4 nhóm hình (theo config viz.groups):
    - spatial    : bản đồ giá/KPI theo khu vực (geopandas + neighbourhoods.geojson).
    - temporal   : xu hướng theo snapshot/tháng (giá, số listing, review...).
    - comparison : so sánh main city vs control city (các KPI tổng hợp).
    - llm        : kết quả phân tích review bằng LLM (phân bố sentiment,
                  các khía cạnh được nhắc tới, so sánh với baseline...).

Mọi hình được lưu vào figures/ (không show màn hình để chạy headless).

TODO (member phụ tranh viz):
    - Dùng matplotlib + geopandas; cố định style (seaborn) cho đồng bộ.
    - Đặt tên file có ý nghĩa: figures/<group>_<nội_dung>.png (dpi >= 150).
    - Mọi bước chọn màu/mẫu ngẫu nhiên đều dùng seed từ config.
"""

from __future__ import annotations

import logging
from typing import Any

import matplotlib

# Chạy không cần màn hình (server/CI) trước khi import pyplot
matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

logger = logging.getLogger(__name__)

# Đặt seed matplotlib để tái lập được
plt.rcParams["figure.dpi"] = 150


def save_figure(fig: Any, path: str) -> None:
    """Lưu một figure xuống figures/ rồi đóng để giải phóng bộ nhớ.

    Args:
        fig: Đối tượng matplotlib Figure.
        path: Đường dẫn file đích (ví dụ "figures/spatial_median_price.png").
    """
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    logger.info("Đã lưu hình: %s", path)


def plot_spatial(config: dict[str, Any]) -> None:
    """Vẽ các hình không gian (bản đồ theo khu vực).

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách viz): dùng geopandas đọc neighbourhoods.geojson,
          join với KPI theo neighbourhood_cleansed rồi vẽ choropleth.
    """
    raise NotImplementedError("TODO: plot_spatial() chưa được triển khai.")


def plot_temporal(config: dict[str, Any]) -> None:
    """Vẽ các hình thời gian (xu hướng theo snapshot/tháng).

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách viz): line chart giá trung vị, số listing,
          số review theo tháng từ các file KPI trong data/processed/.
    """
    raise NotImplementedError("TODO: plot_temporal() chưa được triển khai.")


def plot_comparison(config: dict[str, Any]) -> None:
    """Vẽ các hình so sánh main city vs control city.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách viz): grouped bar/line so sánh KPI tổng hợp
          của 2 thành phố qua 4 snapshot.
    """
    raise NotImplementedError("TODO: plot_comparison() chưa được triển khai.")


def plot_llm_results(config: dict[str, Any]) -> None:
    """Vẽ các hình về kết quả phân tích LLM (và so với baseline).

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách viz): phân bố sentiment, tần suất khía cạnh,
          so sánh chỉ số LLM vs baseline từ reports/evaluation_report.csv.
    """
    raise NotImplementedError("TODO: plot_llm_results() chưa được triển khai.")


def run(config: dict[str, Any]) -> None:
    """Vẽ tất cả các nhóm hình đã bật trong config viz.groups.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách viz): gọi các hàm plot_* theo config,
          bắt NotImplementedError để bỏ qua nhóm chưa hoàn thiện.
    """
    logger.info("Bước trực quan hoá — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: viz.run() chưa được triển khai.")
