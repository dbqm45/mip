"""Gap Analysis Agent: turns mapping coverage into gaps (missing / divergent / risky), per dimension."""

from __future__ import annotations

from collections import Counter

from ..enums import Coverage, Dimension, EvidenceKind, GapStatus, RelationType, ReviewStatus, Severity
from ..models import Feature, FeatureMapping, Gap
from .base import AgentContext
from .contracts import GapProposal
from .vocabulary import singular, split_tokens

SEVERITY_NONE = {
    Dimension.FUNCTIONAL: Severity.HIGH,
    Dimension.BACKEND: Severity.HIGH,
    Dimension.API: Severity.HIGH,
    Dimension.DATA: Severity.HIGH,
    Dimension.SECURITY: Severity.CRITICAL,
    Dimension.INTEGRATION: Severity.MEDIUM,
    Dimension.FRONTEND: Severity.MEDIUM,
    Dimension.CONFIGURATION: Severity.MEDIUM,
    Dimension.TESTING: Severity.LOW,
}
DOWNGRADE = {Severity.CRITICAL: Severity.HIGH, Severity.HIGH: Severity.MEDIUM, Severity.MEDIUM: Severity.LOW, Severity.LOW: Severity.LOW}

TEXT = {
    Dimension.BACKEND: ("Missing backend logic", "The service logic that handles the feature was not found in A."),
    Dimension.API: ("API contract mismatch", "Methods/endpoints from B do not have full counterparts in A."),
    Dimension.FRONTEND: ("Missing UI view", "The frontend view/route from B has no equivalent in A."),
    Dimension.DATA: ("Data model differences", "Data entities from B do not have (full) counterparts in A; data may need transformation or may be lost."),
    Dimension.INTEGRATION: ("Missing integration / asynchronous processing", "Queues, events or scheduled jobs from B are not configured in A."),
    Dimension.SECURITY: ("Missing authorization", "Endpoints in B are protected by access rules; no equivalent control was detected in A."),
    Dimension.TESTING: ("Missing tests in A", "B has tests for this feature; no tests were detected in A."),
}

IMPACT = {
    Dimension.BACKEND: ("The feature will not work once B is switched off.", "Requires implementing a service/handler."),
    Dimension.API: ("API clients may stop working.", "Contract change; adapters or versioning may be needed."),
    Dimension.FRONTEND: ("Users will lose access to the process in the UI.", "New view/component and routing."),
    Dimension.DATA: ("Risk of data loss or inconsistency.", "Schema migration and data transformation."),
    Dimension.INTEGRATION: ("Processes that depend on events/queues may stop.", "Configuration of brokers, queues and jobs."),
    Dimension.SECURITY: ("Risk of unauthorized access to data.", "RBAC rules / authorization policies."),
    Dimension.TESTING: ("No evidence of correct behavior.", "Integration/contract/E2E tests."),
}


def _feature_evidence(f: Feature, kinds: set[str] | None = None, limit: int = 5) -> list[dict]:
    out = []
    for e in f.evidence:
        if kinds and e.kind not in kinds:
            continue
        out.append({"kind": e.kind, "repository": e.repository, "snapshot_id": e.snapshot_id, "commit_sha": e.commit_sha,
                    "path": e.path, "symbol": e.symbol, "line_start": e.line_start, "line_end": e.line_end})
        if len(out) >= limit:
            break
    return out


DIM_EVIDENCE = {
    Dimension.BACKEND: {EvidenceKind.API, EvidenceKind.CODE},
    Dimension.API: {EvidenceKind.API},
    Dimension.FRONTEND: {EvidenceKind.FRONTEND_ROUTE},
    Dimension.DATA: {EvidenceKind.SCHEMA},
    Dimension.INTEGRATION: {EvidenceKind.INTEGRATION},
    Dimension.SECURITY: {EvidenceKind.API},
    Dimension.TESTING: {EvidenceKind.TEST},
}


SEV_ORDER = [Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]


def _finding_line(f: dict) -> str:
    where = f"{f['source_path']}" + (f":{f['source_line']}" if f.get("source_line") else "")
    if f.get("target_path"):
        where += f" → {f['target_path']}" + (f":{f['target_line']}" if f.get("target_line") else "")
    note = " (the model suggests a deliberate difference — decide in the mapping review)" if f.get("intentional_difference_suspected") else ""
    return f"- {f['description']} [{where}]{note}"


