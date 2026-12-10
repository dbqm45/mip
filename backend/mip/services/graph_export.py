"""The architecture graph as text: Mermaid for a diagram, Markdown for a document (todo T15, T29).

Same graph as the Architecture page: the services of B and of A, and a line from a service of B to a service of A for every mapped
feature they share. Each export says which analysis it comes from and the commits that were read, so a diagram pasted in a ticket
can be traced to the code it describes.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..enums import AppRole, MigrationStatus, RelationType
from ..models import Application, Feature, FeatureMapping, Project
from . import status as status_svc

DONE = (MigrationStatus.IMPLEMENTED, MigrationStatus.FUNCTIONALLY_VERIFIED, MigrationStatus.DIFFERENT_BY_DESIGN)
NO_SERVICE = "(no service)"


def _services(f: Feature) -> list[str]:
    s = (f.components or {}).get("services")
    return list(s) if isinstance(s, list) and s else [NO_SERVICE]


def build(db: Session, project: Project) -> dict[str, Any]:
    run = status_svc.latest_completed_analysis(db, project.id)
    apps = {a.role: a for a in db.scalars(select(Application).where(Application.project_id == project.id))}
    snaps = (run.snapshots or {}) if run else {}
    nodes: dict[str, dict[str, Any]] = {}
    by_feature: dict[str, list[str]] = defaultdict(list)
    for side, role in (("B", AppRole.SOURCE), ("A", AppRole.TARGET)):
        app = apps.get(role)
        if app is None:
            continue
        for f in db.scalars(select(Feature).where(Feature.application_id == app.id, Feature.active.is_(True)).order_by(Feature.key)):
            for name in _services(f):
                node = nodes.setdefault(f"{side}:{name}", {"id": f"{side}:{name}", "side": side, "name": name, "features": [], "migrated": 0})
                node["features"].append({"key": f.key, "name": f.name, "status": f.status})
                node["migrated"] += f.status in DONE
                by_feature[f.id].append(node["id"])
    weights: dict[tuple[str, str], int] = defaultdict(int)
    if run is not None:
        for m in db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)):
            if m.relation_type == RelationType.NO_EQUIVALENT:
                continue
            for t in m.targets:
                if t.target_feature_id is None:
                    continue
                for a in by_feature.get(m.source_feature_id, []):
                    for b in by_feature.get(t.target_feature_id, []):
                        weights[(a, b)] += 1
    ordered = sorted(nodes.values(), key=lambda n: (n["side"], n["name"].lower()))
    return {
        "analysis_id": run.id if run else None,
        "source_commits": list(snaps.get("source_commits", [])), "target_commits": list(snaps.get("target_commits", [])),
        "source": apps[AppRole.SOURCE].name if AppRole.SOURCE in apps else None,
        "target": apps[AppRole.TARGET].name if AppRole.TARGET in apps else None,
        "nodes": ordered,
        "edges": [{"from": a, "to": b, "features": n} for (a, b), n in sorted(weights.items())],
    }


def _commits(items: list[Any]) -> str:
    out = []
    for c in items:
        out.append(f"{c.get('repository')}@{(c.get('commit_sha') or c.get('sha') or '?')[:10]}" if isinstance(c, dict) else str(c)[:10])
    return ", ".join(out) or "none"


def _label(text: str) -> str:
    return text.replace('"', "'").replace("\n", " ")


def mermaid(g: dict[str, Any]) -> str:
    ids = {n["id"]: f"{n['side']}{i}" for i, n in enumerate(g["nodes"], 1)}
    head = f"%% Analysis {g['analysis_id'] or 'none'}; source {_commits(g['source_commits'])}; target {_commits(g['target_commits'])}"
    lines = [head, "flowchart LR"]
    for side, title in (("B", g["source"] or "Source"), ("A", g["target"] or "Target")):
        members = [n for n in g["nodes"] if n["side"] == side]
        if not members:
            continue
        lines.append(f'  subgraph {side}["{_label(title)} ({"source" if side == "B" else "target"})"]')
        for n in members:
            lines.append(f'    {ids[n["id"]]}["{_label(n["name"])}<br/>{len(n["features"])} {"feature" if len(n["features"]) == 1 else "features"}"]')
        lines.append("  end")
    for e in g["edges"]:
        lines.append(f'  {ids[e["from"]]} -->|{e["features"]}| {ids[e["to"]]}')
    return "\n".join(lines) + "\n"


def markdown(g: dict[str, Any]) -> str:
    out = [f"# Architecture: {g['source'] or 'Source'} to {g['target'] or 'Target'}", "",
           f"- Analysis: `{g['analysis_id'] or 'none yet'}`",
           f"- Source commits: {_commits(g['source_commits'])}",
           f"- Target commits: {_commits(g['target_commits'])}", ""]
    names = {n["id"]: f"{n['side']}: {n['name']}" for n in g["nodes"]}
    for side, title in (("B", "Source (B)"), ("A", "Target (A)")):
        members = [n for n in g["nodes"] if n["side"] == side]
        out += [f"## {title}", ""]
        if not members:
            out += ["No services.", ""]
            continue
        out += ["| Service | Features | Migrated |", "| --- | --- | --- |"]
        out += [f"| {n['name']} | {len(n['features'])} | {n['migrated']} |" for n in members]
        out.append("")
    out += ["## Mapped features between services", ""]
    if g["edges"]:
        out += ["| From (B) | To (A) | Features |", "| --- | --- | --- |"]
        out += [f"| {names[e['from']][3:]} | {names[e['to']][3:]} | {e['features']} |" for e in g["edges"]]
    else:
        out.append("None.")
    out += ["", "## Diagram", "", "```mermaid", mermaid(g).rstrip(), "```", ""]
    return "\n".join(out)
