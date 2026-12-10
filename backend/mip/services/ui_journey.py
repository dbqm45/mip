"""What a user can do in the interface, and how many clicks it takes to get there (UI Journey Analysis; docs/ui-journey.md).

Screens are not compared, and neither is how they look. What is compared is what a user can *reach*: a screen calls the API (that is
an operation of a feature), and it links to other screens (that is how a user gets from one to the next). From the entries of the
interface the shortest way to each operation is the journey to it. For a feature of B that a user can reach, the question to A is:
can a user reach what the mapping says does the same, and in how many clicks.

Everything here is derived from what the scan found in the frontend repositories: nothing is stored. A frontend that is not scanned,
or whose components call the API in a way the scanner does not read, says so instead of passing for one with no journeys.
"""

from __future__ import annotations

from collections import deque
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.vocabulary import parse_endpoint
from ..enums import AppRole, JobStatus, RelationType
from ..models import Application, Feature, FeatureMapping, Project, RepositorySnapshot
from . import status as status_svc

MAX_STEPS = 8  # a journey longer than this is not a journey a user takes


def _segments(path: str) -> list[str]:
    return [s for s in path.split("/") if s]


def _is_param(seg: str) -> bool:
    return seg.startswith((":", "{", "[", "$")) or seg in ("*", "**")


def _same_path(route: str, link: str) -> bool:
    """A link leads to a route when the static parts agree; a part that is a parameter (of the route, or computed in the link) fits any."""
    a, b = _segments(route), _segments(link)
    return len(a) == len(b) and all(x == y or _is_param(x) or _is_param(y) for x, y in zip(a, b))


def operation_of(method: str | None, path: str | None) -> str | None:
    parsed = parse_endpoint(method or "GET", path or "")
    return f"{parsed[0]}.{parsed[1]}" if parsed else None


def _snapshots(db: Session, app: Application) -> list[RepositorySnapshot]:
    out = []
    for repo in app.repositories:
        snap = db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == repo.id, RepositorySnapshot.status == JobStatus.COMPLETED)
                          .order_by(RepositorySnapshot.created_at.desc()).limit(1)).first()
        if snap is not None:
            out.append(snap)
    return out


def resolve_link(screen: str, link: str, relative: bool) -> str:
    """A link written relative to the route it is on (`edit`, `../history`) as a path; an absolute one as it is."""
    if not relative:
        return link
    parts = _segments(screen)
    for piece in link.split("/"):
        if piece == "..":
            parts = parts[:-1]
        elif piece not in ("", "."):
            parts.append(piece)
    return "/" + "/".join(parts)


