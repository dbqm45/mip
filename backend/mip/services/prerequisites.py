"""Prerequisites of a requirement: what it waits for that a person declared (docs/plan.md, sections 4.3 and 10).

Another requirement of the project (it ends when that one is accepted), or work somewhere else, another team's or another
system's (a person marks it done). Declared, so it carries how sure its author was:
  * STATED or ASSUMED and open: it holds the requirement back (verdict: needs work, waiting for whoever it waits for);
  * UNVERIFIED: a lead nobody has checked. It is shown and holds nothing, like a note that is not a decision.
A prerequisite that turns out wrong is dropped, with a reason. It is not a Dependency in the sense of the glossary (what the
code shows), so it takes no part in the ranking of bottlenecks or the architecture view.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import Certainty, PrerequisiteKind, PrerequisiteStatus
from ..enums import RequirementState as State
from ..models import Decision, MigrationRequirement, Prerequisite

PREREQUISITE_ADDED, PREREQUISITE_DONE, PREREQUISITE_DROPPED = "PREREQUISITE_ADDED", "PREREQUISITE_DONE", "PREREQUISITE_DROPPED"
HOLDING_CERTAINTY = (Certainty.STATED, Certainty.ASSUMED)


class PrerequisiteError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def status_of(p: Prerequisite) -> str:
    """Where it stands now: a requirement it waits for ends it by being accepted; anything else is as a person left it."""
    if p.status != PrerequisiteStatus.OPEN:
        return p.status
    if p.kind == PrerequisiteKind.INTERNAL and p.target is not None and p.target.lifecycle_state == State.SATISFIED:
        return PrerequisiteStatus.DONE
    return PrerequisiteStatus.OPEN


def holds(p: Prerequisite) -> bool:
    return status_of(p) == PrerequisiteStatus.OPEN and p.certainty in HOLDING_CERTAINTY


def holding(prerequisites: list[Prerequisite] | tuple[Prerequisite, ...]) -> list[Prerequisite]:
    return [p for p in prerequisites if holds(p)]


def who(p: Prerequisite) -> str:
    """Whose work it is: the team of other work, the owner of a requirement (or its name when nobody owns it)."""
    if p.kind == PrerequisiteKind.INTERNAL and p.target is not None:
        return p.target.owner_team or p.target.source_feature.name
    return p.team or p.external_ref or "other work"


def by_requirement(db: Session, project_id: str) -> dict[str, list[Prerequisite]]:
    out: dict[str, list[Prerequisite]] = {}
    for p in db.scalars(select(Prerequisite).where(Prerequisite.project_id == project_id).order_by(Prerequisite.created_at)):
        out.setdefault(p.requirement_id, []).append(p)
    return out


def for_requirement(db: Session, requirement_id: str) -> list[Prerequisite]:
    return list(db.scalars(select(Prerequisite).where(Prerequisite.requirement_id == requirement_id).order_by(Prerequisite.created_at)))


def _log(db: Session, req: MigrationRequirement, kind: str, text: str, by: str, role: str | None = None) -> None:
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision=kind,
                    comment=text, reviewer=by, reviewer_role=role, created_by=by))


def add(db: Session, req: MigrationRequirement, *, title: str, kind: str, target_requirement_id: str | None = None, team: str | None = None,
        external_ref: str | None = None, certainty: str = Certainty.STATED, source_note: str | None = None, by: str) -> Prerequisite:
    title = " ".join(title.split())
    if not title:
        raise PrerequisiteError(422, "title_required", "Say what it waits for")
    team, ref = (team or "").strip() or None, (external_ref or "").strip() or None
    target = None
    if kind == PrerequisiteKind.INTERNAL:
        target = db.get(MigrationRequirement, target_requirement_id) if target_requirement_id else None
        if target is None or target.project_id != req.project_id:
            raise PrerequisiteError(422, "target_required", "Name the requirement of this project it waits for")
        if target.id == req.id:
            raise PrerequisiteError(422, "waits_for_itself", "A requirement cannot wait for itself")
        team = ref = None
    elif not (team or ref):
        raise PrerequisiteError(422, "who_required", "Say whose work it is (a team) or give a Jira key or a link")
    for other in for_requirement(db, req.id):
        if other.status == PrerequisiteStatus.DROPPED or other.kind != kind:
            continue  # one that was dropped may be declared again
        if target is not None:
            same = other.target_requirement_id == target.id
        else:
            same = (other.team or "").lower() == (team or "").lower() and other.title.lower() == title.lower()
        if same:
            raise PrerequisiteError(409, "duplicate_prerequisite", "It is already a prerequisite of this requirement")
    p = Prerequisite(project_id=req.project_id, requirement_id=req.id, title=title, kind=kind,
                     target_requirement_id=target.id if target else None, team=team, external_ref=ref, status=PrerequisiteStatus.OPEN,
                     certainty=certainty, source_note=(source_note or "").strip() or None, created_by=by)
    db.add(p)
    db.flush()
    p.target = target
    _log(db, req, PREREQUISITE_ADDED, f"Waits for {who(p)}: {title} ({certainty.lower()})", by)
    db.flush()
    return p


def done(db: Session, p: Prerequisite, *, note: str, by: str) -> Prerequisite:
    if status_of(p) != PrerequisiteStatus.OPEN:
        raise PrerequisiteError(409, "not_open", f"It is already {status_of(p).lower()}")
    if p.kind == PrerequisiteKind.INTERNAL:
        raise PrerequisiteError(409, "ends_itself", "A requirement it waits for ends it when that requirement is accepted")
    if not note.strip():
        raise PrerequisiteError(422, "note_required", "Say what was done, and where it can be seen")
    p.status, p.closing_note = PrerequisiteStatus.DONE, note.strip()
    _log(db, p.requirement, PREREQUISITE_DONE, f"{who(p)}: {p.title} is done: {note.strip()}", by, "DOMAIN_EXPERT")
    db.flush()
    return p


def drop(db: Session, p: Prerequisite, *, reason: str, by: str) -> Prerequisite:
    if status_of(p) != PrerequisiteStatus.OPEN:
        raise PrerequisiteError(409, "not_open", f"It is already {status_of(p).lower()}")
    if not reason.strip():
        raise PrerequisiteError(422, "reason_required", "Say why it is not a prerequisite")
    p.status, p.closing_note = PrerequisiteStatus.DROPPED, reason.strip()
    _log(db, p.requirement, PREREQUISITE_DROPPED, f"{who(p)}: {p.title} dropped: {reason.strip()}", by, "DOMAIN_EXPERT")
    db.flush()
    return p
