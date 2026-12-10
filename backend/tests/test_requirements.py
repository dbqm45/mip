import sys

API = "/api/v1"
PY = sys.executable.replace("\\", "/")
PASS_CMD = f"\"{PY}\" -c \"raise SystemExit(0)\""
FAIL_CMD = f"\"{PY}\" -c \"raise SystemExit(1)\""


def _requirements(client, project_id):
    items = client.get(f"{API}/projects/{project_id}/requirements?limit=500").json()["items"]
    return {r["feature"]["key"]: r for r in items}


def _decide(client, req_id, decision, **body):
    return client.post(f"{API}/requirements/{req_id}/decisions", json={"decision": decision, **body},
                       headers={"X-User": "expert"})


def test_every_source_feature_gets_a_draft_requirement(client, demo):
    pid = demo["project"]["id"]
    reqs = _requirements(client, pid)
    sources = client.get(f"{API}/applications/{demo['source']['id']}/features?limit=500").json()["items"]
    assert {f["key"] for f in sources} <= set(reqs)
    export = reqs["customer.export"]
    assert export["lifecycle_state"] == "DRAFT" and export["migration_status"] == "IDENTIFIED"
    assert export["transformation_proposed"] is True
    assert export["outcome"] == "NOT_EQUIVALENT"  # no equivalent in the target
    assert export["capability"]  # the capability string became a business capability
    # the mapping list carries the requirement summary, so the comparison view needs no extra call
    m = next(m for m in client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
             if m["source_feature"]["key"] == "customer.export")
    assert m["requirement"]["id"] == export["id"]


def test_approve_and_refuse_to_accept_a_missing_feature(client, demo):
    req = _requirements(client, demo["project"]["id"])["customer.export"]
    r = _decide(client, req["id"], "ACCEPT_ASSESSMENT")  # not approved yet
    assert r.status_code == 409
    r = _decide(client, req["id"], "APPROVE_REQUIREMENT", transformation_type="REIMPLEMENTATION",
                acceptance_criteria=["Export returns the same columns as in B"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lifecycle_state"] == "APPROVED" and body["migration_status"] == "REQUIRED"
    assert body["transformation_proposed"] is False and body["approved_by"] == "expert"
    assert body["approved_role"] == "DOMAIN_EXPERT"
    assert body["decisions"][0]["decision"] == "APPROVE_REQUIREMENT"
    # NOT_EQUIVALENT can never be accepted as equivalent
    r = _decide(client, req["id"], "ACCEPT_ASSESSMENT")
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_acceptable"


def test_verified_only_from_a_passing_test_and_acceptance_is_human(client, demo):
    pid = demo["project"]["id"]
    m = next(m for m in client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
             if m["source_feature"]["key"] == "customer.details")
    client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "ACCEPT_MAPPING"})
    req = _requirements(client, pid)["customer.details"]
    _decide(client, req["id"], "APPROVE_REQUIREMENT")
    target = next(f for f in client.get(f"{API}/applications/{demo['target']['id']}/features?limit=500").json()["items"]
                  if f["key"] == "account.details")
    repo = demo["repos"]["account-service"]["id"]

    client.post(f"{API}/features/{target['id']}/verification-runs", json={"repository_id": repo, "command": FAIL_CMD})
    assert client.get(f"{API}/requirements/{req['id']}").json()["migration_status"] != "VERIFIED"

    client.post(f"{API}/features/{target['id']}/verification-runs", json={"repository_id": repo, "command": PASS_CMD})
    after = client.get(f"{API}/requirements/{req['id']}").json()
    assert after["migration_status"] == "VERIFIED"
    assert after["lifecycle_state"] == "APPROVED"  # a passing test does not accept anything by itself
    if after["outcome"] == "EQUIVALENT":
        done = _decide(client, req["id"], "ACCEPT_ASSESSMENT").json()
        assert done["lifecycle_state"] == "SATISFIED" and done["migration_status"] == "ACCEPTED"
        assert _decide(client, req["id"], "REOPEN").json()["lifecycle_state"] == "APPROVED"
    else:  # gaps are open: the difference can be accepted explicitly, never silently
        assert after["outcome"] == "PARTIAL"
        assert _decide(client, req["id"], "ACCEPT_DEVIATION").status_code == 422  # needs a justification
        r = _decide(client, req["id"], "ACCEPT_DEVIATION", comment="Product owner agreed", category="FRONTEND")
        assert r.json()["outcome"] == "EQUIVALENT_WITH_APPROVED_DEVIATIONS"
        assert len(r.json()["assessments"]) >= 2  # history is kept, not overwritten


