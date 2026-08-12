"""Логирование: редактирование стрим-токенов, чтобы они не оседали в журналах."""

from __future__ import annotations

import logging
import re

from app.config import settings

_TOKEN_RE = re.compile(r"(/api/v1/stream/)[A-Za-z0-9_\-.]+")


class RedactTokensFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and "/api/v1/stream/" in record.msg:
            record.msg = _TOKEN_RE.sub(r"\1<redacted>", record.msg)
        if record.args:
            record.args = tuple(
                _TOKEN_RE.sub(r"\1<redacted>", a) if isinstance(a, str) else a
                for a in (record.args if isinstance(record.args, tuple) else (record.args,))
            )
        return True


def configure_logging() -> None:
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    handler.addFilter(RedactTokensFilter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    for noisy in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
