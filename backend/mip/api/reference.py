"""Reference rows (the human-made inventory of the source application) and the coverage report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project, ReferenceRow
from ..services import reference
from .common import ApiError, audit_note, current_user, get_or_404

router = APIRouter(tags=["reference rows"])


class RowIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    description: str | None = None
    area: str | None = Field(default=None, max_length=200)


class ImportBody(BaseModel):
    rows: list[RowIn] | None = None
    csv: str | None = Field(default=None, max_length=500_000)  # header name,description,area (optional); , or ; separated
    replace: bool = False


class OverrideBody(BaseModel):
    feature_id: str | None = None
    none: bool = False
    clear: bool = False


@router.post("/projects/{project_id}/reference-rows")
def import_reference_rows(project_id: str, body: ImportBody, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    rows = [r.model_dump() for r in body.rows] if body.rows else reference.parse_csv(body.csv or "")
    try:
        added = reference.import_rows(db, project_id, rows, body.replace, user)
    except reference.ReferenceError_ as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return {"added": added, **reference.report(db, project_id)}


@router.get("/projects/{project_id}/reference-coverage")
def coverage(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return reference.report(db, project_id)


@router.patch("/reference-rows/{row_id}")
def override_row(row_id: str, body: OverrideBody, db: Session = Depends(get_db), user: str = Depends(current_user)):
    row = get_or_404(db, ReferenceRow, row_id)
    try:
        reference.set_override(db, row, body.feature_id, body.none, body.clear, user)
    except reference.ReferenceError_ as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    db.commit()
    return reference.report(db, row.project_id)


@router.delete("/reference-rows/{row_id}", status_code=204)
def delete_row(row_id: str, request: Request, db: Session = Depends(get_db)):
    row = get_or_404(db, ReferenceRow, row_id)
    audit_note(request, f"reference row {row_id} deleted")
    db.delete(row)
    db.commit()
