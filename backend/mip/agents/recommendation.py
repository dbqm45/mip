"""Recommendation Agent: converts gaps into an actionable migration backlog with acceptance criteria."""

from __future__ import annotations

from collections import Counter

from ..enums import Dimension, Priority, RecommendationStatus, Severity
from ..models import Gap, Recommendation
from ..services import gap_priority
from .base import AgentContext
from .contracts import RecommendationProposal

PRIORITY = {Severity.CRITICAL: Priority.P1, Severity.HIGH: Priority.P1, Severity.MEDIUM: Priority.P2, Severity.LOW: Priority.P3}
# Implementation order inside a feature: a UI cannot be finished before the API exists, etc.
DEPENDS_ON = {
    Dimension.API: [Dimension.BACKEND, Dimension.DATA],
    Dimension.FRONTEND: [Dimension.API, Dimension.BACKEND],
    Dimension.INTEGRATION: [Dimension.BACKEND],
    Dimension.SECURITY: [Dimension.API],
    Dimension.TESTING: [Dimension.BACKEND, Dimension.API, Dimension.FRONTEND],
}


def _template(gap: Gap) -> tuple[str, str, list[str], list[str]]:
    src = gap.mapping.source_feature
    comp = src.components or {}
    eps = ", ".join(sorted({f"{e['method']} {e['path']}" for e in comp.get("api_endpoints", [])})) or "-"
    routes = ", ".join(sorted({r["path"] for r in comp.get("frontend_routes", [])})) or "-"
    ents = ", ".join(sorted({e["name"] for e in comp.get("data_entities", []) if e.get("name")})) or "-"
    ints = ", ".join(sorted({i["name"] for i in comp.get("integrations", []) if i.get("name")})) or "-"
    name = src.name
    cat = Dimension(gap.category)
    if cat == Dimension.FUNCTIONAL:
        return (f"Implement in A: {name}",
                f"Move the feature “{name}” to application A. Scope in B — {src.description or '-'}.",
                [f"The feature “{name}” is available in A and preserves the business rules from B",
                 "API contract agreed (OpenAPI) and documented", "Integration and E2E tests pass on the A snapshot"],
                ["API contract test", "Service layer integration test", "Comparative E2E scenario B vs A"])
    if cat == Dimension.BACKEND:
        return (f"Backend logic: {name}", f"Implement service logic that corresponds to the B endpoints: {eps}.",
                ["Business rules and validations consistent with B", "Error handling consistent with the A standard"],
                ["Unit tests for business rules", "Service integration test"])
    if cat == Dimension.API:
        return (f"Complete the API contract: {name}", f"Provide counterparts in A for the methods/endpoints from B: {eps}.",
                ["All HTTP operations from B have counterparts in A", "Contract differences documented or adapted"],
                ["Test kontraktowy (schemat OpenAPI) request/response"])
    if cat == Dimension.FRONTEND:
        return (f"UI view: {name}", f"Add a user view/flow in A that corresponds to the B routes: {routes}.",
                ["User flow reproduced 1:1 or deliberately changed", "Form validations and messages consistent"],
                ["E2E test (Playwright) of the user flow"])
    if cat == Dimension.DATA:
        return (f"Data model and migration: {name}", f"Ensure the B entities ({ents}) are represented in the A model and prepare the data transformation.",
                ["Every field from B has a counterpart or a decision to omit it", "No data loss in the trial migration"],
                ["Data transformation test on a (anonymized) production sample"])
    if cat == Dimension.INTEGRATION:
        return (f"Integrations and async processing: {name}", f"Configure in A the integrations used in B: {ints}.",
                ["Queues/events/jobs configured in A", "Error and retry handling (retry/DLQ)"],
                ["Integration test with the message broker"])
    if cat == Dimension.SECURITY:
        return (f"Authorization: {name}", "Reproduce in A the access rules that apply in B (roles/permissions).",
                ["An unauthorized user receives 401/403", "Permission matrix consistent with B or deliberately changed"],
                ["Authorization tests for every role"])
    return (f"Tests in A: {name}", "Prepare tests that confirm the feature works in A.",
            ["Tests cover the scenarios from B", "Tests run in CI against the A snapshot"],
            ["Testy integracyjne", "Test E2E"])


def recommend(ctx: AgentContext, gaps: list[Gap], previous: dict[tuple[str, str], dict]) -> list[Recommendation]:
    proposals = []
    weighs = gap_priority.raised(ctx.db, gaps[0].project_id, {g.mapping.source_feature_id for g in gaps}) if gaps else {}
    gap_by_feature_cat = {(g.mapping.source_feature_id, g.category): g for g in gaps}
    for g in gaps:
        title, desc, ac, tests = _template(g)
        deps = []
        for d in DEPENDS_ON.get(Dimension(g.category), []):
            if dep := gap_by_feature_cat.get((g.mapping.source_feature_id, d)):
                deps.append(dep.title)
        priority = PRIORITY[Severity(g.severity)]
        if steps_why := weighs.get(g.mapping.source_feature_id):
            raised_to = gap_priority.apply(priority, steps_why[0])
            if raised_to != priority:
                desc = f"{desc}\n\nPriority {raised_to} instead of {priority}: {' and '.join(steps_why[1])}."
                priority = raised_to
        proposals.append({"gap_id": g.id, "title": title, "description": desc, "priority": priority,
                          "acceptance_criteria": ac, "suggested_tests": tests, "dependencies": deps})

    valid = ctx.validate(RecommendationProposal, proposals)
    by_id = {g.id: g for g in gaps}
    recs: list[Recommendation] = []
    seen: set[tuple[str, str]] = set()
    for p in valid:
        g = by_id[p.gap_id]
        dedupe = (g.mapping.source_feature_id, p.title)
        if dedupe in seen:  # "do not create duplicate tasks"
            continue
        seen.add(dedupe)
        prev = previous.get((g.mapping.source_feature_id, g.category), {})
        r = Recommendation(gap_id=g.id, title=p.title, description=p.description,
                           priority=prev["priority"] if prev.get("priority_by_hand") else p.priority,  # a person's priority stays
                           priority_by_hand=bool(prev.get("priority_by_hand")),
                           status=prev.get("status", RecommendationStatus.PROPOSED), assignee=prev.get("assignee"),
                           ticket=prev.get("ticket"),
                           acceptance_criteria=p.acceptance_criteria, suggested_tests=p.suggested_tests,
                           dependencies=p.dependencies)
        ctx.db.add(r)
        recs.append(r)
    ctx.db.flush()
    ctx.run.output_summary = {"recommendations": len(recs), "by_priority": dict(Counter(r.priority for r in recs))}
    return recs
