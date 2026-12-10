"""Feature Discovery Agent.

Turns code-intelligence artifacts (endpoints, routes, entities, integrations, tests) into a catalog of
business features. A feature is a business capability operation (e.g. "Customer — export"), not a class
or an endpoint; it may span several services and the frontend.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select

from ..enums import EvidenceKind, MigrationStatus
from ..models import Application, Evidence, Feature, RepositorySnapshot
from ..services import api_spec, capabilities
from .base import AgentContext
from .contracts import DiscoveredFeature
from .vocabulary import capability_name, feature_name, parse_endpoint, parse_route, singular, split_tokens


def _ev(kind: EvidenceKind, snap: RepositorySnapshot, a: dict, symbol: str | None = None) -> dict:
    return {
        "kind": kind,
        "repository": snap.repository.name,
        "snapshot_id": snap.id,
        "commit_sha": snap.commit_sha,
        "path": a["file"],
        "symbol": symbol or a.get("symbol"),
        "line_start": a.get("line"),
        "line_end": a.get("line"),
        "excerpt": " ".join(x for x in (a.get("method"), a.get("path") or a.get("name")) if x) or None,
    }


def discover(ctx: AgentContext, app: Application, snapshots: list[RepositorySnapshot], scope: set[str], run_id: str) -> list[Feature]:
    buckets: dict[str, dict] = {}

    def bucket(resource: str, op: str) -> dict:
        key = f"{resource}.{op}"
        if key not in buckets:
            buckets[key] = {
                "key": key, "resource": resource, "operation": op,
                "api_endpoints": [], "frontend_routes": [], "data_entities": [], "integrations": [], "tests": [],
                "services": set(), "secured": False, "evidence": [], "api_contract": {},
            }
        return buckets[key]

    entities: list[tuple[RepositorySnapshot, dict]] = []
    integrations: list[tuple[RepositorySnapshot, dict]] = []
    tests: list[tuple[RepositorySnapshot, dict]] = []

    for snap in snapshots:
        for a in snap.artifacts or []:
            kind = a.get("kind")
            if kind == "endpoint" and scope & {"BACKEND", "API"}:
                parsed = parse_endpoint(a.get("method", "GET"), a.get("path", ""))
                if not parsed:
                    continue
                b = bucket(*parsed)
                b["api_endpoints"].append({"method": a.get("method"), "path": a.get("path"), "symbol": a.get("symbol"),
                                           "service": a.get("service"), "file": a["file"], "line": a.get("line"),
                                           "secured": bool(a.get("extra", {}).get("secured")),
                                           "snippet": a.get("extra", {}).get("snippet"),
                                           "snippet_start": a.get("extra", {}).get("snippet_start")})
                b["secured"] = b["secured"] or bool(a.get("extra", {}).get("secured"))
                b["services"].add(a.get("service") or snap.repository.name)
                b["evidence"].append(_ev(EvidenceKind.API, snap, a))
            elif kind == "route" and "FRONTEND" in scope:
                parsed = parse_route(a.get("path", ""))
                if not parsed:
                    continue
                b = bucket(*parsed)
                b["frontend_routes"].append({"path": a.get("path"), "component": a.get("component"),
                                             "file": a["file"], "line": a.get("line")})
                b["services"].add(a.get("service") or snap.repository.name)
                b["evidence"].append(_ev(EvidenceKind.FRONTEND_ROUTE, snap, a))
            elif kind == "entity" and "DATA" in scope:
                entities.append((snap, a))
            elif kind == "integration" and "INTEGRATION" in scope:
                integrations.append((snap, a))
            elif kind == "test" and "TESTING" in scope:
                tests.append((snap, a))

    # The contract: where a service carries an OpenAPI file, what it declares against what the code serves.
    if scope & {"BACKEND", "API"}:
        for snap in snapshots:
            arts = snap.artifacts or []
            for service in {a.get("service") for a in arts if a.get("kind") == "spec_operation"}:
                declared = [(a.get("method", "GET"), a.get("path", "")) for a in arts
                            if a.get("kind") == "spec_operation" and a.get("service") == service]
                served = [a for a in arts if a.get("kind") == "endpoint" and a.get("service") == service]
                unimplemented, undocumented = api_spec.compare(declared, [(a.get("method", "GET"), a.get("path", "")) for a in served])
                for method, path in unimplemented:
                    if not (parsed := parse_endpoint(method, path)):
                        continue
                    # an operation nobody serves has no feature of its own: it is told on the feature of the same resource
                    same = sorted((b for b in buckets.values() if b["resource"] == parsed[0] and b["api_endpoints"]),
                                  key=lambda b: ("details", "list").index(b["operation"]) if b["operation"] in ("details", "list") else 9)
                    home = buckets.get(f"{parsed[0]}.{parsed[1]}")
                    home = home if home is not None and home["api_endpoints"] else (same[0] if same else None)
                    if home is not None:
                        home["api_contract"].setdefault("unimplemented", []).append(f"{method} {path}")
                bad = {api_spec.key(*x) for x in undocumented}
                for a in served:
                    k = api_spec.key(a.get("method", "GET"), a.get("path", ""))
                    if k in bad and (parsed := parse_endpoint(a.get("method", "GET"), a.get("path", ""))):
                        entry = f"{a.get('method', 'GET')} {a.get('path', '')}"
                        found = bucket(*parsed)["api_contract"].setdefault("undocumented", [])
                        if entry not in found:
                            found.append(entry)

    by_resource: dict[str, list[dict]] = defaultdict(list)
    for b in buckets.values():
        by_resource[b["resource"]].append(b)

    # Data entities: attach to features whose resource (or nested operation) is the entity head noun.
    for snap, a in entities:
        tokens = split_tokens(a.get("name") or "") or split_tokens(a.get("extra", {}).get("table") or "")
        if not tokens:
            continue
        head = tokens[-1]
        entity = {"name": a.get("name"), "table": a.get("extra", {}).get("table"), "file": a["file"], "line": a.get("line"),
                  "snippet": a.get("extra", {}).get("snippet"), "snippet_start": a.get("extra", {}).get("snippet_start")}
        targets = [b for res, bs in by_resource.items() if res in tokens for b in bs if singular(b["operation"]) == head]
        if not targets:
            # nested resource implemented in the same service, e.g. Address entity for /profiles/{id}/addresses
            targets = [b for b in buckets.values() if singular(b["operation"]) == head and a.get("service") in b["services"]]
        if not targets:
            targets = [b for b in by_resource.get(head, []) if singular(b["operation"]) not in tokens or b["operation"] in
                       {"list", "details", "create", "update", "delete"}]
        for b in targets:
            b["data_entities"].append(entity)
            b["evidence"].append(_ev(EvidenceKind.SCHEMA, snap, a))

    # Integrations: attach by resource + operation tokens; otherwise create a technical feature.
    for snap, a in integrations:
        tokens = set(split_tokens(a.get("name") or "")) | set(split_tokens(a.get("symbol") or "")) | set(split_tokens(a["file"]))
        integ = {"type": a.get("extra", {}).get("type"), "name": a.get("name"), "symbol": a.get("symbol"),
                 "file": a["file"], "line": a.get("line")}
        resources = [r for r in by_resource if r in tokens]
        matched = [b for r in resources for b in by_resource[r] if singular(b["operation"]) in tokens]
        if not matched and resources:
            op = next((t for t in split_tokens(a.get("name") or a.get("symbol") or "") if t not in resources), "integration")
            b = bucket(resources[0], op)
            by_resource[resources[0]].append(b) if b not in by_resource[resources[0]] else None
            matched = [b]
        for b in matched:
            b["integrations"].append(integ)
            b["evidence"].append(_ev(EvidenceKind.INTEGRATION, snap, a))

    # Tests: attach to all features of a resource named in the test file.
    for snap, a in tests:
        name_tokens = set(split_tokens(a.get("name") or ""))
        content_tokens = set(a.get("extra", {}).get("tokens", []))
        for res, bs in by_resource.items():
            if res in name_tokens or res in content_tokens and res in split_tokens(a["file"]):
                for b in bs:
                    b["tests"].append({"name": a.get("name"), "file": a["file"]})
                    b["evidence"].append(_ev(EvidenceKind.TEST, snap, a, symbol=a.get("name")))

    proposals: list[dict] = []
    for b in buckets.values():
        if not b["api_endpoints"] and not b["frontend_routes"] and not b["integrations"]:
            continue
        has_backend = bool(b["api_endpoints"])
        confidence = 0.9 if has_backend and (b["frontend_routes"] or b["data_entities"]) else 0.8 if has_backend else 0.65
        parts = []  # "<prefix>: <items>"; the UI shows the prefix as a badge (DescriptionPart)
        if b["api_endpoints"]:
            parts.append("API: " + ", ".join(sorted({f"{e['method']} {e['path']}" for e in b["api_endpoints"]})))
        if b["frontend_routes"]:
            parts.append("UI: " + ", ".join(sorted({r["path"] for r in b["frontend_routes"]})))
        if b["data_entities"]:
            parts.append("Data: " + ", ".join(sorted({e["name"] for e in b["data_entities"]})))
        if b["integrations"]:
            parts.append("Integration: " + ", ".join(sorted({i["name"] for i in b["integrations"]})))
        proposals.append({
            **{k: v for k, v in b.items() if k != "services"},
            "services": sorted(b["services"]),
            "name": feature_name(b["resource"], b["operation"]),
            "business_capability": capability_name(b["resource"]),
            "description": "; ".join(parts),
            "confidence": confidence,
        })

    valid = ctx.validate(DiscoveredFeature, proposals)

    existing = {f.key: f for f in ctx.db.scalars(select(Feature).where(Feature.application_id == app.id))}
    for f in existing.values():
        if not f.manual:
            f.active = False
    result: list[Feature] = []
    for p in valid:
        f = existing.get(p.key)
        if f is None:
            f = Feature(application_id=app.id, key=p.key, status=MigrationStatus.IDENTIFIED)
            ctx.db.add(f)
        f.name = p.name
        f.description = p.description
        f.business_capability = p.business_capability
        # a capability the project already has under this name, or under another name of it: the meaning decides, not the scan
        if cap := capabilities.canonical(ctx.db, app.project_id, p.business_capability):
            capabilities.place(f, cap, capabilities.NAME)
        f.confidence = p.confidence
        f.active = True
        f.last_analysis_run_id = run_id
        f.components = {
            "resource": p.resource, "operation": p.operation, "api_endpoints": p.api_endpoints,
            "frontend_routes": p.frontend_routes, "data_entities": p.data_entities, "integrations": p.integrations,
            "tests": p.tests, "services": p.services, "secured": p.secured, "api_contract": p.api_contract,
        }
        ctx.db.flush()
        # Evidence is pinned to snapshots; refresh it for this run.
        for ev in list(f.evidence):
            ctx.db.delete(ev)
        ctx.db.flush()
        for e in p.evidence:
            ctx.db.add(Evidence(feature_id=f.id, **e.model_dump()))
        result.append(f)
    ctx.db.flush()
    ctx.run.output_summary = {
        **(ctx.run.output_summary or {}),
        app.role: {"application": app.name, "features": len(result), "capabilities": len({f.business_capability for f in result})},
    }
    return result
