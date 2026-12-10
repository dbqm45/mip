"""Semantic Mapping Agent: find A-equivalents of B features (many-to-many) and score coverage per dimension."""

from __future__ import annotations

from collections import Counter

from ..enums import Coverage, Dimension, RelationType, ReviewStatus
from ..models import AnalysisRun, Feature, FeatureMapping, MappingTarget
from .base import AgentContext
from .contracts import MappingProposal
from ..config import settings
from . import llm
from .llm import feature_files
from .. import metrics
from ..services import ai_register
from .pricing import USAGE_KEYS, cost_usd, total_tokens
from .vocabulary import SynonymIndex, operation_similarity, singular, split_tokens

MATCH_THRESHOLD = 0.6
REVIEW_THRESHOLD = 0.8

SCOPE_DIMENSIONS = {
    Dimension.BACKEND: "BACKEND",
    Dimension.API: "API",
    Dimension.FRONTEND: "FRONTEND",
    Dimension.DATA: "DATA",
    Dimension.INTEGRATION: "INTEGRATION",
    Dimension.SECURITY: "BACKEND",
    Dimension.TESTING: "TESTING",
}


def _c(f: Feature, key: str) -> list:
    return (f.components or {}).get(key, []) or []


def _dimension_coverage(src: Feature, targets: list[Feature], syn: SynonymIndex, scope: set[str]) -> dict[Dimension, Coverage]:
    cov: dict[Dimension, Coverage] = {}

    def applicable(dim: Dimension) -> bool:
        return SCOPE_DIMENSIONS[dim] in scope

    s_eps, t_eps = _c(src, "api_endpoints"), [e for t in targets for e in _c(t, "api_endpoints")]
    if s_eps and applicable(Dimension.BACKEND):
        cov[Dimension.BACKEND] = Coverage.FULL if t_eps else Coverage.NONE
    if s_eps and applicable(Dimension.API):
        s_methods = {e["method"] for e in s_eps}
        t_methods = {e["method"] for e in t_eps}
        cov[Dimension.API] = (
            Coverage.FULL if s_methods <= t_methods else Coverage.PARTIAL if s_methods & t_methods else Coverage.NONE
        )
    if s_eps and applicable(Dimension.SECURITY) and (src.components or {}).get("secured"):
        cov[Dimension.SECURITY] = Coverage.FULL if any((t.components or {}).get("secured") for t in targets) else Coverage.NONE

    if _c(src, "frontend_routes") and applicable(Dimension.FRONTEND):
        cov[Dimension.FRONTEND] = Coverage.FULL if any(_c(t, "frontend_routes") for t in targets) else Coverage.NONE

    s_ent = _c(src, "data_entities")
    if s_ent and applicable(Dimension.DATA):
        t_heads = [split_tokens(e.get("name") or "")[-1:] for t in targets for e in _c(t, "data_entities")]
        t_heads_flat = [h[0] for h in t_heads if h]
        matched = 0
        for e in s_ent:
            head = (split_tokens(e.get("name") or "") or [""])[-1]
            if any(syn.similarity(head, th) >= 0.8 for th in t_heads_flat):
                matched += 1
        cov[Dimension.DATA] = (
            Coverage.FULL if matched == len(s_ent) else Coverage.PARTIAL if matched or t_heads_flat else Coverage.NONE
        )

    s_int = _c(src, "integrations")
    if s_int and applicable(Dimension.INTEGRATION):
        s_types = Counter(i.get("type") for i in s_int)
        t_types = Counter(i.get("type") for t in targets for i in _c(t, "integrations"))
        hit = sum(min(n, t_types.get(k, 0)) for k, n in s_types.items())
        total = sum(s_types.values())
        cov[Dimension.INTEGRATION] = Coverage.FULL if hit >= total else Coverage.PARTIAL if hit or t_types else Coverage.NONE

    if _c(src, "tests") and applicable(Dimension.TESTING):
        cov[Dimension.TESTING] = Coverage.FULL if any(_c(t, "tests") for t in targets) else Coverage.NONE

    functional_dims = [v for k, v in cov.items() if k != Dimension.TESTING]
    if not targets:
        cov[Dimension.FUNCTIONAL] = Coverage.NONE
    elif functional_dims and all(v == Coverage.FULL for v in functional_dims):
        cov[Dimension.FUNCTIONAL] = Coverage.FULL
    else:
        cov[Dimension.FUNCTIONAL] = Coverage.PARTIAL
    return cov


