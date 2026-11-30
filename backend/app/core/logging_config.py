"""Logging setup: every log line gets a timestamp and a level.

Logs go to the console and to backend/logs/intervia.log,
which you can use as evidence in your paper.
"""

import logging

from app.core.config import BASE_DIR


def setup_logging() -> None:
    log_dir = BASE_DIR / "logs"
    log_dir.mkdir(exist_ok=True)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / "intervia.log", encoding="utf-8"),
        ],
    )