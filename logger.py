"""
Logging configuration for the DeepSeek proxy service.
"""
import logging
import sys


def setup_logging(level: str) -> logging.Logger:
    """Configure and return the application logger."""
    logger = logging.getLogger("ds_proxy")
    logger.setLevel(getattr(logging, level.upper()))

    # Avoid duplicate handlers on reload
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(getattr(logging, level.upper()))
        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        logger.addHandler(handler)

    # Suppress noisy third-party loggers
    for lib in ("httpx", "httpcore", "urllib3", "asyncio"):
        logging.getLogger(lib).setLevel(logging.WARNING)

    # Don't propagate to root logger
    logger.propagate = False

    return logger
