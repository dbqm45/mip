"""How much a feature of the source is still used, said by a person (todo G12).

Only the field and typing it in by hand: nothing here reads a log or a counter. "0 actions in 90 days, stated by the team that runs
it" is a thing a person who decides about switching the source off wants to see next to the feature; it is shown as it was said,
with how sure the person was, and it changes no verdict. Every record stays, the newest is the answer.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Decision, FeatureUsage, MigrationRequirement

USAGE_RECORDED = "USAGE_RECORDED"
MAX_WINDOW_DAYS = 3660


class UsageError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def for_feature(db: Session, feature_id: str, limit: int = 5) -> list[FeatureUsage]:
    """The newest first."""
    return list(db.scalars(select(FeatureUsage).where(FeatureUsage.feature_id == feature_id)
                           .order_by(FeatureUsage.created_at.desc(), FeatureUsage.id.desc()).limit(limit)))


def latest_by_feature(db: Session, project_id: str) -> dict[str, FeatureUsage]:
    out: dict[str, FeatureUsage] = {}
    for u in db.scalars(select(FeatureUsage).where(FeatureUsage.project_id == project_id)
                        .order_by(FeatureUsage.created_at.asc(), FeatureUsage.id.asc())):
        out[u.feature_id] = u
    return out


def say(u: FeatureUsage) -> str:
    """The signal in a sentence: "0 actions in the last 90 days, last used 2026-11-01"."""
    what = f"{u.actions} {'action' if u.actions == 1 else 'actions'} in the last {u.window_days} days"
    return what + (f", last used {u.last_seen.isoformat()}" if u.last_seen else "")


def record(db: Session, req: MigrationRequirement, *, actions: int, window_days: int, last_seen: date | None, certainty: str,
           source_note: str | None, by: str, today: date | None = None) -> FeatureUsage:
    if actions < 0:
        raise UsageError(422, "actions_negative", "The number of actions cannot be less than zero")
    if not 1 <= window_days <= MAX_WINDOW_DAYS:
        raise UsageError(422, "window_invalid", f"The window is between 1 and {MAX_WINDOW_DAYS} days")
    if last_seen is not None and last_seen > (today or date.today()):
        raise UsageError(422, "last_seen_in_the_future", "The last use cannot be in the future")
    if last_seen is not None and actions == 0 and (today or date.today()).toordinal() - last_seen.toordinal() <= window_days:
        raise UsageError(422, "last_seen_contradicts", "No actions in the window, yet a last use inside it: one of the two is not right")
    u = FeatureUsage(project_id=req.project_id, feature_id=req.source_feature_id, actions=actions, window_days=window_days,
                     last_seen=last_seen, certainty=certainty, source_note=(source_note or "").strip() or None, created_by=by)
    db.add(u)
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision=USAGE_RECORDED,
                    comment=f"{say(u)} ({certainty.lower()})", reviewer=by, reviewer_role=None, created_by=by))
    db.flush()
    return u
