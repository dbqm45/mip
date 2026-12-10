API = "/api/v1"


def _workflow(client, demo):
    return client.get(f"{API}/projects/{demo['project']['id']}/assessment-workflow").json()


def test_eight_steps_in_order_and_all_of_them_available(client, demo):
    wf = _workflow(client, demo)
    assert [s["title"] for s in wf["steps"]] == [
        "Functional Discovery", "Semantic Analysis", "Behavioral Analysis", "Structural Analysis",
        "UI Journey Analysis", "Equivalence Mapping", "Evidence & Verification", "Equivalence Assessment"]
    by = {s["key"]: s for s in wf["steps"]}
    assert by["behavioral"]["available"] and by["behavioral"]["status"] == "COMPLETED"
    assert all(s["available"] for s in wf["steps"])
    assert by["discovery"]["status"] == "COMPLETED"
    assert all(s["goal"] and s["scope"] for s in wf["steps"])


def test_completed_does_not_mean_a_good_result(client, demo):
    wf = _workflow(client, demo)
    structural = next(s for s in wf["steps"] if s["key"] == "structural")
    assert structural["status"] == "COMPLETED"
    assert any(f["label"] == "open gaps" and f["value"] > 0 for f in structural["facts"])  # done, yet gaps remain
    assert structural["issues"]


def test_results_and_decisions_are_separate_from_progress(client, demo):
    wf = _workflow(client, demo)
    assert wf["results"]["outcomes"]  # assessments exist
    assert wf["decision"]["requirements"] >= len(wf["results"]["outcomes"])
    assessment = next(s for s in wf["steps"] if s["key"] == "assessment")
    assert assessment["status"] in ("NEEDS_REVIEW", "IN_PROGRESS", "COMPLETED")
    if wf["decision"]["states"].get("DRAFT"):
        assert assessment["status"] == "NEEDS_REVIEW" and assessment["decisions_required"]


def test_history_keeps_earlier_runs_after_another_analysis(client, demo):
    pid = demo["project"]["id"]
    before = len(next(s for s in _workflow(client, demo)["steps"] if s["key"] == "discovery")["history"])
    r = client.post(f"{API}/projects/{pid}/analyses",
                    json={"source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"]})
    assert client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()["status"] == "COMPLETED"
    history = next(s for s in _workflow(client, demo)["steps"] if s["key"] == "discovery")["history"]
    assert len(history) >= max(2, min(5, before + 1))
    assert history[0]["analysis_id"] == r.json()["analysis_id"] and history[0]["status"] == "COMPLETED"
    assert history[1]["status"] == "COMPLETED"  # the earlier result is still there
    assert history[0]["target_commits"]


def test_a_failing_test_is_reported_with_the_feature_name(client, demo):
    import sys

    py = sys.executable.replace("\\", "/")
    target = next(f for f in client.get(f"{API}/applications/{demo['target']['id']}/features?limit=500").json()["items"]
                  if f["key"] == "account.details")
    client.post(f"{API}/features/{target['id']}/verification-runs",
                json={"repository_id": demo["repos"]["account-service"]["id"], "command": f"\"{py}\" -c \"raise SystemExit(1)\""})
    evidence = next(s for s in _workflow(client, demo)["steps"] if s["key"] == "evidence")
    assert evidence["status"] == "NEEDS_REVIEW"
    assert any(target["name"] in i for i in evidence["issues"])
    assert evidence["decisions_required"]
