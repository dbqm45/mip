"""Closing a migration: the raw fragments of code go, what was decided stays, and nothing new is scanned."""

from mip.db import SessionLocal
from mip.models import Evidence, Feature, Gap
from tests.test_decision_carry import _decide, _mapping
from tests.test_roles import EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in  # noqa: F401 - fixtures

API = "/api/v1"


def _close(client, pid, name, **extra):
    return client.post(f"{API}/projects/{pid}/closure", json={"confirm": name, **extra}, headers={"X-User": "expert"})


def _fragments(pid):
    """How many raw fragments of code the project still keeps."""
    from mip.models import Application

    with SessionLocal() as db:
        feats = [f for f in db.query(Feature).join(Application).filter(Application.project_id == pid)]
        snippets = sum(1 for f in feats for k in ("api_endpoints", "data_entities") for e in (f.components or {}).get(k, []) if e.get("snippet"))
        excerpts = db.query(Evidence).filter(Evidence.feature_id.in_([f.id for f in feats]), Evidence.excerpt.is_not(None)).count()
        gap_excerpts = sum(1 for g in db.query(Gap).filter(Gap.project_id == pid) for r in g.evidence_refs or [] if r.get("excerpt"))
    return snippets, excerpts, gap_excerpts


def test_an_open_project_says_so(client, fresh_demo):
    assert client.get(f"{API}/projects/{fresh_demo['project']['id']}/closure").json() == {"closed": False}


def test_the_name_of_the_project_is_asked_for_and_nothing_goes_without_it(client, fresh_demo):
    p = fresh_demo["project"]
    before = _fragments(p["id"])
    assert any(before)
    r = _close(client, p["id"], "not the name")
    assert r.status_code == 422 and r.json()["error"]["code"] == "confirmation_mismatch"
    assert _fragments(p["id"]) == before and client.get(f"{API}/projects/{p['id']}/closure").json()["closed"] is False


def test_closing_removes_the_fragments_of_code_and_keeps_what_was_decided(client, fresh_demo):
    p = fresh_demo["project"]
    m = _mapping(client, p["id"])
    _decide(client, m["id"])
    gaps = client.get(f"{API}/projects/{p['id']}/gaps?limit=500").json()["total"]
    mappings = client.get(f"{API}/projects/{p['id']}/mappings?limit=500").json()["total"]

    r = _close(client, p["id"], p["name"], reason="B was switched off on 2026-12-01")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["closed"] is True and body["by"] == "expert" and body["reason"] == "B was switched off on 2026-12-01"
    assert body["removed"]["feature_snippets"] > 0 and body["removed"]["evidence_excerpts"] > 0
    assert _fragments(p["id"]) == (0, 0, 0)

    assert client.get(f"{API}/projects/{p['id']}/gaps?limit=500").json()["total"] == gaps
    assert client.get(f"{API}/projects/{p['id']}/mappings?limit=500").json()["total"] == mappings
    kept = client.get(f"{API}/mappings/{m['id']}").json()
    assert kept["review_status"] == "ACCEPTED" and kept["decisions"][0]["reviewer"] == "expert"
    assert client.get(f"{API}/projects/{p['id']}/closure").json()["closed"] is True


def test_a_closed_project_takes_no_scan_and_no_analysis_and_is_not_closed_twice(client, fresh_demo):
    p = fresh_demo["project"]
    assert _close(client, p["id"], p["name"]).status_code == 200
    assert _close(client, p["id"], p["name"]).json()["error"]["code"] == "already_closed"
    r = client.post(f"{API}/projects/{p['id']}/analyses", json={
        "source_application_id": fresh_demo["source"]["id"], "target_application_id": fresh_demo["target"]["id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "migration_closed"
    repo = client.get(f"{API}/applications/{fresh_demo['source']['id']}/repositories").json()[0]
    assert client.post(f"{API}/repositories/{repo['id']}/scans", json={}).json()["error"]["code"] == "migration_closed"
    run = client.get(f"{API}/projects/{p['id']}/analyses").json()[0]
    assert client.post(f"{API}/analyses/{run['id']}/rerun", json={"from_stage": "gaps"}).json()["error"]["code"] == "migration_closed"


def test_writing_the_configuration_over_a_closed_project_does_not_open_it(client, fresh_demo):
    p = fresh_demo["project"]
    assert _close(client, p["id"], p["name"]).status_code == 200
    assert client.patch(f"{API}/projects/{p['id']}", json={"config": {}}).status_code == 200
    assert client.get(f"{API}/projects/{p['id']}/closure").json()["closed"] is True


def test_closing_is_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    refused = client.post(f"{API}/projects/{project['id']}/closure", json={"confirm": project["name"]}, headers=ordinary)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.get(f"{API}/projects/{project['id']}/closure", headers=ordinary).json()["closed"] is False
    assert client.post(f"{API}/projects/{project['id']}/closure", json={"confirm": project["name"]}, headers=expert).status_code == 200


