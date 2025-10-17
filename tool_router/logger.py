from __future__ import annotations
import logging
from rich.logging import RichHandler

def get_logger(name: str, json: bool = False) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    if json:
        # Simple JSON-ish formatter for structured logs
        handler = logging.StreamHandler()
        formatter = logging.Formatter('{"level":"%(levelname)s","name":"%(name)s","msg":"%(message)s"}')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    else:
        handler = RichHandler(rich_tracebacks=True, show_time=True, show_level=True, show_path=False)
        formatter = logging.Formatter("%(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger
