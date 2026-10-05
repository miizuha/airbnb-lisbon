"""Tải dữ liệu snapshot của Inside Airbnb cho main city và control city.

Cấu trúc URL của Inside Airbnb (chuẩn cũ, trước ~07/2024):
    {base_url}/{snapshot}/data/listings.csv.gz
    {base_url}/{snapshot}/data/calendar.csv.gz
    {base_url}/{snapshot}/data/reviews.csv.gz
    {base_url}/{snapshot}/visualisations/neighbourhoods.geojson

Chuẩn mới (sau ~07/2024) đặt file trực tiếp:
    {base_url}/{snapshot}/listings.csv.gz ...

TODO (member phụ trách download):
    - Kiểm tra URL thực tế của từng snapshot trên insideairbnb.com rồi chọn đúng chuẩn.
    - Lưu file vào data/raw/<city>/<snapshot>/<file> — KHÔNG BAO GIỜ sửa file gốc.
    - Nếu file đã tồn tại thì bỏ qua (idempotent) để chạy lại không tốn băng thông.
    - Với control city: chỉ cần đủ dữ liệu tính KPI tổng hợp.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

# Chuẩn đường dẫn trên server Inside Airbnb
_DATA_SUBPATH_LEGACY = "data/{table}"
_DATA_SUBPATH_NEW = "{table}"
_GEOJSON_SUBPATH = "visualisations/neighbourhoods.geojson"

_CHUNK_SIZE = 1024 * 1024  # 1 MB mỗi lần đọc khi stream

def working_url(candidates: list[str], timeout: int = 15) -> str:
    if not candidates:
        raise ValueError
    errors = []
    for url in candidates:
        try:
            with requests.head(
                url,
                allow_redirects=True,
                timeout=timeout,
            ) as response:
                status = response.status_code
                if status == 200:
                    return url
            if status in (405, 501):
                with requests.get(
                    url,
                    allow_redirects=True,
                    timeout=timeout,
                    stream=True,
                    headers={"Range": "bytes=0-0"},
                ) as response:
                    status = response.status_code
                    if status in (200, 206):
                        return url
            errors.append(f"{url}: HTTP {status}")
        except requests.RequestException as exc:
            errors.append(f"{url}: {exc}")
    raise RuntimeError("Không có URL nào hoạt động:\n  " + "\n  ".join(errors))

def build_urls(base_url: str, snapshot: str, tables: list[str], geojson_name: str) -> dict[str, str]:
    """Dựng dict {tên file lưu: URL tải} cho một snapshot.

    Args:
        base_url: URL gốc của thành phố (ví dụ https://data.insideairbnb.com/.../lisbon).
        snapshot: Mốc snapshot dạng "YYYY-MM-DD".
        tables: Danh sách các bảng, ví dụ ["listings.csv.gz", ...].
        geojson_name: Tên file geojson ("neighbourhoods.geojson").

    Returns:
        Dict map tên file -> URL đầy đủ.

    TODO: Kiểm tra cả 2 chuẩn đường dẫn (legacy và mới) bằng HEAD request
          rồi trả về URL hoạt động.
    """
    root = f"{base_url.rstrip('/')}/{snapshot}"
    urls = {}
    for table in tables:
        candidates = [
            f"{root}/{_DATA_SUBPATH_LEGACY.format(table=table)}",
            f"{root}/{_DATA_SUBPATH_NEW.format(table=table)}",
            f"{root}/visualisations/{table}",
        ]
        urls[table] = working_url(candidates)
    geojson_path = _GEOJSON_SUBPATH.format(
        geojson_name=geojson_name
    )
    urls[geojson_name] = working_url([
        f"{root}/{geojson_path}",
        f"{root}/{geojson_name}",
    ])
    return urls

def download_file(url: str, dest: Path, timeout: int = 120, max_retries: int = 3) -> Path:
    """Tải một file về đích, có retry và skip nếu đã tồn tại.

    Args:
        url: URL đầy đủ của file cần tải.
        dest: Đường dẫn file đích (sẽ tự tạo thư mục cha).
        timeout: Timeout (giây) cho mỗi request.
        max_retries: Số lần thử lại tối đa khi lỗi mạng.

    Returns:
        Đường dẫn file đã tải.

    Raises:
        RuntimeError: Nếu tải thấtbai sau tất cả các lần thử.

    TODO: Thêm kiểm tra kích thước file (Content-Length) và log tiến độ.
    """
    if dest.is_file():
        logger.info("Đã tồn tại, bỏ qua: %s", dest)
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    for attempt in range(1, max_retries + 1):
        try:
            with requests.get(url, stream=True, timeout=timeout) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=_CHUNK_SIZE):
                        if chunk:
                            f.write(chunk)
            tmp.replace(dest)
            logger.info("Đã tải: %s -> %s", url, dest)
            return dest
        except requests.RequestException as exc:
            logger.warning("Lần thử %d/%d thất bại khi tải %s: %s", attempt, max_retries, url, exc)
            time.sleep(2 * attempt)  # backoff tuyến tính đơn giản

    raise RuntimeError(f"Tải thất bại sau {max_retries} lần thử: {url}")


def run(config: dict[str, Any]) -> None:
    """Chạy bước tải dữ liệu cho cả main city và control city.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách download): vòng lặp qua từng thành phố + snapshot,
          dựng URL, gọi download_file và lưu vào data/raw/<city>/<snapshot>/.
    """
    logger.info("Bước tải dữ liệu — TODO: triển khai đầy đủ.")
    raise NotImplementedError("TODO: download.run() chưa được triển khai.")
