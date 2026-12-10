"""Minimal job runner for long operations (scan / analysis / verification).

The MVP runs jobs in a thread pool inside the API process. The interface (submit a callable with
an id) is what a Celery/Temporal worker would implement later.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

from ..config import settings

log = logging.getLogger("mip.jobs")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mip-job")


def _safe(fn: Callable[..., Any], *args: Any) -> None:
    try:
        fn(*args)
    except Exception:  # job functions record their own failure state
        log.exception("job %s failed", getattr(fn, "__name__", fn))


def shutdown() -> None:
    """The server is stopping: do not start what is still waiting. A job that is running goes on until the process ends;
    it is marked as interrupted (services/liveness.py) so that nobody waits for it."""
    _executor.shutdown(wait=False, cancel_futures=True)


def submit(fn: Callable[..., Any], *args: Any) -> None:
    if settings.sync_jobs:
        _safe(fn, *args)
    else:
        _executor.submit(_safe, fn, *args)
