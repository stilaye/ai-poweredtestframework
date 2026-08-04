"""Structured logging — port of firefly utils/logger.ts onto stdlib logging."""

from __future__ import annotations

import logging
import sys

_FORMAT = "[%(levelname)s] %(message)s"


def get_logger(name: str = "testforge") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


# Convenience module-level logger matching the firefly Logger.info/warn/error API
log = get_logger()
