"""What the scan of a repository could read, and what it could not (todo #02).

A tool that says "no endpoint found" about a repository in a language it has no reader for says something untrue. So each repository
says, in plain words: which kinds of files it read and what it takes from each, what it found, which kinds of files it saw and has no
reader for, how many files were too big, and what the tool never reads whatever the repository is. And that it only reads.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Repository, RepositorySnapshot

FULL = "endpoints, data entities, integrations, tests"
READERS = {
    "java": FULL, "kt": FULL, "py": FULL,
    "js": "endpoints, screens (routes), integrations, tests", "jsx": "endpoints, screens (routes), integrations, tests",
    "ts": "endpoints, screens (routes), integrations, tests", "tsx": "endpoints, screens (routes), integrations, tests",
    "vue": "endpoints, screens (routes), integrations, tests",
    "sql": "tables (CREATE TABLE)",
    "go": "integrations and tests only: no endpoints, no data", "cs": "integrations and tests only: no endpoints, no data",
}
NEVER_READ = [
    "Business rules and validation inside the code.",
    "The chain from a screen through the gateway to the controller (the parsers for Spring, gateways and Angular are not there yet).",
    "Anything that is not in the repository: a database that is filled by hand, a service that is configured elsewhere.",
]
READ_ONLY = "The scan only reads: it clones a copy into the working directory of this application and never changes, or pushes to, the repository."


def _latest(db: Session, repository_id: str) -> RepositorySnapshot | None:
    return db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repository_id)
                      .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()


def build(db: Session, repo: Repository) -> dict[str, Any]:
    snap = _latest(db, repo.id)
    done = snap is not None and snap.status == "COMPLETED"
    stats = (snap.stats or {}) if snap is not None else {}
    languages = stats.get("languages") or {}
    out: dict[str, Any] = {
        "repository": repo.name, "read_only": READ_ONLY, "never_read": NEVER_READ,
        "snapshot": {"id": snap.id, "status": snap.status, "commit": snap.commit_sha, "scanned_at": snap.scanned_at} if snap else None,
        "read": [], "found": None, "not_read": None, "too_big": None, "say": [], "stack": [],
    }
    if not done:
        out["say"] = ["It has not been scanned yet." if snap is None else f"The last scan is {snap.status.lower()}: nothing is known about what it reads."]
        return out
    out["read"] = [{"type": ext, "files": n, "reads": READERS.get(ext, "integrations and tests only")}
                   for ext, n in sorted(languages.items(), key=lambda kv: -kv[1])]
    out["found"] = {k: stats.get(k, 0) for k in ("endpoints", "routes", "entities", "integrations", "tests", "spec_operations", "services")}
    out["stack"] = [f["says"] for f in stats.get("frontend") or []]  # the framework and version package.json names, and the forms read for it
    if "unread" in stats:  # a scan before this was kept has no such figure
        out["not_read"] = [{"type": ext, "files": n} for ext, n in (stats.get("unread") or {}).items()]
        out["too_big"] = stats.get("too_big", 0)
    else:
        out["say"].append("This scan was made before the tool kept what it did not read: scan again to see it.")
    limited = [r for r in out["read"] if r["reads"].startswith("integrations and tests only")]
    if not languages:
        out["say"].append("No file of a kind the tool reads was found: it has found nothing here, which says nothing about the repository.")
    for r in limited:
        out["say"].append(f"{r['files']} {r['type']} files were read for integrations and tests only: no endpoint or data is taken from them.")
    for n in out["not_read"] or []:
        out["say"].append(f"{n['files']} {n['type']} files were seen and not read: nothing in them is in the results.")
    if out["too_big"]:
        out["say"].append(f"{out['too_big']} files were over the size limit and were not read.")
    if not out["say"]:
        out["say"].append("Every kind of file in the repository is one the tool reads.")
    return out
