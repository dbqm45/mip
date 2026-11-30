"""Create a demo project analysing the sample applications in ./samples (python -m mip.seed)."""

from __future__ import annotations

import argparse

from sqlalchemy import select

from .db import SessionLocal, init_db
from .enums import AnalysisScope, AppRole, JobStatus, RepoKind
from .models import AnalysisRun, Application, Project, Repository
from .services import orchestrator

DEMO_NAME = "Demo: Customer Platform B → A"

SOURCE_REPOS = [
    ("customer-service", "samples/app-b/customer-service", RepoKind.BACKEND),
    ("order-service", "samples/app-b/order-service", RepoKind.BACKEND),
    ("reporting-service", "samples/app-b/reporting-service", RepoKind.BACKEND),
    ("b-frontend", "samples/app-b/frontend", RepoKind.FRONTEND),
]
TARGET_REPOS = [
    ("account-service", "samples/app-a/account-service", RepoKind.BACKEND),
    ("profile-service", "samples/app-a/profile-service", RepoKind.BACKEND),
    ("order-management", "samples/app-a/order-management", RepoKind.BACKEND),
    ("a-frontend", "samples/app-a/frontend", RepoKind.FRONTEND),
]


def seed(reset: bool = False) -> str:
    init_db()
    with SessionLocal() as db:
        existing = db.scalars(select(Project).where(Project.name == DEMO_NAME)).first()
        if existing and not reset:
            print(f"Demo project already exists: {existing.id}")
            return existing.id
        if existing:
            db.delete(existing)
            db.commit()
        p = Project(name=DEMO_NAME, description="Przykładowa migracja: aplikacja B (źródło) do aplikacji A (cel). "
                    "Repozytoria demonstracyjne z katalogu samples/.", config={})
        db.add(p)
        db.flush()
        b = Application(project_id=p.id, name="Aplikacja B (legacy)", role=AppRole.SOURCE)
        a = Application(project_id=p.id, name="Aplikacja A (docelowa)", role=AppRole.TARGET)
        db.add_all([a, b])
        db.flush()
        for app, repos in ((b, SOURCE_REPOS), (a, TARGET_REPOS)):
            for name, path, kind in repos:
                db.add(Repository(application_id=app.id, name=name, provider_url=path, kind=kind, default_branch="main"))
        run = AnalysisRun(project_id=p.id, source_application_id=b.id, target_application_id=a.id,
                          scope=[s.value for s in AnalysisScope], status=JobStatus.QUEUED, snapshots={})
        db.add(run)
        db.commit()
        pid, rid = p.id, run.id
    orchestrator.run_analysis(rid)
    with SessionLocal() as db:
        run = db.get(AnalysisRun, rid)
        print(f"Demo project {pid}: analysis {run.status} {run.summary and {k: v for k, v in run.summary.items() if k != 'architecture'}}")
        if run.error:
            print("Error:", run.error)
    return pid


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="recreate the demo project")
    seed(ap.parse_args().reset)
