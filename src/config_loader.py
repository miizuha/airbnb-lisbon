"""Đọc và kiểm tra (validate) file cấu hình YAML của pipeline.

Module này chịu trách nhiệm:
    - Đọc file YAML (ví dụ: configs/bangkok.yaml).
    - Kiểm tra các trường bắt buộc tồn tại và đúng định dạng.
    - Trả về một dict cấu hình đã "chuẩn hoá" để các module khác dùng.

TODO (member phụ trách config): bổ sung kiểm tra chặt chẽ hơn nếu cần
     (ví dụ: snapshot phải là chuỗi "YYYY-MM", đường dẫn không trùng nhau...).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Các trường bắt buộc ở mức đỉnh (top-level) của file cấu hình
REQUIRED_TOP_KEYS = ("project", "paths", "city", "download", "qa", "kpi", "llm", "evaluate", "viz")


class ConfigError(Exception):
    """Lỗi raised khi file cấu hình thiếu trường hoặc sai định dạng."""


def load_config(path: str | Path) -> dict[str, Any]:
    """Đọc file cấu hình YAML và kiểm tra tính hợp lệ.

    Args:
        path: Đường dẫn tới file YAML (ví dụ: configs/bangkok.yaml).

    Returns:
        Dict cấu hình đã kiểm tra.

    Raises:
        ConfigError: Nếu file không tồn tại, không parse được YAML,
            hoặc thiếu các trường bắt buộc.

    TODO: Sau khi kiểm tra xong, có thể chuẩn hoá đường dẫn thành tuyệt đối
          để các module không phải tự resolve.
    """
    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigError(f"Không tìm thấy file cấu hình: {config_path}")

    try:
        with config_path.open("r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Lỗi parse YAML trong {config_path}: {exc}") from exc

    if not isinstance(config, dict):
        raise ConfigError(f"File cấu hình {config_path} phải chứa một mapping YAML.")

    missing = [key for key in REQUIRED_TOP_KEYS if key not in config]
    if missing:
        raise ConfigError(f"File cấu hình thiếu các trường bắt buộc: {', '.join(missing)}")

    # Kiểm tra các trường con quan trọng
    _validate(config, config_path)

    logger.info("Đã nạp cấu hình từ %s (project='%s').", config_path, config["project"].get("name"))
    return config


def _validate(config: dict[str, Any], config_path: Path) -> None:
    """Kiểm tra các trường con quan trọng của cấu hình.

    Args:
        config: Dict cấu hình đã parse.
        config_path: Đường dẫn file (chỉ để hiển thị thông báo lỗi).

    Raises:
        ConfigError: Nếu một trường con bắt buộc bị thiếu hoặc sai.

    TODO: Bổ sung các luật kiểm tra riêng cho từng section
          (paths, city.main, city.control, download, llm, evaluate...).
    """
    # --- project ---
    if "name" not in config["project"] or "seed" not in config["project"]:
        raise ConfigError("Section [project] phải có 'name' và 'seed'.")

    # --- city ---
    for slot in ("main", "control"):
        city = config["city"].get(slot)
        if not isinstance(city, dict) or "name" not in city or "snapshots" not in city:
            raise ConfigError(f"Section [city.{slot}] phải có 'name' và 'snapshots'.")

    # --- llm ---
    if "model" not in config["llm"]:
        raise ConfigError("Section [llm] phải có 'model'.")

    # --- evaluate ---
    if "hand_labels_file" not in config["evaluate"]:
        raise ConfigError("Section [evaluate] phải có 'hand_labels_file'.")
