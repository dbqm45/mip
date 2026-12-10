"""Who uses a feature, and what they may do there. Said by a person with how sure they are; it decides nothing, it tells whoever
decides who is affected. Every change is in the decision history of the requirement."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Decision, FeatureUser, MigrationRequirement

USER_ADDED, USER_CHANGED, USER_REMOVED = "USER_ADDED", "USER_CHANGED", "USER_REMOVED"


class UserError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def by_feature(db: Session, project_id: str) -> dict[str, list[FeatureUser]]:
    out: dict[str, list[FeatureUser]] = {}
    for u in db.scalars(select(FeatureUser).where(FeatureUser.project_id == project_id).order_by(FeatureUser.created_at, FeatureUser.user_group)):
        out.setdefault(u.feature_id, []).append(u)
    return out


def for_feature(db: Session, feature_id: str) -> list[FeatureUser]:
    return list(db.scalars(select(FeatureUser).where(FeatureUser.feature_id == feature_id).order_by(FeatureUser.created_at, FeatureUser.user_group)))


def _log(db: Session, req: MigrationRequirement, kind: str, text: str, by: str) -> None:
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision=kind,
                    comment=text, reviewer=by, reviewer_role=None, created_by=by))


def put(db: Session, req: MigrationRequirement, *, user_group: str, access: str, certainty: str, source_note: str | None, by: str) -> FeatureUser:
    """Add a group of users, or change what is said about one that is there already (one line per group)."""
    group = " ".join(user_group.split())
    if not group:
        raise UserError(422, "group_required", "Say who they are: a team, a role, a department")
    note = (source_note or "").strip() or None
    existing = next((u for u in for_feature(db, req.source_feature_id) if u.user_group.lower() == group.lower()), None)
    if existing is None:
        u = FeatureUser(project_id=req.project_id, feature_id=req.source_feature_id, user_group=group, access=access, certainty=certainty,
                        source_note=note, created_by=by)
        db.add(u)
        _log(db, req, USER_ADDED, f"{group}: {access.lower()} ({certainty.lower()})", by)
    else:
        u = existing
        u.access, u.certainty, u.source_note = access, certainty, note
        _log(db, req, USER_CHANGED, f"{u.user_group}: {access.lower()} ({certainty.lower()})", by)
    db.flush()
    return u


def remove(db: Session, u: FeatureUser, req: MigrationRequirement, *, by: str) -> None:
    _log(db, req, USER_REMOVED, f"{u.user_group}", by)
    db.delete(u)
    db.flush()
