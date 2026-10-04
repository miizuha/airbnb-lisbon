import csv
import gzip
import sys
from pathlib import Path

full = "--full" in sys.argv  # đọc hết file gzip để phát hiện file bị cắt cụt
for p in sorted(Path("data/raw").rglob("*")):
    if not p.is_file():
        continue
    note = ""
    if p.name.endswith(".csv.gz"):
        with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
            header = next(csv.reader(f))
        note = f"{len(header)} cột; đầu: {header[:6]}"
        if full:
            with gzip.open(p, "rb") as f:
                while f.read(1 << 20):
                    pass
            note += " | gzip OK"
    print(f"{p.stat().st_size / 1e6:9.1f} MB  {p}  {note}")
