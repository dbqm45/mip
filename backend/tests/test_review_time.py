"""How long a person looked at a mapping before deciding: measured by the interface, summed here."""

from tests.test_decision_carry import _mapping

API = "/api/v1"


def _decide(client, mapping_id, decision="ACCEPT_MAPPING", **extra):
    r = client.post(f"{API}/mappings/{mapping_id}/review", json={"decision": decision, **extra}, headers={"X-User": "expert"})
    assert r.status_code == 200, r.text
    return r.json()


def _time(client, pid):
    return client.get(f"{API}/projects/{pid}/review-time").json()


def test_a_decision_keeps_the_seconds_the_interface_measured(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    detail = _decide(client, m["id"], spent_seconds=42)
    assert detail["decisions"][0]["spent_seconds"] == 42


def test_the_summary_counts_only_what_was_measured(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    assert _time(client, pid)["decisions"] == 0 and _time(client, pid)["median_seconds"] is None
    a, b, c = _mapping(client, pid, "customer.details"), _mapping(client, pid, "customer.list"), _mapping(client, pid, "customer.update")
    _decide(client, a["id"], spent_seconds=10)
    _decide(client, b["id"], "REJECT_MAPPING", spent_seconds=50)
    _decide(client, c["id"])  # nothing measured: not counted
    s = _time(client, pid)
    assert (s["decisions"], s["total_seconds"], s["median_seconds"], s["slowest_seconds"]) == (2, 60, 30, 50)
    assert s["by_decision"]["ACCEPT_MAPPING"]["total_seconds"] == 10 and s["by_decision"]["REJECT_MAPPING"]["slowest_seconds"] == 50


def test_an_impossible_time_is_refused(client, fresh_demo):
    m = _mapping(client, fresh_demo["project"]["id"])
    for bad in (-1, 86401):
        r = client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "ACCEPT_MAPPING", "spent_seconds": bad}, headers={"X-User": "expert"})
        assert r.status_code == 422


def test_the_analysis_sending_a_decision_back_is_not_a_review(client, fresh_demo):
    from mip.db import SessionLocal
    from mip.models import Decision

    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"], spent_seconds=5)
    with SessionLocal() as db:
        db.add(Decision(project_id=pid, mapping_id=m["id"], source_feature_id=m["source_feature"]["id"], decision="NEEDS_REVIEW",
                        reviewer="analysis", created_by="analysis", spent_seconds=999))
        db.commit()
    assert _time(client, pid)["decisions"] == 1
