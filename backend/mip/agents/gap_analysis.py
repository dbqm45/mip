"""Gap Analysis Agent: turns mapping coverage into gaps (missing / divergent / risky), per dimension."""

from __future__ import annotations

from collections import Counter

from ..enums import Coverage, Dimension, EvidenceKind, GapStatus, RelationType, ReviewStatus, Severity
from ..models import Feature, FeatureMapping, Gap
from .base import AgentContext
from .contracts import GapProposal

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
    Dimension.BACKEND: ("Brak logiki backendowej", "Logika serwisowa obsługująca funkcjonalność nie została odnaleziona w A."),
    Dimension.API: ("Niezgodność kontraktu API", "Metody/endpointy z B nie mają pełnych odpowiedników w A."),
    Dimension.FRONTEND: ("Brak widoku w UI", "Widok/ścieżka frontendowa z B nie ma odpowiednika w A."),
    Dimension.DATA: ("Różnice w modelu danych", "Encje danych z B nie mają (pełnych) odpowiedników w A; możliwa transformacja lub utrata danych."),
    Dimension.INTEGRATION: ("Brak integracji / przetwarzania asynchronicznego", "Kolejki, eventy lub zadania cykliczne z B nie są skonfigurowane w A."),
    Dimension.SECURITY: ("Brak autoryzacji", "Endpointy w B są zabezpieczone regułami dostępu, w A nie wykryto analogicznej kontroli."),
    Dimension.TESTING: ("Brak testów w A", "W B istnieją testy tej funkcjonalności, w A nie wykryto testów."),
}

IMPACT = {
    Dimension.BACKEND: ("Funkcjonalność nie zadziała po wyłączeniu B.", "Wymaga implementacji serwisu/handlera."),
    Dimension.API: ("Klienci API mogą przestać działać.", "Zmiana kontraktu, możliwe adaptery lub wersjonowanie."),
    Dimension.FRONTEND: ("Użytkownicy stracą dostęp do procesu w UI.", "Nowy widok/komponent i routing."),
    Dimension.DATA: ("Ryzyko utraty lub niespójności danych.", "Migracja schematu i transformacja danych."),
    Dimension.INTEGRATION: ("Procesy zależne od zdarzeń/kolejek mogą się zatrzymać.", "Konfiguracja brokerów, kolejek, jobów."),
    Dimension.SECURITY: ("Ryzyko nieuprawnionego dostępu do danych.", "Reguły RBAC / polityki autoryzacji."),
    Dimension.TESTING: ("Brak dowodu poprawnego działania.", "Testy integracyjne/kontraktowe/E2E."),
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
    note = " (model sugeruje świadomą różnicę — zdecyduj w przeglądzie mapowania)" if f.get("intentional_difference_suspected") else ""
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
        text = "Różnice wykryte w kodzie (LLM):\n" + "\n".join(_finding_line(f) for f in items)
        if dim in existing:
            p = existing[dim]
            p["description"] = f"{p['description']}\n\n{text}"
            p["severity"] = max(Severity(p["severity"]), sev, key=SEV_ORDER.index)
            p["evidence"] = p["evidence"] + refs
        else:
            title, _ = TEXT.get(Dimension(dim), ("Różnica w zachowaniu", ""))
            bi, ti = IMPACT.get(Dimension(dim), ("Zachowanie w A różni się od B.", "Wymaga zmiany w A."))
            proposals.append({
                "mapping_id": m.id, "category": Dimension(dim), "severity": sev,
                "title": f"{title}: {src.name} (różnica w zachowaniu)", "description": text,
                "business_impact": bi, "technical_impact": ti, "confidence": m.confidence, "evidence": refs,
            })


def analyze(ctx: AgentContext, project_id: str, mappings: list[FeatureMapping], previous_status: dict[tuple[str, str], str]) -> list[Gap]:
    proposals: list[dict] = []
    for m in mappings:
        src = m.source_feature
        if m.review_status == ReviewStatus.DIFFERENT_BY_DESIGN:
            continue  # accepted difference: no gap
        if m.relation_type == RelationType.NO_EQUIVALENT or m.review_status == ReviewStatus.REJECTED:
            proposals.append({
                "mapping_id": m.id,
                "category": Dimension.FUNCTIONAL,
                "severity": Severity.HIGH,
                "title": f"Brak odpowiednika: {src.name}",
                "description": (f"Funkcjonalność „{src.name}” z aplikacji B nie ma potwierdzonego odpowiednika w A. "
                                f"Zakres w B: {src.description or '-'}"),
                "business_impact": "Funkcjonalność zostanie utracona po wyłączeniu aplikacji B.",
                "technical_impact": "Wymagana pełna implementacja w A (backend, API, UI, dane wg zakresu).",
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
                "title": f"{title}: {src.name}" + (" (częściowo)" if value == Coverage.PARTIAL else ""),
                "description": desc,
                "business_impact": bi,
                "technical_impact": ti,
                "confidence": m.confidence,
                "evidence": _feature_evidence(src, DIM_EVIDENCE.get(dim)),
            })
        _merge_findings(m, proposals, start)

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