def _merge_findings(m: FeatureMapping, proposals: list[dict], start: int) -> None:
    """LLM findings refine the dimension gaps of a mapping, or open new gaps where coverage looked complete."""
    by_dim: dict[str, list[dict]] = {}
    for f in m.findings or []:
        by_dim.setdefault(f["dimension"], []).append(f)
    existing = {p["category"]: p for p in proposals[start:]}
    src = m.source_feature
    for dim, items in by_dim.items():
        sev = max((Severity(f["severity"]) for f in items), key=SEV_ORDER.index)
        refs = [{"kind": EvidenceKind.CODE, "path": f["source_path"], "line_start": f.get("source_line"),
                 "line_end": f.get("source_line"), "excerpt": f["description"][:200]} for f in items]
        heading = ("Behavioral differences detected in code:" if all(f.get("origin") == "behavior" for f in items)
                   else "Differences detected in code (LLM):")
        text = heading + "\n" + "\n".join(_finding_line(f) for f in items)
        if dim in existing:
            p = existing[dim]
            p["description"] = f"{p['description']}\n\n{text}"
            p["severity"] = max(Severity(p["severity"]), sev, key=SEV_ORDER.index)
            p["evidence"] = p["evidence"] + refs
        else:
            title, _ = TEXT.get(Dimension(dim), ("Behavior difference", ""))
            bi, ti = IMPACT.get(Dimension(dim), ("Behavior in A differs from B.", "Requires a change in A."))
            proposals.append({
                "mapping_id": m.id, "category": Dimension(dim), "severity": sev,
                "title": f"{title}: {src.name} (behavior difference)", "description": text,
                "business_impact": bi, "technical_impact": ti, "confidence": m.confidence, "evidence": refs,
            })


def _head(name: str | None) -> str:
    tokens = split_tokens(name or "")
    return singular(tokens[-1]) if tokens else ""


def _name_the_missing(m: FeatureMapping, proposals: list[dict], start: int) -> None:
    """A data or integration gap says what is missing, by name and where it is in B, not only that something is (todo #21)."""
    comp = m.source_feature.components or {}
    targets = [t.target_feature for t in m.targets if t.target_feature is not None]
    by_dim = {p["category"]: p for p in proposals[start:]}

    def add(dim: Dimension, line: str, refs: list[dict]) -> None:
        if p := by_dim.get(dim):
            p["description"] = f"{p['description']}\n\n{line}"
            p["evidence"] = p["evidence"] + refs

    if Dimension.DATA in by_dim:
        have = {_head(e.get("name")) for t in targets for e in (t.components or {}).get("data_entities", [])}
        lost = [e for e in comp.get("data_entities", []) if _head(e.get("name")) not in have]
        if lost:
            add(Dimension.DATA, "In B, with no entity of the same name in A: "
                + ", ".join(e["name"] + (f" (table {e['table']})" if e.get("table") else "") for e in lost),
                [{"kind": EvidenceKind.SCHEMA, "path": e["file"], "line_start": e.get("line"), "line_end": e.get("line"),
                  "excerpt": e["name"]} for e in lost])
    if Dimension.INTEGRATION in by_dim:
        have_types = Counter(i.get("type") for t in targets for i in (t.components or {}).get("integrations", []))
        lost, seen = [], Counter()
        for i in comp.get("integrations", []):
            seen[i.get("type")] += 1
            if seen[i.get("type")] > have_types.get(i.get("type"), 0):
                lost.append(i)
        if lost:
            add(Dimension.INTEGRATION, "In B, with nothing of the same kind in A: "
                + ", ".join(f"{i.get('name') or i.get('symbol')} ({i.get('type')})" for i in lost),
                [{"kind": EvidenceKind.INTEGRATION, "path": i["file"], "line_start": i.get("line"), "line_end": i.get("line"),
                  "excerpt": str(i.get("name") or i.get("symbol"))} for i in lost])

    # the endpoints of B: what the API, backend and access gaps are about, with the line each is on
    eps = [e for e in comp.get("api_endpoints", []) if e.get("file")]
    target_eps = [e for t in targets for e in (t.components or {}).get("api_endpoints", [])]

    def where(e: dict) -> str:
        return f"{e.get('method')} {e.get('path')} ({e['file'].rsplit('/', 1)[-1]}:{e.get('line') or 1})"

    def refs(items: list[dict]) -> list[dict]:
        return [{"kind": EvidenceKind.API, "path": e["file"], "line_start": e.get("line"), "line_end": e.get("line"),
                 "excerpt": f"{e.get('method')} {e.get('path')}"} for e in items]

    if Dimension.API in by_dim:
        have = {e.get("method") for e in target_eps}
        lost = [e for e in eps if e.get("method") not in have]
        if lost:
            add(Dimension.API, "In B, with no operation of the same HTTP method in A: " + ", ".join(where(e) for e in lost), refs(lost))
    if Dimension.BACKEND in by_dim and eps and not target_eps:
        add(Dimension.BACKEND, "In B the feature is served by: " + ", ".join(where(e) for e in eps) + "; A has no endpoint for it.", refs(eps))
    if Dimension.SECURITY in by_dim:
        guarded = [e for e in eps if e.get("secured")]
        if guarded:
            add(Dimension.SECURITY, "In B these endpoints are protected by an access rule, and no endpoint in A is: "
                + ", ".join(where(e) for e in guarded), refs(guarded))


