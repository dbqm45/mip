"""The history of changes: who changed what and when (see `models.AuditEvent`). Read only."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditEvent
from ..schemas import Page
from .common import Paging

router = APIRouter(tags=["audit"])

CSV_COLUMNS = ("time", "user", "signed_in", "method", "route", "path", "status", "request_id", "summary")


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    user: str
    signed_in: bool
    method: str
    route: str
    path: str
    status: int
    request_id: str | None
    summary: str | None


class Filters:
    """What both the list and the export can be narrowed by."""

    def __init__(
        self,
        user: str | None = Query(None, description="only this user"),
        method: str | None = Query(None, description="POST, PUT, PATCH or DELETE"),
        failed: bool | None = Query(None, description="true: only requests that were refused or failed (status 400 and up); false: only those that went through"),
        since: date | None = Query(None, description="from this day on (UTC), inclusive"),
        until: date | None = Query(None, description="up to this day (UTC), inclusive"),
    ):
        self.user, self.method, self.failed, self.since, self.until = user, method, failed, since, until

    def apply(self, stmt):
        if self.user:
            stmt = stmt.where(AuditEvent.user == self.user)
        if self.method:
            stmt = stmt.where(AuditEvent.method == self.method.upper())
        if self.failed is True:
            stmt = stmt.where(AuditEvent.status >= 400)
        elif self.failed is False:
            stmt = stmt.where(AuditEvent.status < 400)
        if self.since:
            stmt = stmt.where(AuditEvent.created_at >= datetime.combine(self.since, time.min, tzinfo=timezone.utc))
        if self.until:
            stmt = stmt.where(AuditEvent.created_at < datetime.combine(self.until + timedelta(days=1), time.min, tzinfo=timezone.utc))
        return stmt.order_by(AuditEvent.created_at.desc(), AuditEvent.id)


@router.get("/audit", response_model=Page[AuditEventOut])
def list_audit(filters: Filters = Depends(), paging: Paging = Depends(), db: Session = Depends(get_db)):
    """Newest first. A request that was refused (for example for want of a role) is in it too, with its status."""
    items, total = paging.apply(db, filters.apply(select(AuditEvent)))
    return Page(items=[AuditEventOut.model_validate(e) for e in items], total=total, page=paging.page, limit=paging.limit)


def _cell(value: object) -> str:
    """A spreadsheet runs a cell that starts with = + - @ as a formula, and names in this history come from users
    (a project called `=HYPERLINK(...)`): such a cell is made text with a leading quote."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _rows(db: Session, filters: Filters) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")

    def flush() -> str:
        data = buffer.getvalue()
        buffer.seek(0)
        buffer.truncate()
        return data

    writer.writerow(CSV_COLUMNS)
    yield "\ufeff" + flush()  # the mark that makes Excel read it as UTF-8
    for e in db.scalars(filters.apply(select(AuditEvent)).execution_options(yield_per=500)):
        writer.writerow([e.created_at.isoformat(), _cell(e.user), "yes" if e.signed_in else "no", e.method, e.route,
                         _cell(e.path), e.status, e.request_id or "", _cell(e.summary)])
        yield flush()


@router.get("/audit/export")
def export_audit(filters: Filters = Depends(), db: Session = Depends(get_db)):
    """The history as a CSV file, newest first, with the same filters as the list and without paging."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return StreamingResponse(_rows(db, filters), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="mip-activity-{stamp}.csv"'})
