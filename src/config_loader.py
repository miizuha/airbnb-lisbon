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
import re # thêm import re để kiểm tra định dạng snapshot
from datetime import datetime # thêm import datetime để kiểm tra định dạng ngày tháng
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)

# Các trường bắt buộc ở mức đỉnh (top-level) của file cấu hình
REQUIRED_TOP_KEYS = ("project", "paths", "city", "download", "qa", "kpi", "llm", "evaluate", "viz")
REQUIRED_PATH_KEYS = ("raw_dir", "processed_dir", "samples_dir", "figures_dir", "reports_dir") # Các trường bắt buộc trong section paths
EXPECTED_NUM_SNAPSHOTS = 4  
_SNAPSHOT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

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
    # Mỗi section phải là mapping, để các bước sau dùng .get / [] an toàn
    for key in REQUIRED_TOP_KEYS:
        if not isinstance(config[key], dict):
            raise ConfigError(
                f"Section [{key}] phải là một mapping, hiện là {type(config[key]).__name__}."
            )

    _validate(config, config_path)

    logger.info("Đã nạp cấu hình từ %s (project='%s').", config_path, config["project"]["name"])
    return config

# hàm _get để lấy giá trị từ section và kiểm tra tính hợp lệ
def _get(section: dict, key: str, where: str, expected: type | tuple = object) -> Any:
    """Lấy section[key]; báo ConfigError nếu thiếu, rỗng hoặc sai kiểu."""
    name = f"{where}.{key}" # Tạo tên đầy đủ của khoá để hiển thị trong thông báo lỗi
    if key not in section: # Nếu như khóa không tồn tại trong section, raise lỗi ConfigError với thông báo thiếu khoá
        raise ConfigError(f"Thiếu khoá bắt buộc: '{name}'")
    value = section[key] # Lấy giá trị của khoá từ section
    if value is None or value == "" or value == []: # Nếu như giá trị của khoá là None, rỗng hoặc là một list rỗng, raise lỗi ConfigError với thông báo khoá đang rỗng
        raise ConfigError(f"Khoá '{name}' đang rỗng")
    if not isinstance(value, expected): # Nếu như giá trị của khoá không phải là kiểu dữ liệu mong đợi, raise lỗi ConfigError với thông báo sai kiểu
        raise ConfigError(
            f"Khoá '{name}' sai kiểu: cần {expected}, hiện là {type(value).__name__}"
        )
    return value # Trả về giá trị của khoá nếu như tất cả các kiểm tra đều hợp lệ

# hàm _check_tables để kiểm tra danh sách các bảng có hợp lệ hay không
def _check_tables(tables: list, where: str) -> None:
    for table in tables: # Kiểm tra từng bảng trong danh sách tables
        if not isinstance(table, str) or not table.endswith(".csv.gz"): # nếu như bảng không phải là một chuỗi hoặc không kết thúc bằng ".csv.gz", raise lỗi ConfigError với thông báo tên bảng không hợp lệ
            raise ConfigError(f"'{where}' chứa tên bảng không hợp lệ: {table!r}")

