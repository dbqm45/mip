import sys
API = "/api/v1"
PY = sys.executable.replace("\\", "/")
PASS_CMD = f"\"{PY}\" -c \"raise SystemExit(0)\""
FAIL_CMD = f"\"{PY}\" -c \"raise SystemExit(1)\""


def _features(client, app_id):
    return {f["key"]: f for f in client.get(f"{API}/applications/{app_id}/features?limit=500").json()["items"]}


def _mapping_for(client, project_id, key):
    items = client.get(f"{API}/projects/{project_id}/mappings?limit=500").json()["items"]
    return next(m for m in items if m["source_feature"]["key"] == key)


def test_project_crud(client):
    r = client.post(f"{API}/projects", json={"name": "X"})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.patch(f"{API}/projects/{pid}", json={"description": "d"}).json()["description"] == "d"
    assert any(p["id"] == pid for p in client.get(f"{API}/projects").json())
    assert client.get(f"{API}/projects/nope").json()["error"]["code"] == "not_found"


def test_repository_url_with_credentials_rejected(client, demo):
    r = client.post(f"{API}/applications/{demo['source']['id']}/repositories",
                    json={"name": "x", "provider_url": "https://user:token@github.com/o/r.git"})
    assert r.status_code == 422


def test_analysis_completed_with_reproducibility_data(client, demo):
    run = client.get(f"{API}/analyses/{demo['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    assert run["snapshots"]["source_commits"] and run["snapshots"]["target_commits"]
    assert run["config"]["prompt_versions"]["semantic_mapping"]
    agents = client.get(f"{API}/analysis-runs/{demo['analysis_id']}/agents").json()
    assert [a["agent_name"] for a in agents] == [
        "architecture_discovery", "feature_discovery", "semantic_mapping", "behavioral_analysis", "gap_analysis", "recommendation"]
    assert all(a["status"] == "COMPLETED" for a in agents)


def test_feature_discovery_has_evidence(client, demo):
    src = _features(client, demo["source"]["id"])
    assert {"customer.list", "customer.export", "customer.history", "order.cancel", "report.generate"} <= set(src)
    detail = client.get(f"{API}/features/{src['customer.export']['id']}").json()
    kinds = {e["kind"] for e in detail["evidence"]}
    assert {"API", "INTEGRATION"} <= kinds
    parts = detail["description"].split("; ")
    assert any(p.startswith("API: ") for p in parts) and any(p.startswith("Integration: ") for p in parts)
    assert all(e["path"] and e["commit_sha"] for e in detail["evidence"])


def test_semantic_mapping_across_renamed_services(client, demo):
    pid = demo["project"]["id"]
    m = _mapping_for(client, pid, "customer.list")
    assert m["relation_type"] in ("ONE_TO_ONE", "MANY_TO_ONE")
    assert m["candidates"][0]["feature"]["key"] == "account.list"
    assert m["review_required"]  # synonym-based → human must confirm
    addr = _mapping_for(client, pid, "customer.addresses")
    assert addr["candidates"][0]["feature"]["key"] == "profile.addresses"
    assert _mapping_for(client, pid, "customer.export")["relation_type"] == "NO_EQUIVALENT"


def test_gaps_and_recommendations(client, demo):
    pid = demo["project"]["id"]
    gaps = client.get(f"{API}/projects/{pid}/gaps?limit=500").json()["items"]
    cats = {(g["feature"]["key"], g["category"]) for g in gaps}
    assert ("customer.export", "FUNCTIONAL") in cats
    assert ("customer.delete", "SECURITY") in cats
    assert ("customer.history", "FRONTEND") in cats
    g = next(g for g in gaps if g["feature"]["key"] == "customer.export")
    recs = client.get(f"{API}/gaps/{g['id']}/recommendations").json()
    assert recs and recs[0]["acceptance_criteria"]
    r = client.patch(f"{API}/recommendations/{recs[0]['id']}", json={"status": "APPROVED", "assignee": "jan"})
    assert r.json()["status"] == "APPROVED"


def test_backlog_is_ordered_by_priority_then_gap_severity(client, demo):
    from mip.db import SessionLocal
    from mip.models import Gap, Recommendation

    pid = demo["project"]["id"]
    url = f"{API}/projects/{pid}/recommendations?limit=500"
    rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    items = client.get(url).json()["items"]
    keys = [(i["priority"], rank[i["gap_severity"]]) for i in items]
    assert len(items) > 1
    assert keys == sorted(keys), "P1 first; within a priority, Critical before High before Medium before Low"

    # Force a conflict with the alphabetical order: the last P1 item gets the most severe gap.
    last_p1 = [i for i in items if i["priority"] == "P1"][-1]
    with SessionLocal() as db:
        gap = db.get(Recommendation, last_p1["id"]).gap
        before, gap.severity = gap.severity, "CRITICAL"
        db.commit()
        gap_id = gap.id
    n_critical = sum(1 for i in items if i["priority"] == "P1" and i["gap_severity"] == "CRITICAL") + 1
    try:
        top = client.get(url).json()["items"][:n_critical]
        assert all(i["gap_severity"] == "CRITICAL" for i in top)
        assert last_p1["id"] in {i["id"] for i in top}, "a Critical gap comes before the High ones of the same priority"
    finally:
        with SessionLocal() as db:
            db.get(Gap, gap_id).severity = before
            db.commit()


def test_backlog_filters_by_gap_category(client, demo):
    pid = demo["project"]["id"]
    everything = client.get(f"{API}/projects/{pid}/recommendations?limit=500").json()["items"]
    category = everything[0]["gap_category"]
    only = client.get(f"{API}/projects/{pid}/recommendations?limit=500&category={category}").json()["items"]
    assert only and all(i["gap_category"] == category for i in only)
    assert len(only) == sum(1 for i in everything if i["gap_category"] == category)
    assert client.get(f"{API}/projects/{pid}/recommendations?category=NO_SUCH").json()["items"] == []


def test_review_flow_and_status(client, demo):
    pid = demo["project"]["id"]
    m = _mapping_for(client, pid, "customer.list")
    assert m["source_feature"]["status"] == "REQUIRES_REVIEW"
    r = client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "ACCEPT_MAPPING", "comment": "ok"},
                    headers={"X-User": "architect"})
    assert r.status_code == 200
    assert r.json()["review_status"] == "ACCEPTED"
    assert r.json()["source_feature"]["status"] == "IMPLEMENTED"
    # DIFFERENT_BY_DESIGN requires a justification
    h = _mapping_for(client, pid, "customer.history")
    assert client.post(f"{API}/mappings/{h['id']}/review", json={"decision": "DIFFERENT_BY_DESIGN"}).status_code == 422
    r = client.post(f"{API}/mappings/{h['id']}/review",
                    json={"decision": "DIFFERENT_BY_DESIGN", "comment": "History only in the API, PO decision"})
    assert r.json()["source_feature"]["status"] == "DIFFERENT_BY_DESIGN"
    decisions = client.get(f"{API}/projects/{pid}/decisions").json()
    assert {d["reviewer"] for d in decisions} >= {"architect"}


