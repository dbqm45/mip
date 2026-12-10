"""Feature readiness: can this feature move to the target, and if not, why not (docs/plan.md, section 5).

Derived from the requirement, its latest assessment and the decisions recorded on it; never set by hand. The reason is
one plain sentence a person who does not know the system can read. "I do not know" is a verdict of its own and is never
turned into READY.

Precedence, strongest first: out of scope, blocked, waiting for someone, then what the assessment says. A requirement with
variants (Transit, Home, Workplace) is read through them: it can move where every variant can, so its verdict is the worst of
theirs, and its own assessment is not read.
"""

from __future__ import annotations

from ..enums import AssessmentOutcome as Outcome
from ..enums import Scope, TransformationType, Verdict
from ..enums import RequirementState as State
from ..models import MigrationRequirement, Prerequisite, Question, Variant
from . import prerequisites as prereq_svc
from . import questions as question_svc

ACCEPTABLE = (Outcome.EQUIVALENT, Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS)
LEFT_OUT = (State.WITHDRAWN, State.CLOSED)
# How bad a verdict is, for the worst of several: not knowing is better than knowing that something is missing.
RANK = {Verdict.READY: 1, Verdict.UNKNOWN: 2, Verdict.NEEDS_WORK: 3, Verdict.BLOCKED: 4}


def is_live(req: MigrationRequirement) -> bool:
    """A requirement that still counts: not withdrawn, not closed and not left out of scope."""
    return req.lifecycle_state not in LEFT_OUT and req.scope != Scope.OUT_OF_SCOPE


def _awaited(questions: list[Question]) -> str:
    who = sorted({q.asked_of for q in questions})
    count = f" ({len(questions)} open questions)" if len(questions) > 1 else ""
    return f"Waiting for an answer from {', '.join(who)}{count}."


def _waits(prerequisites: list[Prerequisite]) -> str:
    first = prerequisites[0]
    more = f" (and {len(prerequisites) - 1} more)" if len(prerequisites) > 1 else ""
    return f"Waiting for {prereq_svc.who(first)}: {first.title.rstrip('.')}{more}."


def variant_verdict(variant: Variant, open_questions: list[Question] | tuple[Question, ...] = ()) -> tuple[str, str]:
    """The verdict and its reason for one variant: its own open BLOCKING questions, then the assessment a person recorded."""
    holding = question_svc.blocking([q for q in open_questions if q.variant_id == variant.id])
    if holding:
        return Verdict.NEEDS_WORK, _awaited(holding)
    if variant.outcome in ACCEPTABLE:
        return Verdict.READY, variant.rationale or "Can move."
    if variant.outcome == Outcome.PARTIAL:
        return Verdict.NEEDS_WORK, variant.rationale or "The target covers only part of it."
    if variant.outcome == Outcome.NOT_EQUIVALENT:
        return Verdict.NEEDS_WORK, variant.rationale or "The target has no equivalent yet."
    return Verdict.UNKNOWN, "Nobody has judged this yet."


def verdict_for(req: MigrationRequirement, outcome: str | None, outcome_rationale: str | None = None,
                open_questions: list[Question] | tuple[Question, ...] = (),
                variants: list[Variant] | tuple[Variant, ...] = (),
                prerequisites: list[Prerequisite] | tuple[Prerequisite, ...] = ()) -> tuple[str, str]:
    """The verdict and its reason for one requirement, given the outcome of its latest assessment, its open questions, its
    variants and its prerequisites.

    Only an open BLOCKING question holds the feature back; a LATER one does not change the verdict. A question about one
    variant holds back that variant, one about the requirement holds back all of it. A prerequisite holds it back while it is
    open and stated or assumed; an unverified lead is shown elsewhere and holds nothing."""
    if req.scope == Scope.OUT_OF_SCOPE:
        return Verdict.OUT_OF_SCOPE, f"Left out of scope: {req.scope_reason or 'no reason recorded'}."
    if req.lifecycle_state in LEFT_OUT:
        return Verdict.OUT_OF_SCOPE, "The requirement was withdrawn."
    if req.blocker:
        who = f" Waiting for {req.needs_input_from}." if req.needs_input_from else ""
        return Verdict.BLOCKED, f"Blocked: {req.blocker.strip().rstrip('.')}.{who}"
    holding = question_svc.blocking([q for q in open_questions if q.variant_id is None])
    if holding:
        return Verdict.NEEDS_WORK, _awaited(holding)
    if req.needs_input_from:  # the free text of before questions existed
        return Verdict.NEEDS_WORK, f"Waiting for an answer from {req.needs_input_from}."
    waits = prereq_svc.holding(prerequisites)
    if waits:
        return Verdict.NEEDS_WORK, _waits(waits)
    if req.lifecycle_state == State.NEEDS_REVIEW:
        return Verdict.NEEDS_WORK, "The evidence changed after a person accepted it; it needs a new decision."

    if variants:
        results = [(v.name, *variant_verdict(v, open_questions)) for v in variants]
        worst = max(results, key=lambda r: RANK[r[1]])[1]
        if worst == Verdict.READY:
            if req.lifecycle_state == State.DRAFT:
                return Verdict.NEEDS_WORK, "Every variant can move, but a person has not approved the requirement yet."
            return Verdict.READY, "Can move in every variant (" + ", ".join(r[0] for r in results) + ")."
        return worst, "; ".join(f"{n}: {why.rstrip('.')}" for n, v, why in results if v != Verdict.READY) + "."

    if outcome in ACCEPTABLE:
        if req.lifecycle_state == State.DRAFT:
            return Verdict.NEEDS_WORK, "The target looks equivalent, but a person has not approved the requirement yet."
        if req.transformation_type == TransformationType.RETIRED_BY_DESIGN:
            return Verdict.READY, "Retired on purpose; nothing has to move."
        if outcome == Outcome.EQUIVALENT_WITH_APPROVED_DEVIATIONS:
            return Verdict.READY, "Can move; a person accepted the differences."
        return Verdict.READY, "Can move; the target does the same and a test confirms it."
    if outcome == Outcome.PARTIAL:
        return Verdict.NEEDS_WORK, outcome_rationale or "The target covers only part of it."
    if outcome == Outcome.NOT_EQUIVALENT:
        return Verdict.NEEDS_WORK, outcome_rationale or "The target has no equivalent yet."
    return Verdict.UNKNOWN, outcome_rationale or "Not enough is known yet to say."


def is_classified(req: MigrationRequirement, verdict: str) -> bool:
    """Has the exit question been answered for this requirement? A verdict other than UNKNOWN, a sunset blocker answer, and,
    when it still needs work, a named owner (a probable one counts: it is named, and its certainty is shown beside it)."""
    if verdict == Verdict.UNKNOWN or req.sunset_blocker == "UNKNOWN":
        return False
    return verdict != Verdict.NEEDS_WORK or bool(req.owner_team)
