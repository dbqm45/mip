"""Migration requirements and equivalence assessments (see todo/functional-equivalence.md).

Built on top of the existing feature status, mappings, gaps and tests; nothing here replaces them.

Rules:
  * One requirement per source feature. It is created as a DRAFT proposal after an analysis; a person approves it.
  * The migration status is derived, never set by hand. ACCEPTED needs a person's ACCEPT_ASSESSMENT (or a retirement).
  * An assessment is a proposal. Assessments are append-only: a new analysis adds one and links the old one.
  * EQUIVALENT only follows a passing test on the analysed commit (feature status FUNCTIONALLY_VERIFIED). That binds what the
    tool proposes; a person may record an assessment of their own, with reasons, where there is nothing to test (`record_assessment`).
  * RETIRED_BY_DESIGN only through an explicit human decision with a reason and the impact.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import AssessmentOutcome as Outcome
from ..enums import (GapStatus, MigrationStatus, OwnerCertainty, OwnerSource, RelationType, RequirementDecision, Scope, SunsetBlocker,
                     TransformationType)
from ..enums import RequirementState as State
from ..enums import RequirementStatus as Status
from ..models import (
    AnalysisRun,
    BusinessCapability,
    Decision,
    EquivalenceAssessment,
    Feature,
    FeatureMapping,
    MigrationRequirement,
    new_id,
    utcnow,
)
from . import capabilities, codeowners

OPEN_GAPS = (GapStatus.OPEN, GapStatus.IN_PROGRESS)
ACCEPTABLE = (Outcome.EQUIVALENT, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS)

# How far the migration has got, read from the existing feature status (which already encodes mapping, coverage and tests).
FROM_FEATURE_STATUS = {
    MigrationStatus.NOT_STARTED: Status.REQUIRED,
    MigrationStatus.IDENTIFIED: Status.REQUIRED,
    MigrationStatus.REQUIRES_REVIEW: Status.REQUIRED,
    MigrationStatus.PARTIALLY_MIGRATED: Status.IN_PROGRESS,
    MigrationStatus.IMPLEMENTED: Status.IMPLEMENTED,
    MigrationStatus.FUNCTIONALLY_VERIFIED: Status.VERIFIED,
    MigrationStatus.DIFFERENT_BY_DESIGN: Status.IMPLEMENTED,
}


class RequirementError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


# --------------------------------------------------------------------------- proposals


def propose_type(m: FeatureMapping) -> TransformationType:
    if m.relation_type in (RelationType.ONE_TO_MANY, RelationType.MANY_TO_ONE, RelationType.MANY_TO_MANY):
        return TransformationType.FUNCTIONAL_TRANSFORMATION
    if any(t.target_feature and t.target_feature.key == m.source_feature.key for t in m.targets):
        return TransformationType.DIRECT_REPLACEMENT
    return TransformationType.REIMPLEMENTATION


def propose_outcome(req: MigrationRequirement, feature_status: str, relation_type: str, open_gaps: int) -> tuple[Outcome, str]:
    if req.transformation_type == TransformationType.RETIRED_BY_DESIGN and req.retirement:
        return Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS, f"Intentional difference: {req.retirement.get('reason', '')}".strip()
    if feature_status == MigrationStatus.DIFFERENT_BY_DESIGN:
        return Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS, "A person marked the mapping as an intentional difference."
    if relation_type == RelationType.NO_EQUIVALENT or feature_status == MigrationStatus.NOT_STARTED:
        return Outcome.NOT_EQUIVALENT, "The target has no equivalent for this feature, or the proposed mapping was rejected."
    if feature_status == MigrationStatus.REQUIRES_REVIEW:
        return Outcome.UNDETERMINED, "The mapping has not been reviewed yet."
    if feature_status == MigrationStatus.PARTIALLY_MIGRATED:
        outcome, why = Outcome.PARTIAL, "The target covers only part of the feature."
    elif feature_status == MigrationStatus.IMPLEMENTED:
        if open_gaps:
            outcome, why = Outcome.PARTIAL, "Implemented in the target, but gaps remain open."
        else:
            return Outcome.UNDETERMINED, "Implemented in the target, but no passing test confirms it yet."
    elif feature_status == MigrationStatus.FUNCTIONALLY_VERIFIED:
        if open_gaps:
            outcome, why = Outcome.PARTIAL, "A test passes, but gaps remain open."
        else:
            return Outcome.EQUIVALENT, "Implemented in the target and confirmed by a passing test on the analysed commit."
    else:
        return Outcome.UNDETERMINED, "Not enough evidence yet."
    if outcome == Outcome.PARTIAL and req.deviations:
        return Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS, f"{why} A person accepted {len(req.deviations)} deviation(s)."
    return outcome, why


# --------------------------------------------------------------------------- sync


def _capability(db: Session, project_id: str, name: str | None, cache: dict[str, BusinessCapability]) -> BusinessCapability | None:
    if not name:
        return None
    cap = cache.get(name)
    if cap is None:
        cap = capabilities.by_alias(db, project_id, name)  # another name of a capability the project has: no second one is made
        if cap is None:
            cap = BusinessCapability(project_id=project_id, name=name)
            db.add(cap)
            db.flush()
        cache[name] = cap
    return cap


def _latest_assessment(db: Session, requirement_id: str) -> EquivalenceAssessment | None:
    return db.scalars(
        select(EquivalenceAssessment).where(EquivalenceAssessment.requirement_id == requirement_id)
        .order_by(EquivalenceAssessment.created_at.desc()).limit(1)
    ).first()


latest_assessment = _latest_assessment


def _sync_one(db: Session, req: MigrationRequirement | None, m: FeatureMapping, run: AnalysisRun,
              caps: dict[str, BusinessCapability]) -> MigrationRequirement:
    f: Feature = m.source_feature
    cap = _capability(db, m.project_id, f.business_capability, caps)
    if cap:
        capabilities.place(f, cap, capabilities.NAME)
    if req is None:
        req = MigrationRequirement(project_id=m.project_id, source_feature_id=f.id,
                                   transformation_type=propose_type(m), lifecycle_state=State.DRAFT)
        db.add(req)
        db.flush()
    req.capability_id = cap.id if cap else None
    if req.transformation_proposed and req.transformation_type != TransformationType.RETIRED_BY_DESIGN:
        req.transformation_type = propose_type(m)
    req.source_commits = list((run.snapshots or {}).get("source_commits", []))
    req.target_commits = list((run.snapshots or {}).get("target_commits", []))

    open_gaps = [g for g in m.gaps if g.status in OPEN_GAPS]
    for g in m.gaps:
        g.requirement_id = req.id
    outcome, why = propose_outcome(req, f.status, m.relation_type, len(open_gaps))
    differences = [{"gap_id": g.id, "category": g.category, "severity": g.severity, "title": g.title} for g in open_gaps]

    last = _latest_assessment(db, req.id)
    unchanged = (last is not None and last.outcome == outcome and last.rationale == why and last.differences == differences
                 and last.source_commits == req.source_commits and last.target_commits == req.target_commits)
    if not unchanged:
        new = EquivalenceAssessment(id=new_id(), requirement_id=req.id, analysis_run_id=run.id, outcome=outcome, confidence=m.confidence,
                                    rationale=why, differences=differences, source_commits=req.source_commits,
                                    target_commits=req.target_commits, created_by="tool")
        db.add(new)
        if last is not None:
            last.superseded_by = new.id
        db.flush()
    _refresh(req, outcome, f.status)
    return req


def _refresh(req: MigrationRequirement, outcome: str, feature_status: str) -> None:
    """Recompute the derived migration status and flag an accepted requirement whose assessment changed."""
    if req.lifecycle_state == State.SATISFIED and req.accepted_outcome and req.accepted_outcome != outcome:
        req.lifecycle_state = State.NEEDS_REVIEW  # the evidence changed after a person accepted it
        req.accepted_outcome = None
    if req.lifecycle_state == State.WITHDRAWN:
        req.migration_status = Status.IDENTIFIED
    elif req.lifecycle_state == State.DRAFT:
        req.migration_status = Status.IDENTIFIED
    elif req.lifecycle_state == State.SATISFIED:
        req.migration_status = Status.ACCEPTED
    elif req.blocker:
        req.migration_status = Status.BLOCKED
    else:
        req.migration_status = FROM_FEATURE_STATUS.get(MigrationStatus(feature_status), Status.REQUIRED)


def sync_requirements(db: Session, project_id: str) -> None:
    """Create or update the requirement and its assessment for every source feature in the latest analysis."""
    from . import status  # local import: status calls this module at the end of recompute_project

    run = status.latest_completed_analysis(db, project_id)
    if run is None:
        return
    caps = {c.name: c for c in db.scalars(select(BusinessCapability).where(BusinessCapability.project_id == project_id))}
    existing = {r.source_feature_id: r for r in db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project_id))}
    for m in db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)):
        _sync_one(db, existing.get(m.source_feature_id), m, run, caps)
    db.flush()
    codeowners.assign_owners(db, project_id)  # the owner of what was found in the code, from CODEOWNERS; a person's entry wins


# --------------------------------------------------------------------------- decisions


def latest_outcome(db: Session, req: MigrationRequirement) -> str | None:
    a = _latest_assessment(db, req.id)
    return a.outcome if a else None


def apply_decision(db: Session, req: MigrationRequirement, decision: RequirementDecision, *, reviewer: str,
                   comment: str | None = None, transformation_type: TransformationType | None = None,
                   acceptance_criteria: list[str] | None = None, impact: str | None = None,
                   category: str | None = None, needs_input_from: str | None = None,
                   sunset_blocker: SunsetBlocker | None = None, owner_team: str | None = None,
                   owner_certainty: OwnerCertainty | None = None, owner_source: OwnerSource = OwnerSource.MANUAL) -> None:
    """Record a human decision on a requirement and move it through its life cycle. Raises RequirementError."""
    from . import status

    D, now = RequirementDecision, utcnow()
    state, text = req.lifecycle_state, (comment or "").strip()

    def need(*allowed: State) -> None:
        if state not in allowed:
            raise RequirementError(409, "invalid_transition", f"{decision} is not possible while the requirement is {state}")

    def need_text(what: str) -> None:
        if not text:
            raise RequirementError(422, "comment_required", f"{what} requires a justification comment")

    if decision == D.APPROVE_REQUIREMENT:
        need(State.DRAFT, State.NEEDS_REVIEW)
        if transformation_type == TransformationType.RETIRED_BY_DESIGN:
            raise RequirementError(422, "use_retire", "Use RETIRE_BY_DESIGN to retire a feature on purpose")
        if transformation_type:
            req.transformation_type = transformation_type
        if acceptance_criteria is not None:
            req.acceptance_criteria = [c.strip() for c in acceptance_criteria if c.strip()]
        req.transformation_proposed = False
        req.lifecycle_state = State.APPROVED
        req.accepted_outcome = None
        req.approved_by, req.approved_role, req.approved_at = reviewer, "DOMAIN_EXPERT", now
        if text:
            req.rationale = text
    elif decision == D.WITHDRAW_REQUIREMENT:
        need(State.DRAFT, State.APPROVED, State.NEEDS_REVIEW, State.SATISFIED)
        need_text("Withdrawing a requirement")
        req.lifecycle_state, req.accepted_outcome = State.WITHDRAWN, None
    elif decision == D.ACCEPT_ASSESSMENT:
        need(State.APPROVED, State.NEEDS_REVIEW)
        outcome = latest_outcome(db, req)
        if outcome not in ACCEPTABLE:
            raise RequirementError(409, "not_acceptable", f"An assessment of {outcome} cannot be accepted as equivalent")
        req.lifecycle_state, req.accepted_outcome, req.decided_at = State.SATISFIED, outcome, now
    elif decision == D.ACCEPT_DEVIATION:
        need(State.APPROVED, State.NEEDS_REVIEW)
        need_text("Accepting a deviation")
        if latest_outcome(db, req) != Outcome.PARTIAL:
            raise RequirementError(409, "not_partial", "Only a partial assessment has deviations to accept")
        req.deviations = [*(req.deviations or []), {"category": category, "comment": text, "decided_by": reviewer,
                                                    "decided_at": now.isoformat()}]
    elif decision == D.RETIRE_BY_DESIGN:
        need(State.DRAFT, State.APPROVED, State.NEEDS_REVIEW)
        need_text("Retiring a feature")
        if not (impact or "").strip():
            raise RequirementError(422, "impact_required", "Retiring a feature requires a description of the impact on users and dependants")
        req.transformation_type, req.transformation_proposed = TransformationType.RETIRED_BY_DESIGN, False
        req.retirement = {"reason": text, "impact": impact.strip(), "decided_by": reviewer, "decided_at": now.isoformat()}
        req.lifecycle_state, req.accepted_outcome, req.decided_at = State.SATISFIED, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS, now
        req.approved_by, req.approved_role, req.approved_at = req.approved_by or reviewer, req.approved_role or "DOMAIN_EXPERT", req.approved_at or now
    elif decision == D.BLOCK:
        need(State.APPROVED, State.NEEDS_REVIEW)
        need_text("Blocking a requirement")
        req.blocker, req.needs_input_from = text, needs_input_from
    elif decision == D.UNBLOCK:
        if not req.blocker:
            raise RequirementError(409, "not_blocked", "The requirement is not blocked")
        req.blocker, req.needs_input_from = None, None
    elif decision == D.MARK_OUT_OF_SCOPE:
        need(State.DRAFT, State.APPROVED, State.NEEDS_REVIEW, State.SATISFIED, State.WITHDRAWN)
        need_text("Leaving a feature out of scope")
        if req.scope == Scope.OUT_OF_SCOPE:
            raise RequirementError(409, "already_out_of_scope", "The requirement is already out of scope")
        req.scope, req.scope_reason = Scope.OUT_OF_SCOPE, text
    elif decision == D.MARK_IN_SCOPE:
        if req.scope != Scope.OUT_OF_SCOPE:
            raise RequirementError(409, "already_in_scope", "The requirement is already in scope")
        req.scope, req.scope_reason = Scope.IN_SCOPE, None
    elif decision == D.SET_SUNSET_BLOCKER:
        if sunset_blocker is None:
            raise RequirementError(422, "value_required", "Say whether this stops the source application from being switched off: YES, NO or UNKNOWN")
        if sunset_blocker != SunsetBlocker.UNKNOWN:
            need_text("A sunset blocker answer")  # the criterion it rests on, so the next person can check it
        req.sunset_blocker, req.sunset_blocker_reason = sunset_blocker, text or None
    elif decision == D.SET_OWNER:
        team = (owner_team or "").strip()
        if not team:
            raise RequirementError(422, "owner_required", "Name the team that owns it")
        if owner_certainty not in (OwnerCertainty.CONFIRMED, OwnerCertainty.PROBABLE):
            raise RequirementError(422, "certainty_required", "Say how sure you are that this team owns it: CONFIRMED or PROBABLE")
        req.owner_team, req.owner_source, req.owner_certainty = team, owner_source, owner_certainty
        comment = f"Owner: {team}" + (f". {text}" if text else "")
    elif decision == D.REOPEN:
        need(State.SATISFIED, State.WITHDRAWN)
        if req.transformation_type == TransformationType.RETIRED_BY_DESIGN:
            req.retirement, req.transformation_proposed = None, True
            req.transformation_type = TransformationType.REIMPLEMENTATION  # replaced by a fresh proposal on the next sync
        req.accepted_outcome = None
        req.lifecycle_state = State.APPROVED if req.approved_by and state != State.WITHDRAWN else State.DRAFT
    else:  # pragma: no cover - enum is exhaustive
        raise RequirementError(422, "unknown_decision", str(decision))

    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id,
                    decision=decision, comment=comment, reviewer=reviewer, reviewer_role="DOMAIN_EXPERT", created_by=reviewer,
                    value=str(sunset_blocker) if decision == D.SET_SUNSET_BLOCKER else
                    str(owner_certainty) if decision == D.SET_OWNER else None))
    db.flush()

    run = status.latest_completed_analysis(db, req.project_id)
    mapping = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id,
                                                      FeatureMapping.source_feature_id == req.source_feature_id)).first() if run else None
    if mapping is not None:
        caps = {c.name: c for c in db.scalars(select(BusinessCapability).where(BusinessCapability.project_id == req.project_id))}
        _sync_one(db, req, mapping, run, caps)
    else:
        _refresh(req, latest_outcome(db, req) or Outcome.UNDETERMINED, req.source_feature.status)
    db.flush()


PERSON_OUTCOMES = (Outcome.EQUIVALENT, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS, Outcome.PARTIAL, Outcome.NOT_EQUIVALENT)


def record_assessment(db: Session, req: MigrationRequirement, *, outcome: Outcome, rationale: str, by: str) -> EquivalenceAssessment:
    """A person's own judgement of how far the target meets the requirement, for what no analysis can say (a feature listed
    in a table, with nothing in the code to read). It is added to the history like the tool's, and the newest one counts;
    a person still has to approve the requirement and accept the assessment. Raises RequirementError."""
    if outcome not in PERSON_OUTCOMES:
        raise RequirementError(422, "outcome_not_allowed", "A person records one of: equivalent, equivalent with approved deviations, partial, not equivalent")
    text = rationale.strip()
    if not text:
        raise RequirementError(422, "rationale_required", "An assessment needs the reasons it rests on")
    last = _latest_assessment(db, req.id)
    new = EquivalenceAssessment(id=new_id(), requirement_id=req.id, analysis_run_id=None, outcome=outcome, confidence=1.0, rationale=text,
                                differences=[], source_commits=list(req.source_commits or []), target_commits=list(req.target_commits or []),
                                created_by=by)
    db.add(new)
    if last is not None:
        last.superseded_by = new.id
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id,
                    decision="ASSESSMENT_RECORDED", comment=f"{outcome}: {text}", reviewer=by, reviewer_role="DOMAIN_EXPERT", created_by=by))
    db.flush()
    _refresh(req, outcome, req.source_feature.status)
    db.flush()
    return new


def summary(db: Session, req: MigrationRequirement) -> dict[str, Any]:
    return {"id": req.id, "transformation_type": req.transformation_type, "transformation_proposed": req.transformation_proposed,
            "migration_status": req.migration_status, "lifecycle_state": req.lifecycle_state,
            "outcome": latest_outcome(db, req), "blocker": req.blocker}
