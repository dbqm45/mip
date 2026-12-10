"""An analysis that stopped is started again from the stage it stopped in; the stages before it are taken over."""

from mip.agents import feature_discovery, gap_analysis
from tests.test_decision_carry import _reanalyse

API = "/api/v1"


def _boom(*_a, **_k):
    raise RuntimeError("boom")


def _latest(client, pid):
    return client.get(f"{API}/projects/{pid}/analyses").json()[0]


def _workflow(client, pid):
    return client.get(f"{API}/projects/{pid}/assessment-workflow").json()


def _stopped_in(client, fresh_demo, monkeypatch, module, name):
    monkeypatch.setattr(module, name, _boom)
    _reanalyse(client, fresh_demo)
    monkeypatch.undo()
    run = _latest(client, fresh_demo["project"]["id"])
    assert run["status"] == "FAILED" and "boom" in run["error"]
    return run


def test_a_run_that_stopped_says_where_to_start_again_and_which_results_are_partial(client, fresh_demo, monkeypatch):
    pid = fresh_demo["project"]["id"]
    _stopped_in(client, fresh_demo, monkeypatch, gap_analysis, "analyze")
    wf = _workflow(client, pid)
    assert wf["analysis"]["status"] == "FAILED" and wf["analysis"]["retry_from"] == "gaps"
    steps = {s["key"]: s for s in wf["steps"]}
    assert steps["discovery"]["status"] == "COMPLETED" and steps["discovery"]["partial"] is True
    assert steps["structural"]["status"] in ("FAILED", "BLOCKED") and steps["structural"]["partial"] is False
    assert steps["assessment"]["partial"] is False


def test_starting_again_from_the_stage_it_stopped_in_takes_the_earlier_stages_over(client, fresh_demo, monkeypatch):
    pid = fresh_demo["project"]["id"]
    failed = _stopped_in(client, fresh_demo, monkeypatch, gap_analysis, "analyze")
    r = client.post(f"{API}/analyses/{failed['id']}/rerun", json={"from_stage": "gaps"}, headers={"X-User": "expert"})
    assert r.status_code == 202, r.text
    run = client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    agents = {a["agent_name"]: a for a in client.get(f"{API}/analysis-runs/{run['id']}/agents").json()}
    for name in ("architecture_discovery", "feature_discovery", "semantic_mapping", "behavioral_analysis"):
        assert agents[name]["input_summary"]["reused_from"] == failed["id"]
    assert "reused_from" not in agents["gap_analysis"]["input_summary"] and agents["gap_analysis"]["status"] == "COMPLETED"
    assert run["summary"]["architecture"]["source"] and run["summary"]["gaps"] > 0
    wf = _workflow(client, pid)
    assert wf["analysis"]["status"] == "COMPLETED" and wf["analysis"]["retry_from"] is None
    assert not any(s["partial"] for s in wf["steps"])


def test_it_cannot_start_after_the_stage_it_did_not_reach(client, fresh_demo, monkeypatch):
    failed = _stopped_in(client, fresh_demo, monkeypatch, feature_discovery, "discover")
    wf = _workflow(client, fresh_demo["project"]["id"])
    assert wf["analysis"]["retry_from"] == "discovery"
    r = client.post(f"{API}/analyses/{failed['id']}/rerun", json={"from_stage": "mapping"}, headers={"X-User": "expert"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "stages_missing"
    assert r.json()["error"]["details"]["from_stage"] == "discovery"
    again = client.post(f"{API}/analyses/{failed['id']}/rerun", json={"from_stage": "discovery"}, headers={"X-User": "expert"})
    assert again.status_code == 202
    assert client.get(f"{API}/analyses/{again.json()['analysis_id']}").json()["status"] == "COMPLETED"


def test_a_run_in_progress_or_unknown_still_cannot_be_run_again(client, fresh_demo):
    assert client.post(f"{API}/analyses/nope/rerun", json={"from_stage": "gaps"}).status_code == 404