def _candidate_score(src: Feature, tgt: Feature, syn: SynonymIndex) -> tuple[float, str]:
    sc, tc = src.components or {}, tgt.components or {}
    rs = syn.similarity(sc.get("resource", ""), tc.get("resource", ""))
    if rs == 0:
        return 0.0, ""
    os_ = operation_similarity(sc.get("operation", ""), tc.get("operation", ""))
    if os_ == 0:
        # nested resources: customer.addresses vs address.list
        if singular(sc.get("operation", "")) == singular(tc.get("resource", "")) and tc.get("operation") in {"list", "details", "update"}:
            os_ = 0.7
        else:
            return 0.0, ""
    score = round(0.6 * rs + 0.4 * os_, 3)
    how = "identical resource" if rs == 1.0 else "resource synonym (needs confirmation)"
    reason = (f"{how}: {sc.get('resource')} ↔ {tc.get('resource')}; "
              f"operacja {sc.get('operation')} ↔ {tc.get('operation')}")
    return score, reason


def _heuristic_candidates(src: Feature, targets: list[Feature], syn: SynonymIndex) -> list[tuple[Feature, float, str]]:
    cands = []
    for tgt in targets:
        score, reason = _candidate_score(src, tgt, syn)
        if score >= MATCH_THRESHOLD:
            cands.append((tgt, score, reason))
    cands.sort(key=lambda c: -c[1])
    # keep candidates close to the best one (avoid weak tail matches)
    if cands:
        best = cands[0][1]
        cands = [c for c in cands if c[1] >= best - 0.15][:4]
    return cands


def _heuristic_proposal(src: Feature, cands, syn: SynonymIndex, scope: set[str]) -> dict:
    tgt_feats = [c[0] for c in cands]
    cov = _dimension_coverage(src, tgt_feats, syn, scope)
    applicable = [v for k, v in cov.items() if k != Dimension.FUNCTIONAL]
    full_ratio = (sum(v == Coverage.FULL for v in applicable) / len(applicable)) if applicable else 0
    if not cands:
        relation, confidence = RelationType.NO_EQUIVALENT, 0.75
        rationale = "No feature with a matching business responsibility was found in application A."
    else:
        relation = RelationType.ONE_TO_ONE if len(cands) == 1 else RelationType.ONE_TO_MANY
        confidence = round(cands[0][1] * (0.85 + 0.15 * full_ratio), 2)
        rationale = " | ".join(f"{c[0].name}: {c[2]}" for c in cands)
    synonym_based = any(c[1] < 1.0 and "synonym" in c[2] for c in cands)
    review = relation != RelationType.NO_EQUIVALENT and (confidence < REVIEW_THRESHOLD or synonym_based)
    return {
        "source_feature_id": src.id,
        "relation_type": relation,
        "candidates": [
            {"target_feature_id": t.id, "score": s,
             "coverage": _dimension_coverage(src, [t], syn, scope)[Dimension.FUNCTIONAL], "reason": r}
            for t, s, r in cands
        ],
        "coverage": cov,
        "confidence": confidence,
        "human_review_required": review,
        "rationale": rationale,
        "method": "heuristic",
    }


# --------------------------------------------------------------------------- LLM-assisted mapping

_RANK = {Coverage.FULL: 2, Coverage.PARTIAL: 1, Coverage.NONE: 0}


def _payload(f: Feature) -> dict:
    return {"id": f.id, "key": f.key, "name": f.name, "description": f.description, "components": f.components or {}}


