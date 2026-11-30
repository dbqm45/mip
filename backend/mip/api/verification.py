"""P2 — Verification."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import AppRole, VerificationResult
from ..models import Application, Feature, Project, Repository, VerificationRun
from ..schemas import Accepted, VerificationCreate, VerificationOut
from ..services import jobs, status, verification
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["verification"])


@router.post("/features/{feature_id}/verification-runs", response_model=Accepted, status_code=202)
def start_verification(feature_id: str, body: VerificationCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    f = get_or_404(db, Feature, feature_id)
    project_id = f.application.project_id
    target_app = db.scalars(select(Application).where(Application.project_id == project_id, Application.role == AppRole.TARGET)).first()
    if body.repository_id:
        repo = get_or_404(db, Repository, body.repository_id)
    else:
        # default: the target repository that holds most evidence of this feature (or of its mapped targets)
        names = [e.repository for e in f.evidence]
        repos = target_app.repositories if target_app else []
        repo = max(repos, key=lambda r: names.count(r.name), default=None)
    if repo is None:
        raise ApiError(422, "repository_required", "Specify repository_id of a target (A) repository")
    if repo.application.role != AppRole.TARGET:
        raise ApiError(422, "target_repository_required", "Verification must run against a target (A) repository")
    run = VerificationRun(feature_id=f.id, repository_id=repo.id, command=body.command, test_suite=body.test_suite,
                          environment=body.environment, result=VerificationResult.QUEUED, created_by=user)
    db.add(run)
    db.commit()
    jobs.submit(verification.run_verification, run.id)
    return Accepted(id=run.id, status=VerificationResult.QUEUED, status_url=f"/api/v1/verification-runs/{run.id}")


@router.get("/verification-runs/{run_id}", response_model=VerificationOut)
def get_verification(run_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, VerificationRun, run_id)


@router.get("/features/{feature_id}/verification-runs", response_model=list[VerificationOut])
def feature_verifications(feature_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Feature, feature_id)
    return db.scalars(select(VerificationRun).where(VerificationRun.feature_id == feature_id)
                      .order_by(VerificationRun.created_at.desc())).all()


@router.get("/projects/{project_id}/verification-runs", response_model=list[dict])
def project_verifications(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    rows = db.execute(
        select(VerificationRun, Feature).join(Feature, Feature.id == VerificationRun.feature_id).join(Application)
        .where(Application.project_id == project_id).order_by(VerificationRun.created_at.desc()).limit(200)
    ).all()
    run = status.latest_completed_analysis(db, project_id)
    current = set((run.snapshots or {}).get("target_commits", [])) if run else set()
    return [
        {**VerificationOut.model_validate(v).model_dump(mode="json"), "feature_name": f.name,
         "feature_key": f.key, "on_current_snapshot": v.commit_sha in current}
        for v, f in rows
    ]