# hàm _check_city để kiểm tra một khối thành phố (main hoặc control)
def _check_city(city: Any, where: str) -> None:
    """Kiểm tra một khối thành phố (main hoặc control)."""
    if not isinstance(city, dict): # nếu không phải là một dict, raise lỗi ConfigError với thông báo section phải là một mapping
        raise ConfigError(f"Section [{where}] phải là một mapping.")
    _get(city, "name", where, str) # dùng hàm _get để lấy giá trị của khoá "name" trong city, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError

    # sử dụng hàm _get để lấy giá trị của khoá "base_url" trong city, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    base_url = _get(city, "base_url", where, str)
    if not base_url.startswith(("http://", "https://")):
        raise ConfigError(f"'{where}.base_url' phải bắt đầu bằng http:// hoặc https://")

    # sử dụng hàm _get để lấy giá trị của khoá "snapshots" trong city, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    snapshots = _get(city, "snapshots", where, list)
    for snap in snapshots: # Kiểm tra từng snapshot trong danh sách snapshots
        if not isinstance(snap, str) or not _SNAPSHOT_RE.match(snap): # nếu như snap không phải là một chuỗi hoặc không khớp với định dạng "YYYY-MM-DD", raise lỗi ConfigError với thông báo snap không đúng định dạng
            raise ConfigError(
                f"'{where}.snapshots' có giá trị {snap!r} không đúng dạng 'YYYY-MM-DD' "
                "(nhớ đặt trong dấu nháy kép)."
            )
        try:
            datetime.strptime(snap, "%Y-%m-%d") # Kiểm tra xem snap có phải là một ngày hợp lệ hay không, nếu không sẽ raise lỗi ConfigError với thông báo snap có ngày không tồn tại
        except ValueError:
            raise ConfigError(f"'{where}.snapshots' có ngày không tồn tại: {snap!r}") # nếu snap không phải là một ngày hợp lệ, raise lỗi ConfigError với thông báo snap có ngày không tồn tại
    if len(set(snapshots)) != len(snapshots): # nếu như số lượng snapshot không bằng số lượng snapshot duy nhất, raise lỗi ConfigError với thông báo có mốc bị trùng
        raise ConfigError(f"'{where}.snapshots' có mốc bị trùng.")
    if len(snapshots) != EXPECTED_NUM_SNAPSHOTS: # nếu như số lượng snapshot không bằng số lượng snapshot mong đợi, log một cảnh báo với thông báo có số lượng mốc khác với đề bài mặc định
        logger.warning(
            "'%s.snapshots' có %d mốc (đề bài mặc định %d).",
            where, len(snapshots), EXPECTED_NUM_SNAPSHOTS,
        )

    if "tables" in city:  # tuỳ chọn: ghi đè danh sách bảng cho thành phố này
        _check_tables(_get(city, "tables", where, list), f"{where}.tables")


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
    project = config["project"] # Lấy section project từ config
    _get(project, "name", "project", str) # Kiểm tra khoá name trong project, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    seed = _get(project, "seed", "project", int) # Kiểm tra khoá seed trong project, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    if isinstance(seed, bool): # Nếu seed là kiểu bool, raise lỗi ConfigError với thông báo seed phải là số nguyên, không phải true/false
        raise ConfigError("'project.seed' phải là số nguyên, không phải true/false.")

     # --- paths ---
    paths = config["paths"] # Lấy section path từ config
    for key in REQUIRED_PATH_KEYS: # Kiểm tra từng khoá trong REQUIRED_PATH_KEYS, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
        _get(paths, key, "paths", str)
    if len({paths[key] for key in REQUIRED_PATH_KEYS}) != len(REQUIRED_PATH_KEYS): # Nếu số lượng đường dẫn duy nhất không bằng số lượng đường dẫn bắt buộc, raise lỗi ConfigError với thông báo các đường dẫn trong paths không được trùng nhau
        raise ConfigError("Các đường dẫn trong [paths] không được trùng nhau.")

    # --- city ---
    city = config["city"]
    main = city.get("main")
    if main is None:
        raise ConfigError("Thiếu section [city.main].")
    _check_city(main, "city.main")

    control = city.get("control")
    if control is not None:
        _check_city(control, "city.control")
        if control["name"] == main["name"]:
            raise ConfigError("Main city và control city không được trùng tên.")

    # --- download ---
    dl = config["download"] # Lấy section download từ config
    _check_tables(_get(dl, "tables", "download", list), "download.tables") # Kiểm tra danh sách các bảng trong download.tables, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    _get(dl, "geojson", "download", str) # Kiểm tra khoá geojson trong download, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    _get(dl, "timeout_seconds", "download", (int, float)) # Kiểm tra khoá timeout_seconds trong download, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
    _get(dl, "max_retries", "download", int) # Kiểm tra khoá max_retries trong download, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError


    # --- llm ---
    _get(config["llm"], "model", "llm", str) # Kiểm tra khoá model trong llm, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError

    # --- evaluate ---
    _get(config["evaluate"], "hand_labels_file", "evaluate", str) # Kiểm tra khoá hand_labels_file trong evaluate, nếu không tồn tại hoặc sai kiểu sẽ raise lỗi ConfigError