def _name_tokens(f: Feature) -> set[str]:
    c = f.components or {}
    text = " ".join([f.key, f.name] + [e.get("path", "") + " " + (e.get("symbol") or "") for e in c.get("api_endpoints", [])])
    return set(split_tokens(text))


def _llm_pool(src: Feature, targets: list[Feature], heur, limit: int) -> list[Feature]:
    """Candidates for the model: heuristic matches first, then same-operation features with other names
    (that is exactly where name matching fails, e.g. CustomerService vs IdentityService)."""
    pool = [c[0] for c in heur]
    sop = (src.components or {}).get("operation", "")
    stoks = _name_tokens(src)
    rest = [t for t in targets if t not in pool and operation_similarity(sop, (t.components or {}).get("operation", "")) > 0]
    rest.sort(key=lambda t: (-operation_similarity(sop, (t.components or {}).get("operation", "")), -len(stoks & _name_tokens(t)), t.key))
    return (pool + rest)[:limit]


def _llm_proposal(ctx: AgentContext, src: Feature, pool: list[Feature], res, heur, syn: SynonymIndex, scope: set[str]) -> dict:
    j = res.judgement
    by_id = {t.id: t for t in pool}
    accepted: list[tuple[Feature, str, str]] = []
    for c in j.candidates:
        if c.target_feature_id not in by_id:
            ctx.run.rejected_outputs += 1  # model referenced a feature it was not shown
            continue
        if c.verdict != "NOT_EQUIVALENT":
            accepted.append((by_id[c.target_feature_id], c.verdict, c.reason))
    tgts = [a[0] for a in accepted]
    structural = _dimension_coverage(src, tgts, syn, scope)
    llm_dims = {d.dimension: Coverage(d.coverage) for d in j.dimensions}
    cov: dict[Dimension, Coverage] = {}
    for dim, v in structural.items():
        if dim == Dimension.FUNCTIONAL:
            continue
        # the model may lower coverage (behavioural difference) but never raise it above what the code structure shows
        llm_v = llm_dims.get(dim.value, v)
        cov[dim] = v if _RANK.get(v, 0) <= _RANK.get(llm_v, 0) else llm_v
    any_partial = any(a[1] == "PARTIAL" for a in accepted)
    if not tgts:
        cov[Dimension.FUNCTIONAL] = Coverage.NONE
    elif not any_partial and all(v == Coverage.FULL for k, v in cov.items() if k != Dimension.TESTING):
        cov[Dimension.FUNCTIONAL] = Coverage.FULL
    else:
        cov[Dimension.FUNCTIONAL] = Coverage.PARTIAL

    relation = (RelationType.NO_EQUIVALENT if not tgts else
                RelationType.ONE_TO_ONE if len(tgts) == 1 else RelationType.ONE_TO_MANY)
    confidence = round(min(1.0, max(0.0, j.confidence)), 2)
    overruled_names = (not tgts and bool(heur)) or any(t not in [h[0] for h in heur] for t in tgts)
    review = j.human_review_required or confidence < REVIEW_THRESHOLD or (overruled_names and relation != RelationType.NO_EQUIVALENT)
    if not tgts and heur:
        review = True  # names matched but the model found no equivalence: a human decides

    # Findings must cite files that were actually supplied (no invented evidence).
    src_files = feature_files(_payload(src))
    tgt_files = set().union(*(feature_files(_payload(t)) for t in pool)) if pool else set()
    findings = []
    for f in j.findings:
        if f.source_path not in src_files or (f.target_path and f.target_path not in tgt_files):
            ctx.run.rejected_outputs += 1
            continue
        findings.append(f.model_dump())

    rationale = j.rationale
    if j.missing_information:
        rationale += " | Missing information: " + "; ".join(j.missing_information)
    return {
        "source_feature_id": src.id,
        "relation_type": relation,
        "candidates": [
            {"target_feature_id": t.id, "score": confidence,
             "coverage": Coverage.FULL if verdict == "EQUIVALENT" else Coverage.PARTIAL, "reason": f"[LLM] {reason}"}
            for t, verdict, reason in accepted
        ],
        "coverage": cov,
        "confidence": confidence,
        "human_review_required": review,
        "rationale": rationale,
        "method": "llm",
        "findings": findings,
    }


