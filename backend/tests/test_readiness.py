API = "/api/v1"
ATTESTED = ["business_rules", "risks_dependencies", "data_migration", "operational", "business_signoff", "technical_signoff"]


def _get(client, pid):
    return client.get(f"{API}/projects/{pid}/replacement-readiness").json()


def _attest(client, pid, criterion, status="MET", comment="Checked with the business owner", user="expert", **kw):
    return client.post(f"{API}/projects/{pid}/replacement-readiness/attestations",
                       json={"criterion": criterion, "status": status, "comment": comment, **kw}, headers={"X-User": user})


def test_nothing_is_ready_without_an_analysis(client):
    p = client.post(f"{API}/projects", json={"name": "No analysis"}).json()
    r = _get(client, p["id"])
    assert r["verdict"] == "UNDETERMINED" and r["analysis"] is None
    assert {c["status"] for c in r["criteria"]} == {"UNKNOWN"}  # silence is never "met"
    assert _attest(client, p["id"], "operational").status_code == 409


def test_full_mapping_is_not_readiness(client, demo):
    r = _get(client, demo["project"]["id"])
    assert [c["key"] for c in r["criteria"]][:5] == [
        "requirements_decided", "functional_equivalence", "open_gaps", "tests_and_evidence", "blockers"]
    assert len(r["criteria"]) == 12
    assert r["criteria"][5]["key"] == "inventory_classified"
    by = {c["key"]: c for c in r["criteria"]}
    assert r["verdict"] == "NOT_READY"
    assert by["requirements_decided"]["status"] == "NOT_MET" and by["requirements_decided"]["items"]
    assert all(by[k]["status"] == "UNKNOWN" and by[k]["kind"] == "attested" for k in ATTESTED)  # nobody has said anything yet


def test_attestation_rules(client, demo):
    pid = demo["project"]["id"]
    assert _attest(client, pid, "business_rules", comment="   ").status_code == 422          # needs a reason
    assert _attest(client, pid, "open_gaps").status_code == 422                               # derived from data
    assert _attest(client, pid, "business_rules", status="MAYBE").status_code == 422
    refused = _attest(client, pid, "business_signoff")                                        # something is still not met
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "criteria_not_met"
    assert _attest(client, pid, "technical_signoff", status="NOT_MET", comment="Not yet").status_code == 200  # saying no is always allowed


def test_attestations_are_appended_and_the_latest_counts(client, demo):
    pid = demo["project"]["id"]
    assert _attest(client, pid, "data_migration", comment="Reconciled on 2026-12-01").status_code == 200
    by = {c["key"]: c for c in _get(client, pid)["criteria"]}
    assert by["data_migration"]["status"] == "MET" and by["data_migration"]["attestation"]["by"] == "expert"
    assert _attest(client, pid, "data_migration", status="NOT_MET", comment="Orders table differs").status_code == 200
    assert {c["key"]: c for c in _get(client, pid)["criteria"]}["data_migration"]["status"] == "NOT_MET"
    history = [h for h in client.get(f"{API}/projects/{pid}/replacement-readiness/attestations").json() if h["criterion"] == "data_migration"]
    assert [h["status"] for h in history] == ["NOT_MET", "MET"]  # nothing was overwritten


def test_an_attestation_on_other_commits_is_stale(client, demo):
    from mip.db import SessionLocal
    from mip.models import ReadinessAttestation

    pid = demo["project"]["id"]
    with SessionLocal() as db:
        db.add(ReadinessAttestation(project_id=pid, criterion="operational", status="MET", comment="Old runbook", attested_by="expert",
                                    source_commits=["old"], target_commits=["old"]))
        db.commit()
    c = {c["key"]: c for c in _get(client, pid)["criteria"]}["operational"]
    assert c["status"] == "UNKNOWN" and c["attestation"]["stale"] is True and "Stale" in c["detail"]


def test_ready_only_when_every_criterion_is_met(client, demo, monkeypatch):
    from mip.services import readiness

    pid = demo["project"]["id"]
    monkeypatch.setattr(readiness, "_derived", lambda db, p, run: {k: (readiness.MET, "ok", []) for k in readiness.DERIVED})
    for key in ATTESTED[:-1]:
        assert _attest(client, pid, key).status_code == 200
        assert _get(client, pid)["verdict"] != "READY"  # technical sign-off is still missing or negative
    assert _attest(client, pid, "technical_signoff").status_code == 200
    r = _get(client, pid)
    assert r["verdict"] == "READY" and r["counts"] == {"MET": 12, "NOT_MET": 0, "UNKNOWN": 0}