def side(db: Session, app: Application | None) -> dict[str, Any]:
    """The screens of one application, the links between them, and the operations a user reaches from the entries."""
    empty = {"application": app.name if app else None, "screens": [], "edges": [], "entries": [], "operations": {}, "say": [], "stack": []}
    if app is None:
        return {**empty, "say": ["There is no such application in the project."]}
    snaps = _snapshots(db, app)
    arts = [a for s in snaps for a in (s.artifacts or [])]
    stack = [f["says"] for s in snaps for f in ((s.stats or {}).get("frontend") or [])]
    empty["stack"] = stack
    if any("AngularJS" in line for line in stack) and not any(a.get("kind") == "route" for a in arts):
        return {**empty, "say": ["This frontend is AngularJS (the 1.x framework): its routes and templates are not read."]}
    routes: dict[str, dict[str, Any]] = {}
    for a in arts:
        if a.get("kind") == "route" and a.get("path") and a["path"] not in routes:
            routes[a["path"]] = a
    if not routes:
        return {**empty, "say": ["No screens were found: there is no frontend among the scanned repositories, or its routes are in a form the scanner does not read."]}
    components: dict[str, dict[str, Any]] = {}
    for a in arts:
        if a.get("kind") == "ui_component":
            components.setdefault(a.get("name"), a)
    calls_in: dict[str, list[dict]] = {}
    links_in: dict[str, list[dict]] = {}
    uses_in: dict[str, list[dict]] = {}
    for a in arts:
        kind = a.get("kind")
        if kind == "ui_call":
            calls_in.setdefault(a["file"], []).append(a)
        elif kind == "ui_link":
            links_in.setdefault(a["file"], []).append(a)
        elif kind == "ui_use":
            uses_in.setdefault(a["file"], []).append(a)

    def calls_of(comp: str, file: str) -> list[dict[str, Any]]:
        """What a screen calls: in its own class, and in the methods of the services it takes in that it calls."""
        found = [{"method": c.get("method"), "path": c["path"], "line": c.get("line"), "operation": operation_of(c.get("method"), c["path"]), "via": None}
                 for c in calls_in.get(file, []) if (c.get("extra") or {}).get("component") in (None, comp)]
        for u in uses_in.get(file, []):
            x = u.get("extra") or {}
            if x.get("component") not in (None, comp):
                continue
            svc = components.get(x.get("type"))
            if svc is None:
                continue
            for c in calls_in.get(svc["file"], []):
                cx = c.get("extra") or {}
                if cx.get("component") == x.get("type") and cx.get("member") == u.get("name"):
                    found.append({"method": c.get("method"), "path": c["path"], "line": c.get("line"),
                                  "operation": operation_of(c.get("method"), c["path"]), "via": f"{x['type']}.{u.get('name')}"})
        return found

    screens: dict[str, dict[str, Any]] = {}
    for path, r in sorted(routes.items()):
        comp = components.get(r.get("component"))
        file = comp["file"] if comp else None
        template = ((comp.get("extra") or {}).get("template") if comp else None)
        raw_links = [*(links_in.get(file, []) if file else []), *(links_in.get(template, []) if template else [])]
        links = sorted({resolve_link(path, ln["path"], bool((ln.get("extra") or {}).get("relative"))) for ln in raw_links
                        if (ln.get("extra") or {}).get("component") in (None, r.get("component"))})
        screens[path] = {"path": path, "component": r.get("component"), "file": file, "route_file": r.get("file"), "template": template,
                         "calls": calls_of(r.get("component"), file) if file else [], "links": links}

    edges: list[dict[str, str]] = []
    for src in screens.values():
        for link in src["links"]:
            for dst in screens:
                if dst != src["path"] and _same_path(dst, link):
                    edges.append({"from": src["path"], "to": dst})
    edges = [dict(t) for t in sorted({tuple(e.items()) for e in edges})]

    incoming = {e["to"] for e in edges}
    # Where a user starts: a screen nothing links to, and a page of the top level (/customers), which the menu leads to and a menu is not
    # in the components. Without the second a list that its details link back to would be nobody's start.
    entries = [p for p in screens if p not in incoming or (len(_segments(p)) <= 1 and not any(_is_param(s) for s in _segments(p)))] or list(screens)
    # the shortest way from an entry to each screen
    reach: dict[str, list[str]] = {}
    queue: deque[list[str]] = deque([[e] for e in entries])
    while queue:
        way = queue.popleft()
        if way[-1] in reach or len(way) > MAX_STEPS + 1:
            continue
        reach[way[-1]] = way
        queue.extend([*way, e["to"]] for e in edges if e["from"] == way[-1] and e["to"] not in way)

    operations: dict[str, dict[str, Any]] = {}
    for path, s in screens.items():
        for c in s["calls"]:
            if c["operation"] is None or path not in reach:
                continue
            op = operations.setdefault(c["operation"], {"screens": [], "journey": reach[path], "steps": len(reach[path]) - 1})
            op["screens"].append(path)
            if len(reach[path]) < len(op["journey"]):
                op["journey"], op["steps"] = reach[path], len(reach[path]) - 1
    for op in operations.values():
        op["screens"] = sorted(set(op["screens"]))

    say = []
    if not any(s["calls"] for s in screens.values()):
        say.append("No screen was seen calling the API: the components are not in the scanned repositories, or they call it in a way the scanner does not read. "
                   "The journeys cannot be followed.")
    unreached = [p for p in screens if p not in reach]
    if unreached:
        say.append(f"{len(unreached)} screens cannot be reached by a link from an entry: {', '.join(unreached[:5])}.")
    return {"application": app.name, "screens": list(screens.values()), "edges": edges, "entries": entries, "operations": operations, "say": say, "stack": stack}

def build(db: Session, project: Project) -> dict[str, Any]:
    apps = {a.role: a for a in db.scalars(select(Application).where(Application.project_id == project.id))}
    src, tgt = side(db, apps.get(AppRole.SOURCE)), side(db, apps.get(AppRole.TARGET))
    run = status_svc.latest_completed_analysis(db, project.id)
    compare: list[dict[str, Any]] = []
    if run is not None:
        names = {f.key: f.name for f in db.scalars(select(Feature).join(Application).where(Application.project_id == project.id))}
        for m in db.scalars(select(FeatureMapping).where(FeatureMapping.analysis_run_id == run.id)):
            key = m.source_feature.key
            if key not in src["operations"]:
                continue
            ops = src["operations"][key]
            targets = sorted(t.target_feature.key for t in m.targets if t.target_feature is not None)
            reached = {k: tgt["operations"][k] for k in targets if k in tgt["operations"]}
            best = min(reached.values(), key=lambda o: o["steps"]) if reached else None
            if m.relation_type == RelationType.NO_EQUIVALENT or not targets:
                verdict = "NO_COUNTERPART"  # nothing in A does it: not a matter of the interface
            elif best is not None:
                verdict = "REACHED"
            else:
                verdict = "NOT_REACHED"  # A has the feature, and no screen of A leads to it
            compare.append({"feature_key": key, "feature": names.get(key, key), "source_journey": ops["journey"], "source_steps": ops["steps"],
                            "targets": targets, "target_journey": best["journey"] if best else None, "target_steps": best["steps"] if best else None,
                            "verdict": verdict})
    compare.sort(key=lambda c: ({"NOT_REACHED": 0, "NO_COUNTERPART": 1, "REACHED": 2}[c["verdict"]], c["feature"]))
    counts = {v: sum(1 for c in compare if c["verdict"] == v) for v in ("REACHED", "NOT_REACHED", "NO_COUNTERPART")}
    return {"source": src, "target": tgt, "compare": compare, "counts": counts,
            "followed": bool(src["operations"]) and bool(tgt["operations"])}
