"""File and console logging setup."""

import logging
import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def get_logger(name: str, filename: str) -> logging.Logger:
    """Return a logger that writes to the project's persistent logs directory."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    # Airflow's task-log directory may be mounted read-only on Windows hosts.
    # Keep application logs separate, while retaining console logging if a
    # file destination is unavailable so DAG parsing never fails.
    log_dir = Path(os.getenv("PIPELINE_LOG_DIR", PROJECT_ROOT / "logs"))
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_dir / filename, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError as error:
        logger.warning("File logging is unavailable at %s: %s", log_dir, error)

    return logger
