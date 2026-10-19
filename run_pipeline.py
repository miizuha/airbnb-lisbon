#!/usr/bin/env python3
"""Điểm vào của pipeline phân tích Inside Airbnb.

Chạy toàn bộ pipeline bằng MỘT dòng lệnh:

    python run_pipeline.py --config configs/bangkok.yaml
    python run_pipeline.py --config configs/bangkok.yaml --skip-llm

Các bước (theo thứ tự):
    1. Đọc và kiểm tra file cấu hình YAML.
    2. Tải 4 snapshot x 3 bảng + geojson (main city) và KPI tổng hợp (control city).
    3. Lọc dữ liệu toàn thành phố về đúng phần ĐƯỢC PHÂN CÔNG của nhóm
       (theo danh sách ID trong sheet «Listing» / «Review») -> data/processed/.
    4. Kiểm tra chất lượng dữ liệu (QA theo luật rule-based) -> reports/qa_report.csv.
    5. Tính các KPI (chỉ trên dữ liệu đã qua QA) -> data/processed/.
    6. Phân tích review bằng LLM (Gemini) — có cache, bỏ qua nếu --skip-llm.
    7. Chạy baseline KHÔNG dùng LLM (regex + từ điển sentiment).
    8. Đánh giá độ chính xác LLM & baseline so với hand labels (data/samples/).
    9. Vẽ 4 nhóm hình (không gian, thời gian, so sánh, LLM) -> figures/.

TODO: Mỗi bước hiện là khung sườn (skeleton) — các thành viên được phân công
      sẽ điền phần thực hiện của mình trong src/<module>.py tương ứng.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

# Cho phép chạy từ thư mục gốc của dự án mà không cần cài package
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import baseline, download, evaluate, filter, kpi, llm, qa, viz  # noqa: E402
from src.config_loader import load_config  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("run_pipeline")


def parse_args() -> argparse.Namespace:
    """Phân tích tham số dòng lệnh.

    Returns:
        Namespace chứa `config` (đường dẫn file YAML) và `skip_llm` (bool).

    TODO: Bổ sung các cờ khác nếu cần (ví dụ --skip-download, --only qa).
    """
    parser = argparse.ArgumentParser(
        description="Pipeline phân tích thị trường Airbnb theo thành phố.",
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Đường dẫn tới file cấu hình YAML (ví dụ: configs/bangkok.yaml)",
    )
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="Không gọi lại Gemini API, dùng kết quả đã cache trong data/processed/.",
    )
    return parser.parse_args()


def main() -> int:
    """Hàm chính — điều phối toàn bộ pipeline.

    Returns:
        Mã thoát: 0 nếu thành công, khác 0 nếu có lỗi.
    """
    args = parse_args()

    # Bước 0: Đọc cấu hình
    try:
        config = load_config(args.config)
    except Exception as exc:  # noqa: BLE001
        logger.error("Không đọc được cấu hình: %s", exc)
        return 1

    logger.info("=== Bắt đầu pipeline cho project '%s' ===", config["project"]["name"])

    # Bước 1: Tải dữ liệu
    download.run(config)
    logger.info("[1/8] Tải dữ liệu — xong")

    # Bước 2: Lọc dữ liệu về đúng phần ĐƯỢC PHÂN CÔNG -> data/processed/
    filter.run(config)
    logger.info("[2/8] Lọc dữ liệu theo phân công — xong")

    # Bước 3: Kiểm tra chất lượng (QA) -> reports/qa_report.csv
    qa.run(config)
    logger.info("[3/8] Kiểm tra chất lượng (QA) — xong")

    # Bước 4: Tính KPI -> data/processed/
    kpi.run(config)
    logger.info("[4/8] Tính KPI — xong")

    # Bước 5: Phân tích review bằng LLM (Gemini) — có cache, tôn trọng --skip-llm
    llm.run(config, skip_llm=args.skip_llm)
    logger.info("[5/8] Phân tích review bằng Gemini — xong")

    # Bước 6: Baseline không dùng LLM
    baseline.run(config)
    logger.info("[6/8] Baseline không dùng LLM — xong")

    # Bước 7: Đánh giá độ chính xác (LLM & baseline vs hand labels)
    evaluate.run(config)
    logger.info("[7/8] Đánh giá độ chính xác — xong")

    # Bước 8: Trực quan hoá -> figures/
    viz.run(config)
    logger.info("[8/8] Trực quan hoá — xong")

    logger.info("=== Pipeline hoàn tất ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
