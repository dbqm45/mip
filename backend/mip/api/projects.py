"""P0 — Projects, Applications, Repositories, Scans/Snapshots."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..enums import AppRole, JobStatus, MigrationStatus
from ..models import AnalysisRun, Application, Feature, Project, Repository, RepositorySnapshot
from ..schemas import (
    Accepted,
    ApplicationCreate,
    ApplicationOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
    RepositoryCreate,
    RepositoryOut,
    ScanRequest,
    SnapshotOut,
)
from ..services import jobs, orchestrator
from .common import ApiError, current_user, get_or_404

router = APIRouter(tags=["projects"])


def _progress(db: Session, project_id: str) -> tuple[int, float | None]:
    src = db.scalars(
        select(Feature).join(Application).where(
            Application.project_id == project_id, Application.role == AppRole.SOURCE, Feature.active.is_(True)
        )
    ).all()
    if not src:
        return 0, None
    done = sum(f.status in (MigrationStatus.FUNCTIONALLY_VERIFIED, MigrationStatus.IMPLEMENTED,
                            MigrationStatus.DIFFERENT_BY_DESIGN) for f in src)
    partial = sum(f.status == MigrationStatus.PARTIALLY_MIGRATED for f in src)
    return len(src), round((done + 0.5 * partial) / len(src), 3)


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = Project(name=body.name, description=body.description, config=body.config, created_by=user)
    db.add(p)
    db.commit()
    return p


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Project).order_by(Project.created_at.desc())):
        n_feat, progress = _progress(db, p.id)
        last = db.scalars(select(AnalysisRun).where(AnalysisRun.project_id == p.id)
                          .order_by(AnalysisRun.created_at.desc()).limit(1)).first()
        n_repos = db.scalar(select(func.count(Repository.id)).join(Application).where(Application.project_id == p.id))
        out.append(ProjectSummary(
            **ProjectOut.model_validate(p).model_dump(),
            applications=len(p.applications), repositories=n_repos or 0, source_features=n_feat, progress=progress,
            last_analysis_status=last.status if last else None,
            last_analysis_at=(last.finished_at or last.created_at) if last else None,
        ))
    return out


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Project, project_id)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, body: ProjectUpdate, db: Session = Depends(get_db)):
    p = get_or_404(db, Project, project_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    return p


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Project, project_id))
    db.commit()


# ---------------------------------------------------------------- applications


@router.post("/projects/{project_id}/applications", response_model=ApplicationOut, status_code=201)
def create_application(project_id: str, body: ApplicationCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Project, project_id)
    app = Application(project_id=project_id, name=body.name, role=body.role, description=body.description, created_by=user)
    db.add(app)
    db.commit()
    return app


@router.get("/projects/{project_id}/applications", response_model=list[ApplicationOut])
def list_applications(project_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Project, project_id)
    return db.scalars(select(Application).where(Application.project_id == project_id).order_by(Application.role)).all()


@router.get("/applications/{application_id}", response_model=ApplicationOut)
def get_application(application_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, Application, application_id)


@router.delete("/applications/{application_id}", status_code=204)
def delete_application(application_id: str, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Application, application_id))
    db.commit()


# ---------------------------------------------------------------- repositories


def _repo_out(db: Session, r: Repository) -> RepositoryOut:
    latest = db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == r.id)
                        .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()
    out = RepositoryOut.model_validate(r)
    out.latest_snapshot = SnapshotOut.model_validate(latest) if latest else None
    return out


@router.post("/applications/{application_id}/repositories", response_model=RepositoryOut, status_code=201)
def create_repository(application_id: str, body: RepositoryCreate, db: Session = Depends(get_db), user: str = Depends(current_user)):
    get_or_404(db, Application, application_id)
    r = Repository(application_id=application_id, name=body.name, provider_url=body.provider_url,
                   default_branch=body.default_branch, kind=body.kind, created_by=user)
    db.add(r)
    db.commit()
    return _repo_out(db, r)


@router.get("/applications/{application_id}/repositories", response_model=list[RepositoryOut])
def list_repositories(application_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Application, application_id)
    repos = db.scalars(select(Repository).where(Repository.application_id == application_id).order_by(Repository.name)).all()
    return [_repo_out(db, r) for r in repos]


@router.delete("/repositories/{repository_id}", status_code=204)
def delete_repository(repository_id: str, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Repository, repository_id))
    db.commit()


@router.post("/repositories/{repository_id}/scans", response_model=Accepted, status_code=202)
def start_scan(repository_id: str, body: ScanRequest | None = None, db: Session = Depends(get_db), user: str = Depends(current_user)):
    r = get_or_404(db, Repository, repository_id)
    busy = db.scalars(select(RepositorySnapshot).where(
        RepositorySnapshot.repository_id == r.id,
        RepositorySnapshot.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))).first()
    if busy:
        raise ApiError(409, "scan_in_progress", "A scan of this repository is already running", {"snapshot_id": busy.id})
    snap = RepositorySnapshot(repository_id=r.id, branch=(body.branch if body else None) or r.default_branch,
                              status=JobStatus.QUEUED, created_by=user)
    db.add(snap)
    db.commit()
    jobs.submit(orchestrator.run_scan, snap.id)
    return Accepted(id=snap.id, status=JobStatus.QUEUED, status_url=f"/api/v1/snapshots/{snap.id}")


@router.get("/repositories/{repository_id}/snapshots", response_model=list[SnapshotOut])
def list_snapshots(repository_id: str, db: Session = Depends(get_db)):
    get_or_404(db, Repository, repository_id)
    return db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repository_id)
                      .order_by(RepositorySnapshot.created_at.desc())).all()


@router.get("/snapshots/{snapshot_id}", response_model=SnapshotOut)
def get_snapshot(snapshot_id: str, db: Session = Depends(get_db)):
    return get_or_404(db, RepositorySnapshot, snapshot_id)


@router.get("/snapshots/{snapshot_id}/artifacts")
def snapshot_artifacts(snapshot_id: str, kind: str | None = None, db: Session = Depends(get_db)):
    snap = get_or_404(db, RepositorySnapshot, snapshot_id)
    items = snap.artifacts or []
    return [a for a in items if kind is None or a.get("kind") == kind]
