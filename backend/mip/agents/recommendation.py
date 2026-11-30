"""Recommendation Agent: converts gaps into an actionable migration backlog with acceptance criteria."""

from __future__ import annotations

from collections import Counter

from ..enums import Dimension, Priority, RecommendationStatus, Severity
from ..models import Gap, Recommendation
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
        return (f"Zaimplementuj w A: {name}",
                f"Przenieś funkcjonalność „{name}” do aplikacji A. Zakres w B — {src.description or '-'}.",
                [f"Funkcjonalność „{name}” dostępna w A z zachowaniem reguł biznesowych z B",
                 "Kontrakt API uzgodniony (OpenAPI) i opisany", "Testy integracyjne i E2E przechodzą na snapshotcie A"],
                ["Test kontraktowy API", "Test integracyjny warstwy serwisowej", "Scenariusz E2E porównawczy B vs A"])
    if cat == Dimension.BACKEND:
        return (f"Logika backendowa: {name}", f"Zaimplementuj logikę serwisową odpowiadającą endpointom B: {eps}.",
                ["Reguły biznesowe i walidacje zgodne z B", "Obsługa błędów zgodna ze standardem A"],
                ["Testy jednostkowe reguł biznesowych", "Test integracyjny serwisu"])
    if cat == Dimension.API:
        return (f"Uzupełnij kontrakt API: {name}", f"Zapewnij w A odpowiedniki metod/endpointów z B: {eps}.",
                ["Wszystkie operacje HTTP z B mają odpowiedniki w A", "Różnice kontraktu udokumentowane lub zaadaptowane"],
                ["Test kontraktowy (schemat OpenAPI) request/response"])
    if cat == Dimension.FRONTEND:
        return (f"Widok UI: {name}", f"Dodaj w A widok/proces użytkownika odpowiadający ścieżkom B: {routes}.",
                ["Przepływ użytkownika odwzorowany 1:1 lub świadomie zmieniony", "Walidacje formularzy i komunikaty zgodne"],
                ["Test E2E (Playwright) przepływu użytkownika"])
    if cat == Dimension.DATA:
        return (f"Model danych i migracja: {name}", f"Zapewnij odwzorowanie encji B ({ents}) w modelu A i przygotuj transformację danych.",
                ["Każde pole z B ma odpowiednik lub decyzję o pominięciu", "Brak utraty danych w migracji próbnej"],
                ["Test transformacji danych na próbce produkcyjnej (zanonimizowanej)"])
    if cat == Dimension.INTEGRATION:
        return (f"Integracje i przetwarzanie async: {name}", f"Skonfiguruj w A integracje używane w B: {ints}.",
                ["Kolejki/eventy/joby skonfigurowane w A", "Obsługa błędów i ponowień (retry/DLQ)"],
                ["Test integracyjny z brokerem wiadomości"])
    if cat == Dimension.SECURITY:
        return (f"Autoryzacja: {name}", "Odwzoruj w A reguły dostępu obowiązujące w B (role/uprawnienia).",
                ["Nieuprawniony użytkownik otrzymuje 401/403", "Macierz uprawnień zgodna z B lub świadomie zmieniona"],
                ["Testy autoryzacji dla każdej roli"])
    return (f"Testy w A: {name}", "Przygotuj testy potwierdzające działanie funkcjonalności w A.",
            ["Testy pokrywają scenariusze z B", "Testy uruchamiane w CI dla snapshotu A"],
            ["Testy integracyjne", "Test E2E"])


def recommend(ctx: AgentContext, gaps: list[Gap], previous: dict[tuple[str, str], dict]) -> list[Recommendation]:
    proposals = []
    gap_by_feature_cat = {(g.mapping.source_feature_id, g.category): g for g in gaps}
    for g in gaps:
        title, desc, ac, tests = _template(g)
        deps = []
        for d in DEPENDS_ON.get(Dimension(g.category), []):
            if dep := gap_by_feature_cat.get((g.mapping.source_feature_id, d)):
                deps.append(dep.title)
        proposals.append({"gap_id": g.id, "title": title, "description": desc, "priority": PRIORITY[Severity(g.severity)],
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
                           priority=prev.get("priority", p.priority),
                           status=prev.get("status", RecommendationStatus.PROPOSED), assignee=prev.get("assignee"),
                           acceptance_criteria=p.acceptance_criteria, suggested_tests=p.suggested_tests,
                           dependencies=p.dependencies)
        ctx.db.add(r)
        recs.append(r)
    ctx.db.flush()
    ctx.run.output_summary = {"recommendations": len(recs), "by_priority": dict(Counter(r.priority for r in recs))}
    return recs
