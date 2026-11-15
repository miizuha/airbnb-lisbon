"""Khôi phục ID bằng nội dung khớp chính xác; dừng nếu thiếu/trùng ứng viên.

Chạy từ thư mục gốc: python scripts/repair_hand_label_ids.py
Không suy ngược ID từ số đã làm tròn và không sửa nhãn/nội dung review.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path


def recover_ids(hand_file: Path, reviews_file: Path) -> tuple[list[str], list[dict], list[dict]]:
    with hand_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames
        hand = list(reader)
    if not fields or not {"review_id", "comments", "label"}.issubset(fields):
        raise ValueError("Hand labels phải có review_id, comments, label.")

    candidates = defaultdict(set)
    with reviews_file.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            candidates[row["comments"]].add(row["review_id"])

    changes = []
    seen = set()
    for row_number, row in enumerate(hand, start=2):
        matches = candidates[row["comments"]]
        if len(matches) != 1:
            raise ValueError(f"Bản ghi {row_number}: cần đúng 1 ID khớp nội dung, có {len(matches)}.")
        recovered = next(iter(matches))
        if not recovered.isascii() or not recovered.isdecimal() or recovered in seen:
            raise ValueError(f"Bản ghi {row_number}: ID không hợp lệ hoặc trùng: {recovered!r}.")
        old_id = row["review_id"]
        if old_id != recovered:
            if old_id.isascii() and old_id.isdecimal():
                raise ValueError(f"Bản ghi {row_number}: ID nguyên vẹn không khớp nội dung; cần kiểm tra tay.")
            changes.append({"record": row_number, "old_review_id": old_id, "review_id": recovered})
            row["review_id"] = recovered
        seen.add(recovered)
    return fields, hand, changes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hand-file", type=Path, default=Path("data/samples/hand_labels.csv"))
    parser.add_argument("--reviews-file", type=Path, default=Path("data/assignments/reviews_C07_G13_LLM_2500.csv"))
    parser.add_argument("--report-file", type=Path, default=Path("reports/hand_label_id_repairs.csv"))
    args = parser.parse_args()
    fields, hand, changes = recover_ids(args.hand_file, args.reviews_file)
    if changes:
        # Giữ CRLF của CSV gốc và nội dung/nhãn do người gán tay cung cấp.
        temporary = args.hand_file.with_suffix(".csv.tmp")
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(hand)
        temporary.replace(args.hand_file)
        args.report_file.parent.mkdir(parents=True, exist_ok=True)
        with args.report_file.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["record", "old_review_id", "review_id"])
            writer.writeheader()
            writer.writerows(changes)
    print(f"Đã kiểm tra {len(hand)} review; khôi phục {len(changes)} ID.")


if __name__ == "__main__":
    main()
