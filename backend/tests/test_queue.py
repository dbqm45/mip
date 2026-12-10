API = "/api/v1"


def _queue(client, demo):
    return client.get(f"{API}/projects/{demo['project']['id']}/decision-queue").json()


def _decide(client, req_id, decision, **body):
    return client.post(f"{API}/requirements/{req_id}/decisions", json={"decision": decision, **body}, headers={"X-User": "expert"})


def test_queue_lists_what_needs_a_person_grouped_by_priority(client, demo):
    q = _queue(client, demo)
    assert q["analysis_id"] and q["total"] == len(q["items"]) > 0
    assert sum(q["counts"].values()) == q["total"]
    order = ["changed", "mapping", "approve", "accept", "blocked"]
    ranks = [order.index(i["kind"]) for i in q["items"]]
    assert ranks == sorted(ranks)  # groups come in priority order
    assert all(i["label"] and i["reason"] and i["feature"] for i in q["items"])
    assert q["commits"]["target"]


def test_deciding_removes_the_item_and_a_missing_feature_is_never_ready_to_accept(client, demo):
    q = _queue(client, demo)
    # order.cancel is used by no other test file, so the shared demo project stays undisturbed
    draft = next(i for i in q["items"] if i["kind"] == "approve" and i["feature_key"] == "order.cancel")
    assert _decide(client, draft["requirement_id"], "APPROVE_REQUIREMENT").status_code == 200
    after = _queue(client, demo)
    assert not any(i["kind"] == "approve" and i["requirement_id"] == draft["requirement_id"] for i in after["items"])
    # an approved requirement whose assessment is not equivalent is not offered for acceptance
    assert not any(i["kind"] == "accept" and i["outcome"] in ("NOT_EQUIVALENT", "PARTIAL", "UNDETERMINED") for i in after["items"])


def test_queue_is_empty_before_any_analysis(client):
    p = client.post(f"{API}/projects", json={"name": "Empty"}).json()
    q = client.get(f"{API}/projects/{p['id']}/decision-queue").json()
    assert q["total"] == 0 and q["analysis_id"] is None


def test_blocked_requirement_is_listed_as_waiting(client, demo):
    # order.cancel was approved by the previous test
    items = client.get(f"{API}/projects/{demo['project']['id']}/requirements?limit=500").json()["items"]
    target = {"requirement_id": next(r["id"] for r in items if r["feature"]["key"] == "order.cancel")}
    _decide(client, target["requirement_id"], "BLOCK", comment="Waiting for the security team", needs_input_from="Security")
    item = next(i for i in _queue(client, demo)["items"] if i["requirement_id"] == target["requirement_id"] and i["kind"] == "blocked")
    assert "Security" in item["reason"]