def _tokens_and_cost(res) -> tuple[tuple[int, int], float | None]:
    """(input tokens, output tokens) of a request and what it cost; nothing was billed when no answer came back."""
    if res is None or not res.usage:
        return (0, 0), (0.0 if res is not None else None)
    u = {k: res.usage.get(k, 0) for k in USAGE_KEYS}
    return (u.get("input_tokens", 0), u.get("output_tokens", 0)), cost_usd(res.model, u)


def llm_usage_summary(judge, usages, calls: int, errors: list[str]) -> dict:
    """Totals per analysis: tokens per kind, estimated cost, and a per-model split (fallbacks can change the model)."""
    usage_tot: Counter = Counter()
    by_model: dict[str, dict] = {}
    cost, priced = 0.0, True
    for u in usages:
        usage_tot.update({k: u.get(k, 0) for k in USAGE_KEYS})
        m = by_model.setdefault(u.get("model") or "?", {"calls": 0, "total_tokens": 0, "cost_usd": 0.0})
        m["calls"] += 1
        m["total_tokens"] += u.get("total_tokens", 0)
        if u.get("cost_usd") is None:
            priced = False
        else:
            m["cost_usd"] = round(m["cost_usd"] + u["cost_usd"], 6)
            cost += u["cost_usd"]
    return {
        "model": judge.model, "effort": judge.effort, "calls": calls,
        "failures": len(errors), "errors": sorted(set(errors))[:5],
        "usage": dict(usage_tot), "total_tokens": total_tokens(usage_tot),
        "cost_usd": round(cost, 6), "cost_complete": priced, "by_model": by_model,
    }