def test_retire_by_design_needs_reason_impact_and_a_person(client, demo):
    req = _requirements(client, demo["project"]["id"])["customer.history"]
    assert _decide(client, req["id"], "RETIRE_BY_DESIGN").status_code == 422
    assert _decide(client, req["id"], "RETIRE_BY_DESIGN", comment="Replaced by the audit log").status_code == 422
    r = _decide(client, req["id"], "RETIRE_BY_DESIGN", comment="Replaced by the audit log", impact="Support uses the audit log")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["transformation_type"] == "RETIRED_BY_DESIGN" and body["migration_status"] == "ACCEPTED"
    assert body["retirement"]["decided_by"] == "expert"
    # approving cannot be used as a back door to retire a feature
    other = _requirements(client, demo["project"]["id"])["customer.delete"]
    assert _decide(client, other["id"], "APPROVE_REQUIREMENT", transformation_type="RETIRED_BY_DESIGN").status_code == 422
    # reopening brings back a normal proposal
    back = _decide(client, req["id"], "REOPEN").json()
    assert back["transformation_type"] != "RETIRED_BY_DESIGN" and back["retirement"] is None
    assert back["lifecycle_state"] in ("DRAFT", "APPROVED")


def test_withdraw_block_and_unblock(client, demo):
    pid = demo["project"]["id"]
    req = _requirements(client, pid)["customer.delete"]
    assert _decide(client, req["id"], "WITHDRAW_REQUIREMENT").status_code == 422
    assert _decide(client, req["id"], "BLOCK", comment="waiting for an answer").status_code == 409  # still a draft
    _decide(client, req["id"], "APPROVE_REQUIREMENT")
    blocked = _decide(client, req["id"], "BLOCK", comment="Waiting for the security team", needs_input_from="Security").json()
    assert blocked["migration_status"] == "BLOCKED" and blocked["needs_input_from"] == "Security"
    assert _decide(client, req["id"], "UNBLOCK").json()["migration_status"] != "BLOCKED"
    gone = _decide(client, req["id"], "WITHDRAW_REQUIREMENT", comment="Out of scope for the migration").json()
    assert gone["lifecycle_state"] == "WITHDRAWN"


def test_reanalysis_keeps_requirements_and_decisions(client, demo):
    pid = demo["project"]["id"]
    before = _requirements(client, pid)
    r = client.post(f"{API}/projects/{pid}/analyses",
                    json={"source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"]})
    assert client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()["status"] == "COMPLETED"
    after = _requirements(client, pid)
    assert {k: v["id"] for k, v in before.items()} == {k: v["id"] for k, v in after.items()}
    assert after["customer.export"]["lifecycle_state"] == "APPROVED"
    assert after["customer.delete"]["lifecycle_state"] == "WITHDRAWN"
    detail = client.get(f"{API}/requirements/{after['customer.export']['id']}").json()
    assert detail["assessments"][0]["superseded_by"] is None  # exactly one current assessment
    assert all(a["superseded_by"] for a in detail["assessments"][1:])
    # decisions on requirements do not appear as mapping decisions
    mapping = client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
    export = next(m for m in mapping if m["source_feature"]["key"] == "customer.export")
    assert all(d["decision"] in ("ACCEPT_MAPPING", "REJECT_MAPPING", "DIFFERENT_BY_DESIGN", "NEEDS_REVIEW")
               for d in client.get(f"{API}/mappings/{export['id']}").json()["decisions"])


def test_accepted_requirement_returns_to_review_when_the_assessment_changes():
    from mip.models import MigrationRequirement
    from mip.services import requirements as svc

    req = MigrationRequirement(lifecycle_state="SATISFIED", accepted_outcome="EQUIVALENT", transformation_type="DIRECT_REPLACEMENT")
    svc._refresh(req, "PARTIAL", "IMPLEMENTED")
    assert req.lifecycle_state == "NEEDS_REVIEW" and req.accepted_outcome is None
    assert req.migration_status == "IMPLEMENTED"
    same = MigrationRequirement(lifecycle_state="SATISFIED", accepted_outcome="EQUIVALENT", transformation_type="DIRECT_REPLACEMENT")
    svc._refresh(same, "EQUIVALENT", "FUNCTIONALLY_VERIFIED")
    assert same.lifecycle_state == "SATISFIED" and same.migration_status == "ACCEPTED"


def test_accepting_a_deviation_is_explicit_and_keeps_history(client, demo):
    pid = demo["project"]["id"]
    m = next(m for m in client.get(f"{API}/projects/{pid}/mappings?limit=500").json()["items"]
             if m["source_feature"]["key"] == "customer.addresses")
    client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "ACCEPT_MAPPING"})
    req = _requirements(client, pid)["customer.addresses"]
    assert req["outcome"] == "PARTIAL" and req["migration_status"] == "IDENTIFIED"  # nothing approved yet
    _decide(client, req["id"], "APPROVE_REQUIREMENT")
    assert _decide(client, req["id"], "ACCEPT_DEVIATION").status_code == 422
    r = _decide(client, req["id"], "ACCEPT_DEVIATION", comment="Address history is not needed in A", category="FRONTEND")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outcome"] == "EQUIVALENT_WITH_APPROVED_DEVIATIONS" and body["lifecycle_state"] == "APPROVED"
    assert [a["outcome"] for a in body["assessments"][:2]] == ["EQUIVALENT_WITH_APPROVED_DEVIATIONS", "PARTIAL"]
    assert body["assessments"][1]["superseded_by"] == body["assessments"][0]["id"]
    done = _decide(client, req["id"], "ACCEPT_ASSESSMENT").json()
    assert done["lifecycle_state"] == "SATISFIED" and done["migration_status"] == "ACCEPTED"
