import logging
import sys

from src import download
from src.config_loader import load_config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
)
cfg_path = sys.argv[1] if len(sys.argv) > 1 else "configs/lisbon.yaml"
download.run(load_config(cfg_path))
