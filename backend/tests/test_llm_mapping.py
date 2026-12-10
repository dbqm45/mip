"""LLM-assisted mapping through the real Anthropic SDK with a mocked HTTP transport (no network, no cost)."""

import json
import re

import anthropic
import httpx2
import pytest

from mip.agents import llm

API = "/api/v1"
CUSTOMER_CTRL = "src/main/java/com/b/customer/CustomerController.java"


class FakeClaude:
    def __init__(self):
        self.requests: list[dict] = []

    def judgement_for(self, src_key: str, cands: dict[str, str]) -> dict | str:
        def ok(verdicts, dims, findings=(), conf=0.9, review=False):
            return {"candidates": [{"target_feature_id": cands[k], "verdict": v, "reason": f"ocena {k}"} for k, v in verdicts],
                    "dimensions": [{"dimension": d, "coverage": c, "note": ""} for d, c in dims],
                    "findings": list(findings), "confidence": conf, "human_review_required": review,
                    "rationale": f"rationale for {src_key}", "missing_information": []}

        if src_key == "customer.list":
            return ok(
                [("account.list", "PARTIAL")] + [(k, "NOT_EQUIVALENT") for k in cands if k != "account.list"],
                [("API", "PARTIAL"), ("BACKEND", "FULL")],
                findings=[
                    {"dimension": "API", "severity": "HIGH", "description": "A does not support the status filter",
                     "intentional_difference_suspected": False, "source_path": CUSTOMER_CTRL, "source_line": 18,
                     "target_path": "app/api.py", "target_line": 7},
                    # invented evidence: must be rejected
                    {"dimension": "DATA", "severity": "LOW", "description": "made up",
                     "intentional_difference_suspected": False, "source_path": "nie/istnieje.java", "source_line": 1,
                     "target_path": None, "target_line": None},
                ],
                conf=0.82,
            )
        if src_key == "customer.export":
            return ok([(k, "NOT_EQUIVALENT") for k in cands], [])
        if src_key == "customer.history":
            return "refusal"
        if src_key == "customer.details":
            # model references a feature it was not shown: rejected, the rest still used
            j = ok([(next(iter(cands)), "EQUIVALENT")], [("API", "FULL")])
            j["candidates"].append({"target_feature_id": "not-a-real-id", "verdict": "EQUIVALENT", "reason": "?"})
            return j
        first = next(iter(cands))
        return ok([(first, "EQUIVALENT")], [("API", "FULL"), ("BACKEND", "FULL")])

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        text = body["messages"][0]["content"]
        feats = re.findall(r'<feature app="([AB])" id="([^"]+)" key="([^"]+)">', text)
        src_key = next(k for app, _, k in feats if app == "B")
        cands = {k: i for app, i, k in feats if app == "A"}
        j = self.judgement_for(src_key, cands)
        usage = {"input_tokens": 1000, "output_tokens": 200, "cache_read_input_tokens": 800, "cache_creation_input_tokens": 0}
        if j == "refusal":
            return httpx2.Response(200, json={
                "id": "msg_r", "type": "message", "role": "assistant", "model": body["model"], "content": [],
                "stop_reason": "refusal", "stop_sequence": None, "usage": usage,
                "stop_details": {"type": "refusal", "category": None, "explanation": "test"}})
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": body["model"],
            "content": [{"type": "text", "text": json.dumps(j)}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": usage})


@pytest.fixture(scope="module")
def llm_project(client, demo):
    fake = FakeClaude()
    sdk = anthropic.Anthropic(api_key="test", max_retries=0,
                              http_client=httpx2.Client(transport=httpx2.MockTransport(fake.handler)))
    mp = pytest.MonkeyPatch()
    mp.setattr(llm, "make_judge", lambda provider="anthropic": llm.AnthropicJudge(client=sdk))
    r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json={
        "source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"],
        "mapping_provider": "anthropic"})
    mp.undo()
    assert r.status_code == 202, r.text
    run = client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    return {"fake": fake, "run": run, "pid": demo["project"]["id"]}


