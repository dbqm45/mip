"""Migration status computation.

Rules (design doc, section 1 and 5.2):
  * FUNCTIONALLY_VERIFIED only from a PASSED verification run executed on a target snapshot that
    belongs to the analysed state (commit SHA match) - never from AI output or a human click.
  * DIFFERENT_BY_DESIGN only from an explicit human decision.
  * Ambiguous mappings stay REQUIRES_REVIEW until a human decides.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import Coverage, Dimension, JobStatus, MigrationStatus, RelationType, ReviewStatus, VerificationResult
from ..models import AnalysisRun, Feature, FeatureMapping, VerificationRun


def latest_completed_analysis(db: Session, project_id: str) -> AnalysisRun | None:
    return db.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.project_id == project_id, AnalysisRun.status == JobStatus.COMPLETED)
        .order_by(AnalysisRun.finished_at.desc())
        .limit(1)
    ).first()


def _latest_verification(db: Session, feature_id: str) -> VerificationRun | None:
    return db.scalars(
        select(VerificationRun)
        .where(VerificationRun.feature_id == feature_id,
               VerificationRun.result.in_([VerificationResult.PASSED, VerificationResult.FAILED, VerificationResult.ERROR]))
        .order_by(VerificationRun.finished_at.desc())
        .limit(1)
    ).first()


def _passed_on(db: Session, feature_id: str, valid_commits: set[str]) -> bool:
    run = _latest_verification(db, feature_id)
    return bool(run and run.result == VerificationResult.PASSED and run.commit_sha in valid_commits)


def compute_source_status(db: Session, m: FeatureMapping, target_commits: set[str]) -> MigrationStatus:
    if m.review_status == ReviewStatus.DIFFERENT_BY_DESIGN:
        return MigrationStatus.DIFFERENT_BY_DESIGN
    if m.review_status == ReviewStatus.REJECTED or m.relation_type == RelationType.NO_EQUIVALENT:
        return MigrationStatus.NOT_STARTED
    if m.review_required and m.review_status in (ReviewStatus.PENDING, ReviewStatus.NEEDS_REVIEW):
        return MigrationStatus.REQUIRES_REVIEW
    functional = next(
        (t.coverage for t in m.targets if t.target_feature_id is None and t.coverage_dimension == Dimension.FUNCTIONAL),
        Coverage.NONE,
    )
    target_ids = [t.target_feature_id for t in m.targets if t.target_feature_id]
    verified = _passed_on(db, m.source_feature_id, target_commits) or (
        bool(target_ids) and all(_passed_on(db, tid, target_commits) for tid in target_ids)
    )
    if functional == Coverage.FULL:
        return MigrationStatus.FUNCTIONALLY_VERIFIED if verified else MigrationStatus.IMPLEMENTED
    return MigrationStatus.PARTIALLY_MIGRATED


def recompute_project(db: Session, project_id: str) -> None:
    run = latest_completed_analysis(db, project_id)
    if run is None:
        return
    target_commits = set((run.snapshots or {}).get("target_commits", []))
    mappings = db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)).all()
    for m in mappings:
        m.source_feature.status = compute_source_status(db, m, target_commits)
    # Target-side features: identified, or verified when tests pass on the analysed snapshot.
    targets = db.scalars(select(Feature).where(Feature.application_id == run.target_application_id)).all()
    for f in targets:
        f.status = MigrationStatus.FUNCTIONALLY_VERIFIED if _passed_on(db, f.id, target_commits) else MigrationStatus.IDENTIFIED
    db.flush()
    # Requirements and their assessments are derived from the statuses just computed.
    from . import requirements

    requirements.sync_requirements(db, project_id)
