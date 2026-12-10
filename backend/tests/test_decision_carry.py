"""A decision on a mapping is carried over to the next analysis only while it still holds: what it was taken on is kept."""

import pytest

from mip.db import SessionLocal
from mip.models import Decision

API = "/api/v1"


def _mapping(client, pid, key="customer.details"):
    items = client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
    return next(m for m in items if m["source_feature"]["key"] == key)


def _decide(client, mapping_id, decision="ACCEPT_MAPPING", comment=None):
    r = client.post(f"{API}/mappings/{mapping_id}/review", json={"decision": decision, "comment": comment}, headers={"X-User": "expert"})
    assert r.status_code == 200, r.text
    return r.json()


def _reanalyse(client, demo):
    r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json={
        "source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"]})
    assert r.status_code == 202, r.text


def _tamper(source_feature_id, targets):
    """Make a decision look as if it had been taken on other targets than the ones the analysis maps now."""
    with SessionLocal() as db:
        for d in db.query(Decision).filter(Decision.source_feature_id == source_feature_id, Decision.requirement_id.is_(None)):
            d.decided_targets = targets
        db.commit()


def _decisions(client, mapping_id):
    return client.get(f"{API}/mappings/{mapping_id}").json()["decisions"]


def test_a_decision_remembers_the_targets_it_was_taken_on(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    targets = sorted(c["feature"]["key"] for c in m["candidates"])
    assert targets  # this feature has an equivalent in A
    _decide(client, m["id"])
    assert _decisions(client, m["id"])[0]["decided_targets"] == targets


def test_a_decision_that_still_holds_is_carried_over(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"])
    _reanalyse(client, fresh_demo)
    after = _mapping(client, pid)
    assert after["id"] != m["id"] and after["review_status"] == "ACCEPTED"  # a new analysis, the same decision
    assert not [d for d in _decisions(client, after["id"]) if d["reviewer"] == "analysis"]


@pytest.mark.parametrize("decision, comment", [("ACCEPT_MAPPING", None), ("REJECT_MAPPING", None), ("DIFFERENT_BY_DESIGN", "Agreed with the owner")])
def test_a_decision_taken_on_other_targets_goes_back_to_review(client, fresh_demo, decision, comment):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"], decision, comment)
    _tamper(m["source_feature"]["id"], ["profile.old-target"])  # it was decided on something that the analysis no longer maps it to
    _reanalyse(client, fresh_demo)

    after = _mapping(client, pid)
    assert after["review_status"] == "NEEDS_REVIEW" and after["review_required"] is True
    sent = next(d for d in _decisions(client, after["id"]) if d["reviewer"] == "analysis")
    assert sent["decision"] == "NEEDS_REVIEW"
    assert "Changed since you decided: you decided on profile.old-target; the analysis now maps it to" in sent["comment"]
    assert "account.details" in sent["comment"]

    queue = client.get(f"{API}/projects/{pid}/decision-queue").json()
    item = next(i for i in queue["items"] if i["feature_key"] == "customer.details" and i["kind"] == "changed" and i["mapping_id"] == after["id"])
    assert item["reason"] == sent["comment"] and item["label"] == "Changed since you decided"
    assert queue["counts"]["changed"] >= 1


def test_deciding_again_holds_until_the_targets_change_again(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"])
    _tamper(m["source_feature"]["id"], ["profile.old-target"])
    _reanalyse(client, fresh_demo)
    back = _mapping(client, pid)
    assert back["review_status"] == "NEEDS_REVIEW"

    _decide(client, back["id"])                                    # a person looks at the new target and accepts it
    assert _decisions(client, back["id"])[0]["decided_targets"] == sorted(c["feature"]["key"] for c in back["candidates"])
    _reanalyse(client, fresh_demo)
    assert _mapping(client, pid)["review_status"] == "ACCEPTED"     # nothing changed this time: it stays decided
    queue = client.get(f"{API}/projects/{pid}/decision-queue").json()
    assert not [i for i in queue["items"] if i["feature_key"] == "customer.details" and i["kind"] == "changed" and i["mapping_id"]]


def test_a_decision_taken_before_the_targets_were_kept_is_carried_as_before(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"])
    _tamper(m["source_feature"]["id"], None)                         # an old decision: nothing to compare with
    _reanalyse(client, fresh_demo)
    assert _mapping(client, pid)["review_status"] == "ACCEPTED"


def test_a_mapping_nobody_decided_is_left_alone(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = _mapping(client, pid, "customer.list")
    _reanalyse(client, fresh_demo)
    after = _mapping(client, pid, "customer.list")
    assert after["review_status"] == before["review_status"]
    assert not [d for d in _decisions(client, after["id"]) if d["reviewer"] == "analysis"]


def test_a_decision_on_a_feature_the_analysis_no_longer_maps_is_listed(client, fresh_demo):
    from mip.models import FeatureMapping

    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    _decide(client, m["id"])
    with SessionLocal() as db:                                       # the latest analysis has nothing for this feature any more
        db.delete(db.get(FeatureMapping, m["id"]))
        db.commit()
    queue = client.get(f"{API}/projects/{pid}/decision-queue").json()
    item = next(i for i in queue["items"] if i["feature_key"] == "customer.details" and i["kind"] == "gone")
    assert item["label"] == "No longer matching" and item["mapping_id"] is None
    assert "accept" in item["reason"] and queue["counts"]["gone"] == 1


def test_a_task_keeps_the_ticket_it_was_put_under_through_a_new_analysis(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    recs = client.get(f"{API}/projects/{pid}/recommendations?limit=500").json()["items"]
    rec = recs[0]
    r = client.patch(f"{API}/recommendations/{rec['id']}", json={"ticket": "  EBO-123 "}, headers={"X-User": "expert"})
    assert r.status_code == 200 and r.json()["ticket"] == "EBO-123"
    _reanalyse(client, fresh_demo)
    after = client.get(f"{API}/projects/{pid}/recommendations?limit=500").json()["items"]
    same = next(x for x in after if x["title"] == rec["title"] and x["feature"]["key"] == rec["feature"]["key"])
    assert same["ticket"] == "EBO-123"
    assert client.patch(f"{API}/recommendations/{same['id']}", json={"ticket": ""}, headers={"X-User": "expert"}).json()["ticket"] is None