def _merge_contract(m: FeatureMapping, proposals: list[dict], start: int) -> None:
    """Where the spec of B and its code disagree, the contract to rebuild is not known: that is a gap of its own (todo #20)."""
    src = m.source_feature
    contract = (src.components or {}).get("api_contract") or {}
    lines = [f"- In the code but not in the spec: {', '.join(contract['undocumented'])}" if contract.get("undocumented") else None,
             f"- In the spec but not served by the code: {', '.join(contract['unimplemented'])}" if contract.get("unimplemented") else None]
    lines = [x for x in lines if x]
    if not lines:
        return
    text = "The OpenAPI file of the repository and its code disagree:\n" + "\n".join(lines)
    refs = _feature_evidence(src, {EvidenceKind.API})
    existing = next((p for p in proposals[start:] if p["category"] == Dimension.API), None)
    if existing:
        existing["description"] = f"{existing['description']}\n\n{text}"
        existing["evidence"] = existing["evidence"] + refs
        return
    bi, ti = IMPACT[Dimension.API]
    proposals.append({
        "mapping_id": m.id, "category": Dimension.API, "severity": Severity.MEDIUM,
        "title": f"API spec and code disagree: {src.name}", "description": text,
        "business_impact": bi, "technical_impact": "The contract to build in A has to be decided: the spec and the behaviour differ.",
        "confidence": m.confidence, "evidence": refs,
    })


def analyze(ctx: AgentContext, project_id: str, mappings: list[FeatureMapping], previous_status: dict[tuple[str, str], str]) -> list[Gap]:
    proposals: list[dict] = []
    for m in mappings:
        src = m.source_feature
        if m.review_status == ReviewStatus.DIFFERENT_BY_DESIGN:
            continue  # an intentional difference: no gap
        if m.relation_type == RelationType.NO_EQUIVALENT or m.review_status == ReviewStatus.REJECTED:
            proposals.append({
                "mapping_id": m.id,
                "category": Dimension.FUNCTIONAL,
                "severity": Severity.HIGH,
                "title": f"No equivalent: {src.name}",
                "description": (f"The feature “{src.name}” from application B has no confirmed counterpart in A. "
                                f"Zakres w B: {src.description or '-'}"),
                "business_impact": "The feature will be lost once application B is switched off.",
                "technical_impact": "Full implementation required in A (backend, API, UI, data as per scope).",
                "confidence": m.confidence,
                "evidence": _feature_evidence(src),
            })
            continue
        cov = {t.coverage_dimension: t.coverage for t in m.targets if t.target_feature_id is None}
        start = len(proposals)
        for dim_raw, value in cov.items():
            dim = Dimension(dim_raw)
            if dim == Dimension.FUNCTIONAL or value in (Coverage.FULL, Coverage.NOT_APPLICABLE):
                continue
            sev = SEVERITY_NONE[dim] if value == Coverage.NONE else DOWNGRADE[SEVERITY_NONE[dim]]
            title, desc = TEXT[dim]
            bi, ti = IMPACT[dim]
            proposals.append({
                "mapping_id": m.id,
                "category": dim,
                "severity": sev,
                "title": f"{title}: {src.name}" + (" (partial)" if value == Coverage.PARTIAL else ""),
                "description": desc,
                "business_impact": bi,
                "technical_impact": ti,
                "confidence": m.confidence,
                "evidence": _feature_evidence(src, DIM_EVIDENCE.get(dim)),
            })
        _name_the_missing(m, proposals, start)
        _merge_findings(m, proposals, start)
        _merge_contract(m, proposals, start)

    valid = ctx.validate(GapProposal, proposals)
    by_id = {m.id: m for m in mappings}
    gaps = []
    for p in valid:
        m = by_id[p.mapping_id]
        g = Gap(
            project_id=project_id, mapping_id=p.mapping_id, category=p.category, severity=p.severity,
            title=p.title, description=p.description, business_impact=p.business_impact,
            technical_impact=p.technical_impact, confidence=p.confidence,
            evidence_refs=[e.model_dump(mode="json") for e in p.evidence],
            status=previous_status.get((m.source_feature_id, p.category), GapStatus.OPEN),
        )
        ctx.db.add(g)
        gaps.append(g)
    ctx.db.flush()
    ctx.run.output_summary = {
        "gaps": len(gaps),
        "by_category": dict(Counter(g.category for g in gaps)),
        "by_severity": dict(Counter(g.severity for g in gaps)),
    }
    return gaps
