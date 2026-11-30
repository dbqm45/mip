"""Architecture Discovery Agent: services, technologies and communication per application."""

from __future__ import annotations

from collections import Counter

from ..models import RepositorySnapshot
from .base import AgentContext


def run(ctx: AgentContext, side: str, snapshots: list[RepositorySnapshot]) -> dict:
    services = []
    frameworks: Counter[str] = Counter()
    languages: Counter[str] = Counter()
    integrations: Counter[str] = Counter()
    for snap in snapshots:
        for s in snap.services:
            services.append({"name": s.name, "repository": snap.repository.name, "kind": s.kind, "framework": s.framework})
            if s.framework:
                frameworks[s.framework] += 1
        for lang, n in (snap.stats or {}).get("languages", {}).items():
            languages[lang] += n
        for a in snap.artifacts or []:
            if a.get("kind") == "integration":
                integrations[a.get("extra", {}).get("type", "integration")] += 1
    summary = {
        "side": side,
        "repositories": len(snapshots),
        "services": services,
        "frameworks": dict(frameworks),
        "languages": dict(languages),
        "integrations": dict(integrations),
    }
    ctx.run.output_summary = {**(ctx.run.output_summary or {}), side: summary}
    return summary
