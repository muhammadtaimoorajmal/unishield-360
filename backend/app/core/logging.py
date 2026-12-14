"""Logging configuration with request-ID correlation.

Human-readable output in development, one JSON object per line when
``UNISHIELD_LOG_JSON=true`` (for log aggregation in production).
"""

from __future__ import annotations

import json
import logging
import logging.config
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO", json_output: bool = False) -> None:
    formatter = (
        {"()": JsonFormatter}
        if json_output
        else {
            "format": "%(asctime)s | %(levelname)-8s | %(name)s | %(request_id)s | %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        }
    )
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": RequestIdFilter}},
            "formatters": {"default": formatter},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                    "filters": ["request_id"],
                }
            },
            "root": {"handlers": ["console"], "level": level},
            "loggers": {
                # Uvicorn's own handlers are replaced so every line shares one format.
                "uvicorn": {"handlers": ["console"], "level": level, "propagate": False},
                "uvicorn.error": {"handlers": ["console"], "level": level, "propagate": False},
                # Access lines are produced by our middleware instead.
                "uvicorn.access": {"handlers": [], "level": "WARNING", "propagate": False},
                # Alembic is chatty at INFO; app.db.migrate logs the summary itself.
                "alembic": {"level": "WARNING"},
            },
        }
    )