def map_features(
    ctx: AgentContext,
    analysis: AnalysisRun,
    sources: list[Feature],
    targets: list[Feature],
    synonyms: list[list[str]],
    scope: set[str],
    previous_reviews: dict[str, str],
    judge=None,
) -> list[FeatureMapping]:
    syn = SynonymIndex(synonyms)
    heur = {src.id: _heuristic_candidates(src, targets, syn) for src in sources}

    llm_results: dict = {}
    answered: dict = {}  # answers taken from earlier records instead of a new request
    pools: dict[str, list[Feature]] = {}
    if judge is not None:
        jobs = []
        for src in sources:
            pool = _llm_pool(src, targets, heur[src.id], settings.llm_max_candidates)
            if not pool:
                continue  # nothing to compare against: NO_EQUIVALENT without spending a call
            pools[src.id] = pool
            dims = [d.value for d in _dimension_coverage(src, pool, syn, scope) if d != Dimension.FUNCTIONAL]
            jobs.append((_payload(src), [_payload(t) for t in pool], dims or ["BACKEND"]))
        # A request that was made before, with the same text, is not made again (and not paid for again): its answer is taken from the
        # record. Only a real model: the demo one is free.
        if judge.model != llm.DEMO_MODEL:
            for job in jobs:
                hit = ai_register.find_answer(ctx.db, analysis.project_id, ai_register.digest(llm.render_request(*job)), llm.LLM_PROMPT_VERSION)
                if hit is not None:
                    answered[job[0]["id"]] = llm.JudgeResult(source_id=job[0]["id"], judgement=llm.MappingJudgement.model_validate(hit.response),
                                                             model=hit.model, reused_from=hit.id)
        llm_results = {**judge.judge_many([j for j in jobs if j[0]["id"] not in answered]), **answered}
        # what was sent, and what it cost, written down (todo #12): the audit, and the account of the month
        ai_register.record(
            ctx.db, project_id=analysis.project_id, run_id=analysis.id, provider="demo" if judge.model == llm.DEMO_MODEL else "anthropic",
            model=judge.model, prompt_version=llm.LLM_PROMPT_VERSION, jobs=jobs, results=llm_results, render=llm.render_request,
            files_of=llm.feature_files, usage_of=lambda r: _tokens_and_cost(r))

    proposals: list[dict] = []
    llm_errors: list[str] = []
    usage_by_source: dict[str, dict] = {}
    for src in sources:
        res = llm_results.get(src.id)
        if res is not None and res.usage:  # refusals and truncated answers are billed too
            u = {k: res.usage.get(k, 0) for k in USAGE_KEYS}
            usage_by_source[src.id] = {**u, "model": res.model, "total_tokens": total_tokens(u),
                                       "cost_usd": cost_usd(res.model, u)}
        if res is not None and res.judgement is not None:
            proposals.append(_llm_proposal(ctx, src, pools[src.id], res, heur[src.id], syn, scope))
            continue
        p = _heuristic_proposal(src, heur[src.id], syn, scope)
        if res is not None:  # the model was asked but failed: keep the heuristic result, flag for review
            p["method"] = "heuristic_fallback"
            p["human_review_required"] = p["relation_type"] != RelationType.NO_EQUIVALENT or bool(pools.get(src.id))
            p["rationale"] += f" | LLM analysis unavailable: {res.error}"
            llm_errors.append(res.error or "?")
        proposals.append(p)

    valid = ctx.validate(MappingProposal, proposals)

    # MANY_TO_ONE / MANY_TO_MANY: a target feature used by several source features
    usage = Counter(c.target_feature_id for p in valid for c in p.candidates)
    mappings: list[FeatureMapping] = []
    for p in valid:
        relation = p.relation_type
        if any(usage[c.target_feature_id] > 1 for c in p.candidates):
            relation = RelationType.MANY_TO_ONE if relation == RelationType.ONE_TO_ONE else RelationType.MANY_TO_MANY
        review_status = previous_reviews.get(p.source_feature_id) or (
            ReviewStatus.PENDING if p.human_review_required else ReviewStatus.NOT_REQUIRED
        )
        m = FeatureMapping(
            project_id=analysis.project_id,
            analysis_run_id=analysis.id,
            source_feature_id=p.source_feature_id,
            relation_type=relation,
            confidence=p.confidence,
            rationale=p.rationale,
            review_required=p.human_review_required or relation in {RelationType.MANY_TO_ONE, RelationType.MANY_TO_MANY},
            review_status=review_status,
            method=p.method,
            findings=p.findings,
            llm_usage=usage_by_source.get(p.source_feature_id),
        )
        if m.review_required and review_status == ReviewStatus.NOT_REQUIRED:
            m.review_status = ReviewStatus.PENDING
        ctx.db.add(m)
        ctx.db.flush()
        for c in p.candidates:
            ctx.db.add(MappingTarget(mapping_id=m.id, target_feature_id=c.target_feature_id,
                                     coverage_dimension=Dimension.FUNCTIONAL, coverage=c.coverage, score=c.score, notes=c.reason))
        # Aggregated coverage per dimension is stored with target_feature_id = NULL.
        for dim, value in p.coverage.items():
            ctx.db.add(MappingTarget(mapping_id=m.id, target_feature_id=None, coverage_dimension=dim, coverage=value))
        mappings.append(m)
    ctx.db.flush()
    summary = {
        "mappings": len(mappings),
        "relations": dict(Counter(m.relation_type for m in mappings)),
        "review_required": sum(m.review_required for m in mappings),
        "methods": dict(Counter(m.method for m in mappings)),
    }
    if judge is not None:
        summary["llm"] = llm_usage_summary(judge, usage_by_source.values(), len(llm_results) - len(answered), llm_errors)
        summary["llm"]["reused"] = len(answered)  # answers taken from earlier records: nothing was sent for them
        metrics.record_llm(summary["llm"])
    ctx.run.output_summary = summary
    return mappings
