"""Logging: readable lines on the console and a rotating file at logs/phonara.log."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import config

LOGGER_NAME = "phonara"
FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(log_dir: Path | None = None, level: int = logging.INFO) -> logging.Logger:
    """Configure the "phonara" logger once. Calling it again changes nothing."""
    logger = logging.getLogger(LOGGER_NAME)
    if getattr(logger, "_phonara_ready", False):
        return logger
    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter(FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    log_dir = Path(log_dir) if log_dir else config.LOG_DIR
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        # 1 MB per file, 3 old files kept: the log can never grow beyond about 4 MB.
        file_handler = RotatingFileHandler(log_dir / "phonara.log", maxBytes=1_000_000, backupCount=3,
                                           encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError as exc:
        logger.warning("Could not write log files in %s (%s). Logging to the console only.", log_dir, exc)

    logger._phonara_ready = True  # type: ignore[attr-defined]
    return logger
