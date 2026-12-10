"""Feature readiness (verdict), scope and sunset blocker: derived from facts, changed only by recorded decisions."""

import pytest

from mip.models import MigrationRequirement
from mip.services.verdict import is_classified, is_live, verdict_for

API = "/api/v1"


def _req(**kw):
    base = dict(lifecycle_state="APPROVED", scope="IN_SCOPE", transformation_type="REIMPLEMENTATION", blocker=None,
                needs_input_from=None, scope_reason=None, sunset_blocker="UNKNOWN")
    return MigrationRequirement(**{**base, **kw})


# --------------------------------------------------------------------------- the rules, without a database

@pytest.mark.parametrize("kw, outcome, expected", [
    ({"scope": "OUT_OF_SCOPE", "scope_reason": "Hosts depend on Driivz"}, "EQUIVALENT", "OUT_OF_SCOPE"),
    ({"lifecycle_state": "WITHDRAWN"}, "EQUIVALENT", "OUT_OF_SCOPE"),
    ({"blocker": "No owner for the view"}, "EQUIVALENT", "BLOCKED"),
    ({"needs_input_from": "Homekeepers"}, "EQUIVALENT", "NEEDS_WORK"),
    ({"lifecycle_state": "NEEDS_REVIEW"}, "EQUIVALENT", "NEEDS_WORK"),
    ({"lifecycle_state": "DRAFT"}, "EQUIVALENT", "NEEDS_WORK"),       # nobody approved the requirement yet
    ({}, "EQUIVALENT", "READY"),
    ({}, "EQUIVALENT_WITH_APPROVED_DEVIATIONS", "READY"),
    ({"lifecycle_state": "SATISFIED"}, "EQUIVALENT", "READY"),
    ({"transformation_type": "RETIRED_BY_DESIGN", "lifecycle_state": "SATISFIED"}, "EQUIVALENT_WITH_APPROVED_DEVIATIONS", "READY"),
    ({}, "PARTIAL", "NEEDS_WORK"),
    ({}, "NOT_EQUIVALENT", "NEEDS_WORK"),
    ({}, "UNDETERMINED", "UNKNOWN"),
    ({}, None, "UNKNOWN"),
])
def test_verdict_rules(kw, outcome, expected):
    verdict, why = verdict_for(_req(**kw), outcome)
    assert verdict == expected
    assert why and why.endswith(".")  # one plain sentence, always


def test_not_knowing_is_never_ready():
    for outcome in (None, "UNDETERMINED", "SOMETHING_NEW"):
        assert verdict_for(_req(), outcome)[0] != "READY"


def test_strongest_fact_wins():
    both = _req(scope="OUT_OF_SCOPE", scope_reason="Not ours", blocker="Stuck", needs_input_from="X")
    assert verdict_for(both, "PARTIAL")[0] == "OUT_OF_SCOPE"
    blocked = _req(blocker="Stuck", needs_input_from="Worktrix")
    verdict, why = verdict_for(blocked, "EQUIVALENT")
    assert verdict == "BLOCKED" and "Worktrix" in why and "Stuck" in why


def test_the_reason_names_who_is_awaited():
    assert "Homekeepers" in verdict_for(_req(needs_input_from="Homekeepers"), "PARTIAL")[1]


def test_classified_needs_a_verdict_and_a_sunset_blocker_answer():
    assert not is_classified(_req(), "READY")                                  # sunset blocker unanswered
    assert not is_classified(_req(sunset_blocker="NO"), "UNKNOWN")             # nothing is known
    assert is_classified(_req(sunset_blocker="NO"), "READY")
    assert is_classified(_req(sunset_blocker="YES"), "BLOCKED")
    assert is_live(_req()) and not is_live(_req(scope="OUT_OF_SCOPE")) and not is_live(_req(lifecycle_state="CLOSED"))


# --------------------------------------------------------------------------- through the API


def _requirements(client, project_id):
    items = client.get(f"{API}/projects/{project_id}/requirements?limit=500").json()["items"]
    return {r["feature"]["key"]: r for r in items}


def _decide(client, req_id, decision, **body):
    return client.post(f"{API}/requirements/{req_id}/decisions", json={"decision": decision, **body}, headers={"X-User": "expert"})


def _readiness(client, pid):
    return {c["key"]: c for c in client.get(f"{API}/projects/{pid}/replacement-readiness").json()["criteria"]}


def test_a_requirement_carries_its_verdict_and_the_reason(client, fresh_demo):
    req = _requirements(client, fresh_demo["project"]["id"])["customer.export"]
    assert req["scope"] == "IN_SCOPE" and req["sunset_blocker"] == "UNKNOWN"
    assert req["verdict"] == "NEEDS_WORK" and req["verdict_reason"]  # the target has no equivalent for it yet


