"""Import of an inventory table: the views and processes a team keeps in a table become features with an owner and a question
of whether they can move. `dry_run` reads the table and says what it would do, and changes nothing."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Project
from ..schemas import InventoryImport
from ..services import inventory as svc
from .common import ROLE_DOMAIN_EXPERT, ApiError, audit_note, current_user, get_or_404, require_role

router = APIRouter(tags=["inventory"])


@router.post("/projects/{project_id}/inventory")
def import_inventory(project_id: str, body: InventoryImport, request: Request, db: Session = Depends(get_db),
                     user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    if not body.dry_run:
        # It records decisions (owners, sunset blocker answers, scope), so it is for a domain expert like they are.
        require_role(request, ROLE_DOMAIN_EXPERT)
    try:
        result = svc.run(db, project_id, body.table, by=user, mapping=body.mapping, carry_group=body.carry_group,
                         default_kind=body.default_kind, leave_out_groups=body.leave_out_groups,
                         leave_out_reason=body.leave_out_reason, dry_run=body.dry_run)
    except svc.InventoryError as exc:
        db.rollback()
        raise ApiError(exc.status_code, exc.code, exc.message) from exc
    except Exception:
        db.rollback()  # a table read half-way is not kept
        raise
    if not body.dry_run:
        audit_note(request, f"Inventory table imported: {result['created']} new and {result['updated']} known rows")
    db.commit()
    return result
