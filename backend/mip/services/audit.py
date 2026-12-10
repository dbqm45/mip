"""The stored history of changes: who changed what (see `models.AuditEvent`)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import delete

from ..config import settings
from ..db import session_scope
from ..models import AuditEvent, utcnow

log = logging.getLogger("mip.audit")

_PURGE_EVERY_S = 3600
_purge_lock = threading.Lock()
_last_purge = 0.0


def purge(now: datetime | None = None) -> int:
    """Delete what is older than `MIP_AUDIT_RETENTION_DAYS` (0: nothing is deleted). Returns how many rows went."""
    days = settings.audit_retention_days
    if days <= 0:
        return 0
    cutoff = (now or utcnow()) - timedelta(days=days)
    with session_scope() as db:
        count = db.execute(delete(AuditEvent).where(AuditEvent.created_at < cutoff)).rowcount or 0
    if count:
        log.info("deleted %d event(s) of the history of changes older than %d days", count, days)
    return count


def _purge_now_and_then() -> None:
    """Called after a write, so that no thread of its own is needed: at most once an hour per process. Every server of a
    deployment does it, which is harmless (the same rows, the same cut-off)."""
    global _last_purge
    with _purge_lock:
        if time.monotonic() - _last_purge < _PURGE_EVERY_S:
            return
        _last_purge = time.monotonic()
    try:
        purge()
    except Exception:  # noqa: BLE001 - it is housekeeping: it is tried again in an hour
        log.exception("could not delete the old history of changes")


def record(*, user: str, signed_in: bool, method: str, route: str, path: str, status: int, request_id: str | None,
           summary: str | None) -> None:
    """Write one event. A failure to write is logged and never fails the request that already happened."""
    try:
        with session_scope() as db:
            db.add(AuditEvent(user=user[:200], signed_in=signed_in, method=method, route=route[:200], path=path[:400],
                              status=status, request_id=request_id, summary=(summary or None) and summary[:300]))
    except Exception:  # noqa: BLE001 - the change is done; the log line above still says who did it
        log.exception("could not store the audit event of %s %s", method, route)
    _purge_now_and_then()
