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

import csv
import gzip
import json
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
# Cột khoá tối thiểu của từng bảng. Đối chiếu với header thật của file tải về
# và chỉnh lại nếu cần (đây là bước khảo sát dữ liệu của nhóm).
_KEY_COLUMNS: dict[str, set[str]] = { # danh sách các cột khoá tối thiểu của từng bảng
    "listings.csv.gz": {"id", "neighbourhood_cleansed", "price"},
    "calendar.csv.gz": {"listing_id", "date", "available"},
    "reviews.csv.gz": {"listing_id", "id", "date", "comments"},
}
def working_url(candidates: list[str], timeout: int = 5) -> str:
    if not candidates: # nếu danh sách candidates rỗng, raise ValueError với thông báo "Danh sách URL ứng viên rỗng"
        raise ValueError("Danh sách URL ứng viên rỗng")
    errors: list[str] = [] # danh sách lưu trữ các lỗi khi kiểm tra từng URL
    for url in candidates:
        try:
            with requests.head(url, allow_redirects=True, timeout=timeout) as response: # gửi request HEAD đến URL để kiểm tra trạng thái
                status = response.status_code
            if status == 200: # nếu trạng thái là 200 (OK), return URL đó
                return url
            if status in (403, 405, 501): # nếu trạng thái là 403, 405 hoặc 501, thử gửi request GET với Range bytes=0-0 để kiểm tra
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
        except requests.RequestException as exc: # nếu có lỗi mạng xảy ra khi kiểm tra URL, lưu thông báo lỗi vào danh sách errors
            errors.append(f"{url}: {exc}")
    raise RuntimeError("Không URL nào hoạt động:\n  " + "\n  ".join(errors))

def build_urls(base_url: str, snapshot: str, tables: list[str], geojson_name: str) -> dict[str, str]:
    """Dựng dict {tên file lưu: URL tải} cho một snapshot.

    Args:
        base_url: URL gốc của thành phố (ví dụ https://data.insideairbnb.com/.../bangkok).
        snapshot: Mốc snapshot dạng "YYYY-MM".
        tables: Danh sách các bảng, ví dụ ["listings.csv.gz", ...].
        geojson_name: Tên file geojson ("neighbourhoods.geojson").

    Returns:
        Dict map tên file -> URL đầy đủ.

    TODO: Kiểm tra cả 2 chuẩn đường dẫn (legacy và mới) bằng HEAD request
          rồi trả về URL hoạt động.
    """
    root = f"{base_url.rstrip('/')}/{snapshot}"
    urls: dict[str, str] = {}
    for table in tables:
        urls[table] = working_url([
            f"{root}/{_DATA_SUBPATH_LEGACY.format(table=table)}",
            f"{root}/{_DATA_SUBPATH_NEW.format(table=table)}",
        ])
    if geojson_name:
        urls[geojson_name] = working_url([
            f"{root}/{_GEOJSON_SUBPATH.format(geojson_name=geojson_name)}",
            f"{root}/{geojson_name}",
        ])
    return urls

def _has(path: Path) -> bool: # kiểm tra xem file đã tồn tại và không rỗng
    """True nếu file tồn tại và không rỗng."""
    return path.is_file() and path.stat().st_size > 0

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
    if _has(dest):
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
        except (requests.RequestException, OSError) as exc:
            logger.warning(
                "Lần thử %d/%d thất bại khi tải %s: %s", attempt, max_retries, url, exc
            )
            if attempt < max_retries:
                time.sleep(2 * attempt)  # backoff tuyến tính đơn giản
 
    tmp.unlink(missing_ok=True)  # không để lại file .part dở dang
    raise RuntimeError(f"Tải thất bại sau {max_retries} lần thử: {url}")