def test_leaving_a_feature_out_needs_a_reason_and_is_reversible(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _requirements(client, pid)["customer.export"]
    assert _decide(client, req["id"], "MARK_OUT_OF_SCOPE").status_code == 422               # a reason is required
    r = _decide(client, req["id"], "MARK_OUT_OF_SCOPE", comment="Customers are not owned by this team")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scope"] == "OUT_OF_SCOPE" and body["verdict"] == "OUT_OF_SCOPE"
    assert "not owned by this team" in body["verdict_reason"]
    assert body["decisions"][0]["decision"] == "MARK_OUT_OF_SCOPE" and body["decisions"][0]["reviewer"] == "expert"
    assert _decide(client, req["id"], "MARK_OUT_OF_SCOPE", comment="Again").status_code == 409

    back = _decide(client, req["id"], "MARK_IN_SCOPE").json()
    assert back["scope"] == "IN_SCOPE" and back["scope_reason"] is None and back["verdict"] == "NEEDS_WORK"
    assert [d["decision"] for d in back["decisions"][:2]] == ["MARK_IN_SCOPE", "MARK_OUT_OF_SCOPE"]  # nothing was overwritten
    assert _decide(client, req["id"], "MARK_IN_SCOPE").status_code == 409


def test_a_feature_out_of_scope_is_not_counted_in_readiness(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = _readiness(client, pid)["requirements_decided"]["detail"]
    req = _requirements(client, pid)["customer.export"]
    _decide(client, req["id"], "MARK_OUT_OF_SCOPE", comment="Not ours")
    after = _readiness(client, pid)["requirements_decided"]["detail"]
    assert after != before  # one fewer in the denominator


def test_the_sunset_blocker_is_an_answer_with_its_criterion(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _requirements(client, pid)["customer.export"]
    assert _decide(client, req["id"], "SET_SUNSET_BLOCKER").status_code == 422                        # an answer is required
    assert _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="YES").status_code == 422  # and what it rests on
    r = _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="YES", comment="Finance exports this every month")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sunset_blocker"] == "YES" and body["sunset_blocker_reason"] == "Finance exports this every month"
    assert body["decisions"][0]["value"] == "YES"
    # saying "I do not know" again needs no criterion
    assert _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="UNKNOWN").json()["sunset_blocker"] == "UNKNOWN"


def test_a_sunset_blocker_stops_the_switch_off_until_it_is_accepted(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    assert _readiness(client, pid)["blockers"]["status"] == "MET"
    req = _requirements(client, pid)["customer.export"]
    r = _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="YES", comment="Finance exports this every month")
    assert r.status_code == 200, r.text
    blockers = _readiness(client, pid)["blockers"]
    assert blockers["status"] == "NOT_MET" and any(i.endswith("sunset blocker") for i in blockers["items"])
    # leaving it out of scope takes it out of the count
    _decide(client, req["id"], "MARK_OUT_OF_SCOPE", comment="Replaced by a report")
    assert _readiness(client, pid)["blockers"]["status"] == "MET"


def test_the_inventory_is_classified_only_when_every_feature_in_scope_is_answered(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    first = _readiness(client, pid)["inventory_classified"]
    assert first["status"] == "UNKNOWN" and first["detail"].startswith("0 of ")  # silence is never "classified"
    req = _requirements(client, pid)["customer.export"]
    r = _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="NO", comment="Nobody uses it any more")
    assert r.status_code == 200 and r.json()["sunset_blocker"] == "NO", r.text
    # It needs work, so it also needs a named owner before it counts as classified.
    still = _readiness(client, pid)["inventory_classified"]
    assert still["detail"].startswith("0 of ") and still["status"] == "UNKNOWN"
    r = _decide(client, req["id"], "SET_OWNER", owner_team="Sparks", owner_certainty="PROBABLE")
    assert r.status_code == 200, r.text
    second = _readiness(client, pid)["inventory_classified"]
    assert second["detail"].startswith("1 of ") and second["status"] == "UNKNOWN"


def test_retiring_on_purpose_reads_as_ready(client, fresh_demo):
    req = _requirements(client, fresh_demo["project"]["id"])["customer.history"]
    r = _decide(client, req["id"], "RETIRE_BY_DESIGN", comment="Replaced by the audit log", impact="Support uses the audit log")
    assert r.json()["verdict"] == "READY"


def test_a_manual_feature_can_say_what_it_is(client, fresh_demo):
    r = client.post(f"{API}/applications/{fresh_demo['source']['id']}/features",
                    json={"key": "admin.pools.list", "name": "Pool list", "kind": "VIEW"})
    assert r.status_code in (200, 201), r.text
    assert r.json()["kind"] == "VIEW"
    other = client.post(f"{API}/applications/{fresh_demo['source']['id']}/features", json={"key": "admin.pools.edit", "name": "Edit a pool"}).json()
    assert other["kind"] == "OTHER"