def test_verified_status_only_from_passing_tests(client, demo):
    pid = demo["project"]["id"]
    tgt = _features(client, demo["target"]["id"])
    m = _mapping_for(client, pid, "customer.details")
    client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "ACCEPT_MAPPING"})
    repo = demo["repos"]["account-service"]["id"]
    # failing test → not verified
    r = client.post(f"{API}/features/{tgt['account.details']['id']}/verification-runs",
                    json={"repository_id": repo, "command": FAIL_CMD})
    assert r.status_code == 202
    assert client.get(f"{API}/verification-runs/{r.json()['id']}").json()["result"] == "FAILED"
    assert _mapping_for(client, pid, "customer.details")["source_feature"]["status"] == "IMPLEMENTED"
    # passing test on the analysed snapshot → FUNCTIONALLY_VERIFIED
    r = client.post(f"{API}/features/{tgt['account.details']['id']}/verification-runs",
                    json={"repository_id": repo, "command": PASS_CMD})
    assert client.get(f"{API}/verification-runs/{r.json()['id']}").json()["result"] == "PASSED"
    assert _mapping_for(client, pid, "customer.details")["source_feature"]["status"] == "FUNCTIONALLY_VERIFIED"
    # verification against a source (B) repository is refused
    bad = client.post(f"{API}/features/{tgt['account.details']['id']}/verification-runs",
                      json={"repository_id": demo["repos"]["customer-service"]["id"], "command": PASS_CMD})
    assert bad.status_code == 422


def test_reanalysis_keeps_decisions(client, demo):
    pid = demo["project"]["id"]
    before = _mapping_for(client, pid, "customer.history")["review_status"]
    r = client.post(f"{API}/projects/{pid}/analyses",
                    json={"source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"]})
    assert client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()["status"] == "COMPLETED"
    after = _mapping_for(client, pid, "customer.history")
    assert after["analysis_run_id"] == r.json()["analysis_id"]
    assert after["review_status"] == before == "DIFFERENT_BY_DESIGN"


def test_dashboard_and_export(client, demo):
    pid = demo["project"]["id"]
    d = client.get(f"{API}/projects/{pid}/dashboard").json()
    assert d["kpi"]["source_features"] >= 10
    assert d["kpi"]["evidence_ratio"] == 1.0
    assert any(c["name"] == "Customer Management" for c in d["capabilities"])
    csv = client.get(f"{API}/projects/{pid}/export?format=csv")
    assert csv.status_code == 200 and "customer.export" in csv.text
    assert client.get(f"{API}/projects/{pid}/export?format=json").json()["mappings"]


def test_demo_endpoint_creates_demo_project(client):
    from mip import seed

    r = client.post(f"{API}/demo")  # MIP_SYNC_JOBS: the seed runs inline
    assert r.status_code in (200, 202)
    state = client.get(f"{API}/demo").json()
    assert state["project_id"] and not state["loading"]
    pid = state["project_id"]
    runs = client.get(f"{API}/projects/{pid}/analyses").json()
    assert [r["status"] for r in runs] == ["COMPLETED", "COMPLETED"]
    assert runs[0]["config"]["mapping_provider"] == "demo"  # newest first: offline LLM simulation
    assert runs[0]["summary"]["llm"]["cost_usd"] == 0
    verifications = {v["feature_key"]: v["result"] for v in client.get(f"{API}/projects/{pid}/verification-runs").json()}
    assert verifications == {"account.details": "PASSED", "profile.addresses": "FAILED"}
    assert client.get(f"{API}/projects/{pid}/decisions").json()
    m = next(m for m in client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
             if m["source_feature"]["key"] == "customer.list")
    assert m["method"] == "llm" and any("status" in f["description"] for f in m["findings"])
    # a second call does not create another project
    assert client.post(f"{API}/demo").json()["status"] == "exists"
    assert sum(p["name"] == seed.DEMO_NAME for p in client.get(f"{API}/projects").json()) == 1
