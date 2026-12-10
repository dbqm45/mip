API = "/api/v1"


def _agents(client, run_id):
    return {a["agent_name"]: a for a in client.get(f"{API}/analysis-runs/{run_id}/agents").json()}


def _rerun(client, base_id, stage):
    r = client.post(f"{API}/analyses/{base_id}/rerun", json={"from_stage": stage}, headers={"X-User": "expert"})
    assert r.status_code == 202, r.text
    run = client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    return run


def _mappings(client, pid):
    items = client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
    return {m["source_feature"]["key"]: m for m in items}


def _latest_completed(client, pid):
    return next(r for r in client.get(f"{API}/projects/{pid}/analyses").json() if r["status"] == "COMPLETED")


def test_rerun_from_gaps_reuses_earlier_stages_on_the_same_commits(client, demo):
    pid = demo["project"]["id"]
    base = _latest_completed(client, pid)
    before = _mappings(client, pid)
    run = _rerun(client, base["id"], "gaps")
    assert run["snapshots"]["source_commits"] == base["snapshots"]["source_commits"]
    assert run["snapshots"]["target_commits"] == base["snapshots"]["target_commits"]
    assert run["config"]["rerun_of"] == base["id"] and run["config"]["from_stage"] == "gaps"
    agents = _agents(client, run["id"])
    for name in ("architecture_discovery", "feature_discovery", "semantic_mapping"):
        assert agents[name]["input_summary"]["reused_from"] == base["id"]
    for name in ("gap_analysis", "recommendation"):
        assert "reused_from" not in agents[name]["input_summary"]
    after = _mappings(client, pid)
    assert set(after) == set(before)
    assert all(after[k]["analysis_run_id"] == run["id"] for k in after)  # the new run now owns the mappings
    assert {k: (m["relation_type"], m["review_status"]) for k, m in after.items()} == \
           {k: (m["relation_type"], m["review_status"]) for k, m in before.items()}
    assert run["summary"]["mappings"] == base["summary"]["mappings"]


def test_the_old_run_and_its_history_are_kept(client, demo):
    pid = demo["project"]["id"]
    base = _latest_completed(client, pid)
    run = _rerun(client, base["id"], "mapping")
    assert client.get(f"{API}/analyses/{base['id']}").json()["status"] == "COMPLETED"
    assert _agents(client, base["id"])["semantic_mapping"]["status"] == "COMPLETED"
    agents = _agents(client, run["id"])
    assert "reused_from" in agents["feature_discovery"]["input_summary"]
    assert "reused_from" not in agents["semantic_mapping"]["input_summary"]
    wf = client.get(f"{API}/projects/{pid}/assessment-workflow").json()
    mapping = next(s for s in wf["steps"] if s["key"] == "mapping")
    assert mapping["history"][0]["analysis_id"] == run["id"] and mapping["history"][0]["status"] == "COMPLETED"
    assert mapping["history"][1]["analysis_id"] == base["id"]
    discovery = next(s for s in wf["steps"] if s["key"] == "discovery")
    assert discovery["history"][0]["reused"] is True and discovery["history"][0]["from_stage"] == "mapping"
    assert wf["analysis"]["rerun_of"] == base["id"]


def test_a_decision_made_before_the_rerun_survives_it(client, demo):
    pid = demo["project"]["id"]
    m = _mappings(client, pid)["customer.history"]
    reqs = {r["feature"]["key"]: r for r in client.get(f"{API}/projects/{pid}/requirements?limit=500").json()["items"]}
    req_before = reqs["customer.history"]
    run = _rerun(client, _latest_completed(client, pid)["id"], "discovery")
    after = _mappings(client, pid)["customer.history"]
    assert after["review_status"] == m["review_status"] == "DIFFERENT_BY_DESIGN"
    req_after = {r["feature"]["key"]: r for r in client.get(f"{API}/projects/{pid}/requirements?limit=500").json()["items"]}["customer.history"]
    assert req_after["id"] == req_before["id"]
    detail = client.get(f"{API}/requirements/{req_after['id']}").json()
    assert sum(1 for a in detail["assessments"] if a["superseded_by"] is None) == 1  # same commits: no spurious new assessment chain
    assert run["config"]["from_stage"] == "discovery"


def test_rerun_validation(client, demo):
    base = _latest_completed(client, demo["project"]["id"])
    assert client.post(f"{API}/analyses/{base['id']}/rerun", json={"from_stage": "nope"}).status_code == 422
    assert client.post(f"{API}/analyses/missing/rerun", json={"from_stage": "gaps"}).status_code == 404