def verify_file(path: Path) -> str | None: # hàm kiểm tra file đã tải về: tồn tại, đọc được, có cột khoá
    """Kiểm tra một file đã tải: tồn tại, đọc được, có cột khoá.
 
    Chỉ đọc phần header nên chạy nhanh kể cả với calendar.csv.gz.
    Để chắc file không bị cắt cụt, có thể chạy thêm `gzip -t <file>`.
 
    Returns:
        None nếu file ổn, ngược lại là chuỗi mô tả lỗi.
    """
    if not _has(path): # nếu file không tồn tại hoặc rỗng, return thông báo lỗi
        return "không tồn tại hoặc rỗng"
    try:
        if path.name.endswith(".csv.gz"): # nếu file là csv.gz, mở file bằng gzip và đọc header
            with gzip.open(path, "rt", encoding="utf-8", newline="") as f: # mở file gzip ở chế độ text
                header = next(csv.reader(f), None)
            if not header: # nếu không đọc được header, return thông báo lỗi
                return "không có header"
            missing = _KEY_COLUMNS.get(path.name, set()) - set(header)
            if missing: # nếu có cột khoá thiếu, return thông báo lỗi với danh sách cột khoá thiếu
                return f"thiếu cột khoá: {sorted(missing)}"
        elif path.suffix == ".geojson": # nếu file là geojson, mở file và đọc dữ liệu json
            with path.open(encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not data.get("features"):
                return "geojson không có features"
    except (OSError, EOFError, gzip.BadGzipFile, UnicodeDecodeError,
            json.JSONDecodeError, csv.Error) as exc: # nếu có lỗi khi đọc file, return thông báo lỗi với chi tiết ngoại lệ
        return f"không đọc được: {exc}"
    return None

def run(config: dict[str, Any]) -> None:
    """Chạy bước tải dữ liệu cho cả main city và control city.

    Args:
        config: Dict cấu hình đã qua load_config().

    TODO (member phụ trách download): vòng lặp qua từng thành phố + snapshot,
          dựng URL, gọi download_file và lưu vào data/raw/<city>/<snapshot>/.
    """
    dl = config["download"] # lấy cấu hình download từ config
    raw_dir = Path(config["paths"]["raw_dir"]) # lấy đường dẫn thư mục raw từ config
    failures: list[str] = [] # danh sách lưu trữ các lỗi xảy ra trong quá trình tải dữ liệu
 
    for role in ("main", "control"): # vòng lặp qua từng vai trò thành phố: main và control
        city = config["city"].get(role)
        if not city: # nếu không có cấu hình cho vai trò này, bỏ qua và tiếp tục vòng lặp
            continue
        tables = city.get("tables", dl["tables"])
        geo = dl["geojson"] if role == "main" else None
        wanted = list(tables) + ([geo] if geo else [])
 
        for snapshot in city["snapshots"]: # vòng lặp qua từng snapshot của thành phố
            dest_dir = raw_dir / city["name"] / snapshot # đường dẫn thư mục đích để lưu file tải về
            missing = [name for name in wanted if not _has(dest_dir / name)] # danh sách các file còn thiếu trong snapshot
 
            # Chỉ gọi mạng cho file còn thiếu -> chạy lại offline vẫn ổn
            if missing: # nếu còn file thiếu, dựng URL và tải về
                try:
                    urls = build_urls(
                        city["base_url"],
                        snapshot,
                        [name for name in missing if name != geo],
                        geo if geo in missing else None,
                    )
                except RuntimeError as exc: # nếu không tìm được URL hoạt động, lưu thông báo lỗi vào danh sách failures và tiếp tục vòng lặp
                    failures.append(f"{city['name']}/{snapshot}: {exc}")
                    continue
                for filename, url in urls.items(): # vòng lặp qua từng file cần tải, gọi download_file để tải về
                    try:
                        download_file(
                            url,
                            dest_dir / filename,
                            timeout=dl["timeout_seconds"],
                            max_retries=dl["max_retries"],
                        )
                    except RuntimeError as exc: # nếu tải thất bại sau tất cả các lần thử, lưu thông báo lỗi vào danh sách failures
                        failures.append(str(exc))
            else: # nếu tất cả các file đã tồn tại, log thông báo bỏ qua tải
                logger.info("Đủ file, bỏ qua tải: %s/%s", city["name"], snapshot)
 
            # Kiểm tra mọi file của snapshot (kể cả file có sẵn từ trước)
            for name in wanted: # vòng lặp qua từng file cần kiểm tra, gọi verify_file để kiểm tra file đã tải về
                problem = verify_file(dest_dir / name)
                if problem: # nếu có vấn đề với file, lưu thông báo lỗi vào danh sách failures
                    failures.append(f"{city['name']}/{snapshot}/{name}: {problem}")
 
    if failures: # nếu có bất kỳ lỗi nào xảy ra trong quá trình tải dữ liệu, raise RuntimeError với thông báo chi tiết các lỗi
        raise RuntimeError("Tải dữ liệu thất bại:\n" + "\n".join(failures))
    logger.info("Tải dữ liệu hoàn tất, các file đều qua kiểm tra.")
 
