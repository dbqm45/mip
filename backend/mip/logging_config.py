"""Logging for a shared deployment.

On the platform every line a container writes is read by Fluent Bit, which parses JSON from the line and takes the time
from the `time` field in the format `%Y-%m-%dT%H:%M:%S %z` (see `fluent-bit/` in the infrastructure repository). So in the
JSON mode one record is one line of JSON with that field; anything else (a traceback, for one) goes inside the record,
never on lines of its own.

`MIP_LOG_FORMAT=text` (the default) keeps the readable one-line format for local work.
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import json
import logging
import sys
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from typing import Any

# What a record already has; everything else a caller passes with `extra=` is a field of the log line.
_STANDARD = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
    "message", "asctime", "taskName",
    "color_message",  # uvicorn: the same message again, with terminal colour codes
}
TIME_FORMAT = "%Y-%m-%dT%H:%M:%S %z"

_context: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar("mip_log_context", default={})


@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Fields (a request id, an analysis id) added to every record written inside the block, in this thread or task."""
    token = _context.set({**_context.get(), **fields})
    try:
        yield
    finally:
        _context.reset(token)


def with_log_context(field: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Run a job with its first argument (an id) as a log field. Jobs run in worker threads, which start without context."""

    def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def inner(identifier: Any, *args: Any, **kwargs: Any) -> Any:
            with log_context(**{field: identifier}):
                return fn(identifier, *args, **kwargs)

        return inner

    return wrap


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).strftime(TIME_FORMAT),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update(_context.get())
        payload.update({k: v for k, v in record.__dict__.items() if k not in _STANDARD and not k.startswith("_")})
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        elif record.stack_info:
            payload["exception"] = self.formatStack(record.stack_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(fmt: str = "text", level: str = "INFO") -> None:
    """Replace the handlers of the root logger (safe to call again) and make uvicorn use them."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error"):  # uvicorn installs its own handlers; use ours
        lg = logging.getLogger(name)
        lg.handlers[:] = []
        lg.propagate = True
    # One line per request is written by the middleware (with the request id and without the query string).
    logging.getLogger("uvicorn.access").handlers[:] = []
    logging.getLogger("uvicorn.access").propagate = False
