"""The priority of a backlog task from what its feature means for switching the source off (todo T22).

A gap has a severity, and the task that closes it a priority that follows it. The same gap weighs more on a feature that stops the
source from being switched off (a Sunset Blocker), or that many groups of people use. So the priority is raised, one step each, for:

- the feature is a Sunset Blocker (answered YES), and
- the feature has at least `MANY_GROUPS` groups of users that somebody stated or assumed (a lead nobody checked does not count).

It is never lowered, and a person who set the priority of a task by hand keeps it (the analysis carries that over). The reason is
written on the task, so nobody has to guess why a LOW gap is P2.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import Certainty, Priority, SunsetBlocker
from ..models import MigrationRequirement
from . import users

MANY_GROUPS = 3
ORDER = [Priority.P1, Priority.P2, Priority.P3]


def raised(db: Session, project_id: str, feature_ids: set[str]) -> dict[str, tuple[int, list[str]]]:
    """For each feature that weighs more: how many steps to raise and why, in words."""
    blockers = {r.source_feature_id for r in db.scalars(select(MigrationRequirement).where(
        MigrationRequirement.project_id == project_id, MigrationRequirement.source_feature_id.in_(feature_ids),
        MigrationRequirement.sunset_blocker == SunsetBlocker.YES))}
    groups = users.by_feature(db, project_id)
    out: dict[str, tuple[int, list[str]]] = {}
    for fid in feature_ids:
        why = []
        if fid in blockers:
            why.append("the feature is a Sunset Blocker")
        n = len({u.user_group for u in groups.get(fid, []) if u.certainty in (Certainty.STATED, Certainty.ASSUMED)})
        if n >= MANY_GROUPS:
            why.append(f"{n} groups use the feature")
        if why:
            out[fid] = (len(why), why)
    return out


def apply(priority: str, steps: int) -> str:
    """`priority` raised by `steps`, no higher than P1."""
    return ORDER[max(0, ORDER.index(Priority(priority)) - steps)].value
