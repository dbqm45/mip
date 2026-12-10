"""Replacement readiness: can the source application be switched off? (todo/replacement-readiness.md)

A reading, never a decision. A criterion nobody can evidence is UNKNOWN, not met. The verdict is READY only when every
criterion is MET. Criteria the tool cannot see are attested by a person; an attestation made on other commits than the
latest analysis is stale and counts as UNKNOWN until confirmed again.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import AssessmentOutcome as Outcome
from ..enums import GapStatus, MigrationStatus, Severity, SunsetBlocker, TransformationType
from ..enums import RequirementState as State
from ..enums import RequirementStatus as Status
from ..models import FeatureMapping, MigrationRequirement, ReadinessAttestation
from . import prerequisites as prereq_svc
from . import questions as question_svc
from . import requirements as req_svc
from . import variants as variant_svc
from . import status as status_svc
from . import verdict as verdict_svc

MET, NOT_MET, UNKNOWN = "MET", "NOT_MET", "UNKNOWN"

DERIVED = {
    "requirements_decided": "Every requirement is decided",
    "functional_equivalence": "Functional equivalence",
    "open_gaps": "No open critical or high gaps",
    "tests_and_evidence": "Tests passed on the analysed commit",
    "blockers": "Nothing is blocked",
    "inventory_classified": "Every feature in scope is classified",
}
ATTESTED = {
    "business_rules": ("Business rules are preserved", "Behavioral analysis is not available yet; a person confirms the rules."),
    "risks_dependencies": ("Risks and dependencies are understood", "Services the tool does not analyse and other dependants of B."),
    "data_migration": ("Data is migrated and reconciled", "Migration of the data and its reconciliation with B."),
    "operational": ("Operationally ready", "Monitoring, support, runbooks and a way back."),
    "business_signoff": ("Business owner accepts", "Cannot be given while a derived criterion is not met."),
    "technical_signoff": ("Technical owner accepts", "Cannot be given while a derived criterion is not met."),
}
SIGNOFFS = ("business_signoff", "technical_signoff")


class ReadinessError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def _derived(db: Session, project_id: str, run) -> dict[str, tuple[str, str, list[str]]]:
    reqs = list(db.scalars(select(MigrationRequirement).where(MigrationRequirement.project_id == project_id)))
    live = [r for r in reqs if verdict_svc.is_live(r)]  # left out of scope or withdrawn: not counted
    out: dict[str, tuple[str, str, list[str]]] = {}
    if not live or run is None:
        why = "No analysis yet." if run is None else "There are no requirements in scope yet."
        return {k: (UNKNOWN, why, []) for k in DERIVED}

    undecided = [r for r in live if r.lifecycle_state != State.SATISFIED]
    out["requirements_decided"] = (
        (MET, f"All {len(live)} requirements are accepted.", []) if not undecided else
        (NOT_MET, f"{len(undecided)} of {len(live)} requirements are not accepted yet.", [r.source_feature.name for r in undecided[:5]]))

    outcomes = {r.id: req_svc.latest_outcome(db, r) for r in live}
    bad = [r for r in live if outcomes[r.id] in (Outcome.PARTIAL, Outcome.NOT_EQUIVALENT)]
    unclear = [r for r in live if outcomes[r.id] not in (Outcome.EQUIVALENT, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS,
                                                         Outcome.PARTIAL, Outcome.NOT_EQUIVALENT)]
    if bad:
        out["functional_equivalence"] = (NOT_MET, f"{len(bad)} of {len(live)} are partial or not equivalent.", [r.source_feature.name for r in bad[:5]])
    elif unclear:
        out["functional_equivalence"] = (UNKNOWN, f"{len(unclear)} of {len(live)} cannot be judged yet.", [r.source_feature.name for r in unclear[:5]])
    else:
        out["functional_equivalence"] = (MET, f"All {len(live)} are equivalent.", [])

    mappings = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)).all()
    open_gaps = [g for m in mappings for g in m.gaps if g.status in (GapStatus.OPEN, GapStatus.IN_PROGRESS)]
    severe = [g for g in open_gaps if g.severity in (Severity.CRITICAL, Severity.HIGH)]
    out["open_gaps"] = (NOT_MET, f"{len(severe)} critical or high gaps are open ({len(open_gaps) - len(severe)} lower ones besides).", [g.title for g in severe[:5]]) \
        if severe else (MET, f"No critical or high gaps are open ({len(open_gaps)} lower ones).", [])

    needing_test = [r for r in live if r.transformation_type != TransformationType.RETIRED_BY_DESIGN]
    untested = [r for r in needing_test if r.source_feature.status != MigrationStatus.FUNCTIONALLY_VERIFIED]
    out["tests_and_evidence"] = (MET, f"All {len(needing_test)} features that stay have a passing test.", []) if not untested else (
        NOT_MET, f"{len(untested)} of {len(needing_test)} features have no passing test on the analysed commit.", [r.source_feature.name for r in untested[:5]])

    # A sunset blocker stops the switch-off until the feature is accepted; after that it no longer blocks.
    blocked = [r for r in live if r.migration_status == Status.BLOCKED]
    stopping = [r for r in live if r.sunset_blocker == SunsetBlocker.YES and r.lifecycle_state != State.SATISFIED and r not in blocked]
    items = [f"{r.source_feature.name}: {r.blocker}" for r in blocked[:5]] + [f"{r.source_feature.name}: sunset blocker" for r in stopping[:5]]
    out["blockers"] = (NOT_MET, f"{len(blocked)} blocked and {len(stopping)} sunset blocker(s) not yet accepted.", items[:5]) \
        if blocked or stopping else (MET, "Nothing is blocked.", [])

    open_qs = question_svc.open_by_requirement(db, project_id)
    variants = variant_svc.by_requirement(db, project_id)
    prerequisites = prereq_svc.by_requirement(db, project_id)
    unclassified = [r for r in live if not verdict_svc.is_classified(
        r, verdict_svc.verdict_for(r, outcomes[r.id], None, open_qs.get(r.id, []), variants.get(r.id, []), prerequisites.get(r.id, []))[0])]
    done = len(live) - len(unclassified)
    what = "a verdict, a sunset blocker answer and, if they need work, an owner"
    out["inventory_classified"] = (MET, f"All {len(live)} features in scope have {what}.", []) if not unclassified else (
        UNKNOWN, f"{done} of {len(live)} features in scope have {what}.", [r.source_feature.name for r in unclassified[:5]])
    return out


def _latest_attestations(db: Session, project_id: str) -> dict[str, ReadinessAttestation]:
    latest: dict[str, ReadinessAttestation] = {}
    for a in db.scalars(select(ReadinessAttestation).where(ReadinessAttestation.project_id == project_id)
                        .order_by(ReadinessAttestation.created_at.desc())):
        latest.setdefault(a.criterion, a)
    return latest


def build(db: Session, project_id: str) -> dict[str, Any]:
    run = status_svc.latest_completed_analysis(db, project_id)
    snaps = (run.snapshots or {}) if run else {}
    src, tgt = list(snaps.get("source_commits", [])), list(snaps.get("target_commits", []))
    derived = _derived(db, project_id, run)
    attested = _latest_attestations(db, project_id)

    criteria: list[dict[str, Any]] = []
    for key, title in DERIVED.items():
        s, detail, items = derived[key]
        criteria.append({"key": key, "title": title, "kind": "derived", "status": s, "detail": detail, "items": items, "attestation": None})
    for key, (title, hint) in ATTESTED.items():
        a = attested.get(key)
        stale = bool(a and run and (a.source_commits != src or a.target_commits != tgt))
        s = UNKNOWN if a is None or stale else a.status
        detail = (hint if a is None else f"{'Stale: made on other commits than the latest analysis. ' if stale else ''}{a.comment}")
        criteria.append({"key": key, "title": title, "kind": "attested", "status": s, "detail": detail, "items": [], "hint": hint,
                         "attestation": None if a is None else {"status": a.status, "comment": a.comment, "by": a.attested_by, "role": a.role,
                                                                "at": a.created_at, "stale": stale}})
    statuses = [c["status"] for c in criteria]
    verdict = "NOT_READY" if NOT_MET in statuses else "READY" if all(s == MET for s in statuses) and run else "UNDETERMINED"
    counts = {s: statuses.count(s) for s in (MET, NOT_MET, UNKNOWN)}
    return {"verdict": verdict, "counts": counts, "criteria": criteria,
            "analysis": {"id": run.id, "finished_at": run.finished_at, "source_commits": src, "target_commits": tgt} if run else None}


def attest(db: Session, project_id: str, criterion: str, status: str, comment: str, by: str, role: str) -> ReadinessAttestation:
    if criterion not in ATTESTED:
        raise ReadinessError(422, "unknown_criterion", f"{criterion} is evaluated from data and cannot be attested")
    if status not in (MET, NOT_MET):
        raise ReadinessError(422, "invalid_status", "An attestation is MET or NOT_MET")
    if not comment.strip():
        raise ReadinessError(422, "comment_required", "An attestation needs a comment saying what it rests on")
    run = status_svc.latest_completed_analysis(db, project_id)
    if run is None:
        raise ReadinessError(409, "no_analysis", "Run an analysis first: an attestation is tied to the analysed commits")
    if criterion in SIGNOFFS and status == MET:
        failing = [k for k, (s, _, _) in _derived(db, project_id, run).items() if s == NOT_MET]
        if failing:
            raise ReadinessError(409, "criteria_not_met", f"Cannot sign off while these criteria are not met: {', '.join(failing)}")
    snaps = run.snapshots or {}
    row = ReadinessAttestation(project_id=project_id, criterion=criterion, status=status, comment=comment.strip(), attested_by=by,
                               role=role, source_commits=list(snaps.get("source_commits", [])),
                               target_commits=list(snaps.get("target_commits", [])), created_by=by)
    db.add(row)
    db.flush()
    return row
