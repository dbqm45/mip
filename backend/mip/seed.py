"""Demo project on the bundled sample repositories (./samples) — explore MIP without your own repositories.

    python -m mip.seed            # create the demo project if it does not exist
    python -m mip.seed --reset    # recreate it

The demo is a realistic walk-through, not static fixtures: the sample repositories are scanned and analysed
by the real pipeline. On top of that the script records what a team would have done in the meantime:
reviewer decisions, backlog updates and two real test runs (one passing, one failing). The second analysis
uses the offline "demo" mapping provider, which imitates the LLM judge without calling any API (cost 0).
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading

from sqlalchemy import select

from .db import SessionLocal, init_db
from .enums import AnalysisScope, AppRole, DecisionType, Dimension, GapStatus, JobStatus, RecommendationStatus, RepoKind
from .models import AnalysisRun, Application, Feature, FeatureMapping, Project, Repository, VerificationRun
from .schemas import RecommendationUpdate, ReviewRequest
from .services import orchestrator, status, verification

log = logging.getLogger("mip.seed")

DEMO_NAME = "Demo: Customer Platform B → A"
DEMO_DESCRIPTION = ("Sample migration of application B (legacy, Java/Python/Node microservices) to application A. "
                    "Demo repositories from the samples/ directory — no need to connect your own repositories.")

SOURCE_REPOS = [
    ("customer-service", "samples/app-b/customer-service", RepoKind.BACKEND),
    ("order-service", "samples/app-b/order-service", RepoKind.BACKEND),
    ("billing-service", "samples/app-b/billing-service", RepoKind.BACKEND),
    ("notification-service", "samples/app-b/notification-service", RepoKind.BACKEND),
    ("reporting-service", "samples/app-b/reporting-service", RepoKind.BACKEND),
    ("b-frontend", "samples/app-b/frontend", RepoKind.FRONTEND),
]
TARGET_REPOS = [
    ("account-service", "samples/app-a/account-service", RepoKind.BACKEND),
    ("profile-service", "samples/app-a/profile-service", RepoKind.BACKEND),
    ("order-management", "samples/app-a/order-management", RepoKind.BACKEND),
    ("communication-service", "samples/app-a/communication-service", RepoKind.BACKEND),
    ("a-frontend", "samples/app-a/frontend", RepoKind.FRONTEND),
]
ALL_SCOPES = [s.value for s in AnalysisScope]
TEST_COMMAND = f"{'python' if sys.platform == 'win32' else 'python3'} -m unittest discover -s tests -v"

_lock = threading.Lock()


def find_demo(db) -> Project | None:
    return db.scalars(select(Project).where(Project.name == DEMO_NAME)).first()


def _analysis(project_id: str, src: str, tgt: str, provider: str | None) -> str:
    with SessionLocal() as db:
        run = AnalysisRun(project_id=project_id, source_application_id=src, target_application_id=tgt,
                          scope=ALL_SCOPES, status=JobStatus.QUEUED, snapshots={}, created_by="demo",
                          config={"mapping_provider": provider} if provider else {})
        db.add(run)
        db.commit()
        rid = run.id
    orchestrator.run_analysis(rid)
    return rid


def _mapping(db, run_id: str, key: str) -> FeatureMapping | None:
    return db.scalars(select(FeatureMapping).join(Feature, Feature.id == FeatureMapping.source_feature_id)
                      .where(FeatureMapping.analysis_run_id == run_id, Feature.key == key)).first()


def _team_activity(project_id: str, run_id: str, target_app_id: str) -> None:
    """What a migration team would have done between two analyses."""
    from .api.features import apply_review
    from .api.gaps import apply_recommendation_update

    with SessionLocal() as db:
        decisions = [
            ("customer.details", DecisionType.ACCEPT_MAPPING, "Confirmed with the Customer domain owner (Ewa).",
             "Anna (architect)"),
            ("report.list", DecisionType.DIFFERENT_BY_DESIGN,
             "Reports move to Power BI, not to application A — architecture committee decision of 12 Nov.",
             "Anna (architect)"),
            ("report.generate", DecisionType.DIFFERENT_BY_DESIGN,
             "Report generation is replaced by Power BI (same decision as for the report list).", "Anna (architect)"),
        ]
        for key, decision, comment, reviewer in decisions:
            m = _mapping(db, run_id, key)
            if m:
                apply_review(m.id, ReviewRequest(decision=decision, comment=comment, reviewer=reviewer), db, reviewer)

        backlog = [
            ("customer.export", Dimension.FUNCTIONAL, RecommendationStatus.APPROVED, "Accounts team"),
            ("customer.delete", Dimension.SECURITY, RecommendationStatus.IN_PROGRESS, "Marek"),
            ("invoice.list", Dimension.FUNCTIONAL, RecommendationStatus.PROPOSED, "Billing team"),
        ]
        for key, category, rec_status, assignee in backlog:
            m = _mapping(db, run_id, key)
            gap = next((g for g in (m.gaps if m else []) if g.category == category), None)
            if gap and gap.recommendations:
                apply_recommendation_update(gap.recommendations[0],
                                            RecommendationUpdate(status=rec_status, assignee=assignee), db)
                if rec_status == RecommendationStatus.IN_PROGRESS:
                    gap.status = GapStatus.IN_PROGRESS
        db.commit()

        # Two real test runs against the target sample repositories: one passes, one fails.
        repos = {r.name: r for r in db.scalars(select(Repository).where(Repository.application_id == target_app_id))}
        feats = {f.key: f for f in db.scalars(select(Feature).where(Feature.application_id == target_app_id))}
        runs = []
        for feature_key, repo_name, suite in (("account.details", "account-service", "account-service unit"),
                                              ("profile.addresses", "profile-service", "profile-service unit")):
            if feature_key in feats and repo_name in repos:
                v = VerificationRun(feature_id=feats[feature_key].id, repository_id=repos[repo_name].id,
                                    command=TEST_COMMAND, test_suite=suite, environment="demo", created_by="Marek (QA)")
                db.add(v)
                runs.append(v)
        db.commit()
        run_ids = [v.id for v in runs]
    for vid in run_ids:
        verification.run_verification(vid, force=True)  # bundled samples only; normal runs obey MIP_ALLOW_LOCAL_VERIFICATION


def seed_demo(reset: bool = False) -> tuple[str, bool]:
    """Create the demo project. Returns (project_id, created)."""
    with _lock:
        init_db()
        with SessionLocal() as db:
            existing = find_demo(db)
            if existing and not reset:
                return existing.id, False
            if existing:
                db.delete(existing)
                db.commit()
            p = Project(name=DEMO_NAME, description=DEMO_DESCRIPTION, config={"demo": True}, created_by="demo")
            db.add(p)
            db.flush()
            b = Application(project_id=p.id, name="Application B (legacy)", role=AppRole.SOURCE, created_by="demo")
            a = Application(project_id=p.id, name="Application A (target)", role=AppRole.TARGET, created_by="demo")
            db.add_all([a, b])
            db.flush()
            for app, repos in ((b, SOURCE_REPOS), (a, TARGET_REPOS)):
                for name, path, kind in repos:
                    db.add(Repository(application_id=app.id, name=name, provider_url=path, kind=kind,
                                      default_branch="main", created_by="demo"))
            db.commit()
            pid, src, tgt = p.id, b.id, a.id

        first = _analysis(pid, src, tgt, provider=None)
        _team_activity(pid, first, tgt)
        second = _analysis(pid, src, tgt, provider="demo")
        with SessionLocal() as db:
            status.recompute_project(db, pid)
            db.commit()
            run = db.get(AnalysisRun, second)
            log.info("demo project %s ready: %s", pid, {k: v for k, v in (run.summary or {}).items()
                                                        if k not in ("architecture", "llm")})
        return pid, True


def seed(reset: bool = False) -> str:  # backwards-compatible entry point
    pid, created = seed_demo(reset)
    print(("Demo project created: " if created else "Demo project already exists: ") + pid)
    return pid


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reset", action="store_true", help="recreate the demo project")
    seed(ap.parse_args().reset)