def _mapping(client, pid, key):
    items = client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
    return next(m for m in items if m["source_feature"]["key"] == key)


def test_request_shape(llm_project):
    body = llm_project["fake"].requests[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    # repository code is wrapped as data
    assert "<code path=" in body["messages"][0]["content"]


def test_partial_equivalence_lowers_coverage_and_creates_gap(client, llm_project):
    pid = llm_project["pid"]
    m = _mapping(client, pid, "customer.list")
    assert m["method"] == "llm"
    assert [c["feature"]["key"] for c in m["candidates"]] == ["account.list"]
    assert m["coverage"]["API"] == "PARTIAL"
    assert m["coverage"]["FUNCTIONAL"] == "PARTIAL"
    assert len(m["findings"]) == 1 and "status" in m["findings"][0]["description"]
    gaps = client.get(f"{API}/projects/{pid}/gaps?limit=500&status=").json()["items"]
    api_gap = next(g for g in gaps if g["feature"]["key"] == "customer.list" and g["category"] == "API")
    detail = client.get(f"{API}/gaps/{api_gap['id']}").json()
    assert "status filter" in detail["description"]
    assert any(e["path"] == CUSTOMER_CTRL for e in detail["evidence_refs"])


def test_model_cannot_invent_equivalence_or_evidence(client, llm_project):
    pid = llm_project["pid"]
    assert _mapping(client, pid, "customer.export")["relation_type"] == "NO_EQUIVALENT"
    details = _mapping(client, pid, "customer.details")
    assert all(c["feature"]["key"] != "not-a-real-id" for c in details["candidates"])
    agents = client.get(f"{API}/analysis-runs/{llm_project['run']['id']}/agents").json()
    sm = next(a for a in agents if a["agent_name"] == "semantic_mapping")
    assert sm["model"] == "claude-opus-5-5"
    assert sm["rejected_outputs"] >= 2  # invented file path + unknown candidate id
    assert sm["output_summary"]["llm"]["calls"] == len(llm_project["fake"].requests)
    assert sm["output_summary"]["llm"]["usage"]["cache_read_input_tokens"] > 0


def test_refusal_falls_back_to_heuristic_and_requires_review(client, llm_project):
    m = _mapping(client, llm_project["pid"], "customer.history")
    assert m["method"] == "heuristic_fallback"
    assert m["review_required"]
    assert "refusal" in m["rationale"]


def test_tokens_and_cost_are_reported(client, llm_project):
    pid = llm_project["pid"]
    n = len(llm_project["fake"].requests)
    # fake usage per call: 1000 in, 200 out, 800 cache read -> Opus 5.5: (1000*4 + 200*20 + 800*0.2) / 1e6
    per_call = (1000 * 4 + 200 * 20 + 800 * 0.2) / 1_000_000
    s = llm_project["run"]["summary"]["llm"]
    assert s["calls"] == n
    assert s["total_tokens"] == n * 2000
    assert abs(s["cost_usd"] - n * per_call) < 1e-6
    assert s["by_model"]["claude-opus-5-5"]["calls"] == n
    m = _mapping(client, pid, "customer.list")
    assert m["llm_usage"]["total_tokens"] == 2000
    assert abs(m["llm_usage"]["cost_usd"] - per_call) < 1e-9
    # refused calls are billed too
    assert _mapping(client, pid, "customer.history")["llm_usage"]["total_tokens"] == 2000
    d = client.get(f"{API}/projects/{pid}/dashboard").json()
    assert d["llm_usage"]["calls"] >= n and d["llm_usage"]["cost_usd"] > 0


def test_pricing_unknown_model_and_override(monkeypatch):
    from mip.agents import pricing

    u = {"input_tokens": 1_000_000, "output_tokens": 0}
    assert pricing.cost_usd("claude-sonnet-5-5", u) == 2.0
    assert pricing.cost_usd("some-unknown-model", u) is None
    monkeypatch.setenv("MIP_LLM_PRICING", '{"some-unknown-model": {"input": 1, "output": 1, "cache_read": 0, "cache_write": 0}}')
    assert pricing.cost_usd("some-unknown-model", u) == 1.0
