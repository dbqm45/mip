"""Open questions on requirements (todo #22): put, answered or dropped by people; read by the verdict and the queue.

An answer or a drop is also written to the decision history of the requirement, so that the history tells the whole story.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import QuestionStatus, QuestionWeight
from ..models import Decision, Gap, MigrationRequirement, Question, Variant, utcnow

# Written to the decision history; they are not transitions of the requirement, so they are not in RequirementDecision.
QUESTION_ASKED, QUESTION_ANSWERED, QUESTION_DROPPED = "QUESTION_ASKED", "QUESTION_ANSWERED", "QUESTION_DROPPED"


class QuestionError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


def open_by_requirement(db: Session, project_id: str) -> dict[str, list[Question]]:
    """The open questions of a project, per requirement, the oldest first."""
    out: dict[str, list[Question]] = {}
    for q in db.scalars(select(Question).where(Question.project_id == project_id, Question.status == QuestionStatus.OPEN)
                        .order_by(Question.created_at)):
        out.setdefault(q.requirement_id, []).append(q)
    return out


def open_for(db: Session, requirement_id: str) -> list[Question]:
    return list(db.scalars(select(Question).where(Question.requirement_id == requirement_id, Question.status == QuestionStatus.OPEN)
                           .order_by(Question.created_at)))


def blocking(questions: list[Question] | tuple[Question, ...]) -> list[Question]:
    return [q for q in questions if q.weight == QuestionWeight.BLOCKING]


def _log(db: Session, req: MigrationRequirement, kind: str, text: str, by: str) -> None:
    db.add(Decision(project_id=req.project_id, source_feature_id=req.source_feature_id, requirement_id=req.id, decision=kind,
                    comment=text, reviewer=by, reviewer_role=None, created_by=by))


def ask(db: Session, req: MigrationRequirement, *, text: str, asked_of: str, weight: QuestionWeight, by: str,
        due: datetime | None = None, external_ref: str | None = None, gap_id: str | None = None,
        variant_id: str | None = None) -> Question:
    text, asked_of = text.strip(), asked_of.strip()
    if not text or not asked_of:
        raise QuestionError(422, "question_incomplete", "A question needs its text and the person or team it is put to")
    if gap_id is not None:
        gap = db.get(Gap, gap_id)
        if gap is None or gap.requirement_id != req.id:
            raise QuestionError(422, "gap_not_of_requirement", "That gap does not belong to this requirement")
    variant = None
    if variant_id is not None:
        variant = db.get(Variant, variant_id)
        if variant is None or variant.requirement_id != req.id:
            raise QuestionError(422, "variant_not_of_requirement", "That variant does not belong to this requirement")
    q = Question(project_id=req.project_id, requirement_id=req.id, gap_id=gap_id, variant_id=variant_id, text=text, asked_of=asked_of,
                 weight=weight, status=QuestionStatus.OPEN, due=due, external_ref=(external_ref or "").strip() or None, created_by=by)
    db.add(q)
    _log(db, req, QUESTION_ASKED, f"To {asked_of}{f' about {variant.name}' if variant else ''}: {text}", by)
    db.flush()
    return q


def answer(db: Session, q: Question, *, answer: str, source: str, by: str) -> Question:
    if q.status != QuestionStatus.OPEN:
        raise QuestionError(409, "not_open", f"The question is already {q.status.lower()}")
    answer, source = answer.strip(), source.strip()
    if not answer or not source:
        raise QuestionError(422, "answer_incomplete", "An answer needs its text and where it comes from")
    q.status, q.answer, q.answer_source, q.answered_by, q.answered_at = QuestionStatus.ANSWERED, answer, source, by, utcnow()
    _log(db, q.requirement, QUESTION_ANSWERED, f"{q.asked_of} answered: {answer} (source: {source})", by)
    db.flush()
    return q


def drop(db: Session, q: Question, *, reason: str, by: str) -> Question:
    if q.status != QuestionStatus.OPEN:
        raise QuestionError(409, "not_open", f"The question is already {q.status.lower()}")
    if not reason.strip():
        raise QuestionError(422, "reason_required", "Dropping a question needs a reason")
    q.status, q.drop_reason = QuestionStatus.DROPPED, reason.strip()
    _log(db, q.requirement, QUESTION_DROPPED, f"Dropped the question to {q.asked_of}: {reason.strip()}", by)
    db.flush()
    return q
