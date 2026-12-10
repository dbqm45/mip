"""Who may decide what: a requirement, a departure from it and taking it away are for a domain expert."""

from dataclasses import replace

import pytest

from mip import auth
from tests.test_sign_in import ARN, ISSUER, fetched_keys, headers, make_token  # noqa: F401 - the key fixture is needed

API = "/api/v1"
EXPERT = {"groups": ["MIP Experts"]}
ORDINARY = {"groups": ["Everyone"]}


@pytest.fixture
def project(client):
    p = client.post(f"{API}/projects", json={"name": "roles"}).json()
    apps = {}
    for role, repo, path in (("SOURCE", "customer-service", "samples/app-b/customer-service"),
                             ("TARGET", "account-service", "samples/app-a/account-service")):
        app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": role, "role": role}).json()
        client.post(f"{API}/applications/{app['id']}/repositories", json={"name": repo, "provider_url": path, "kind": "BACKEND"})
        apps[role] = app
    run = client.post(f"{API}/projects/{p['id']}/analyses", json={
        "source_application_id": apps["SOURCE"]["id"], "target_application_id": apps["TARGET"]["id"], "mapping_provider": "demo"})
    assert run.status_code == 202
    yield p
    client.delete(f"{API}/projects/{p['id']}")


@pytest.fixture
def signed_in(monkeypatch, project):  # after the project: it is made without a sign-in, and deleted without one
    monkeypatch.setattr(auth, "settings", replace(auth.settings, auth_mode="alb-oidc", auth_alb_arn=ARN, auth_issuer=ISSUER,
                                                  auth_roles={"domain_expert": ["MIP Experts"]}))


def _mapping(client, project):
    return client.get(f"{API}/projects/{project['id']}/mappings?limit=1", headers=headers(make_token())).json()["items"][0]


def _requirement(client, project):
    return client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]


@pytest.mark.parametrize("decision", ["APPROVE_REQUIREMENT", "WITHDRAW_REQUIREMENT", "ACCEPT_DEVIATION", "RETIRE_BY_DESIGN",
                                      "MARK_OUT_OF_SCOPE", "MARK_IN_SCOPE", "SET_SUNSET_BLOCKER", "SET_OWNER"])
def test_a_requirement_decision_needs_the_role(client, signed_in, project, decision):
    req = _requirement(client, project)
    r = client.post(f"{API}/requirements/{req['id']}/decisions", headers=headers(make_token(ORDINARY)), json={"decision": decision})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "role_required"
    assert r.json()["error"]["details"]["role"] == "domain_expert"


def test_a_domain_expert_may_decide(client, signed_in, project):
    req = _requirement(client, project)
    r = client.post(f"{API}/requirements/{req['id']}/decisions", headers=headers(make_token(EXPERT)),
                    json={"decision": "APPROVE_REQUIREMENT"})
    assert r.status_code != 403, r.text  # whether the decision itself fits the state is another matter


def test_a_departure_on_a_mapping_needs_the_role_but_accepting_does_not(client, signed_in, project):
    m = _mapping(client, project)
    body = {"decision": "DIFFERENT_BY_DESIGN", "comment": "on purpose"}
    refused = client.post(f"{API}/mappings/{m['id']}/review", headers=headers(make_token(ORDINARY)), json=body)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    plain = client.post(f"{API}/mappings/{m['id']}/review", headers=headers(make_token(ORDINARY)),
                        json={"decision": "ACCEPT_MAPPING", "comment": "fine"})
    assert plain.status_code == 200, plain.text
    allowed = client.post(f"{API}/mappings/{m['id']}/review", headers=headers(make_token(EXPERT)), json=body)
    assert allowed.status_code == 200, allowed.text


def test_without_the_sign_in_nobody_is_asked_for_a_role(client, project):
    m = _mapping(client, project)
    r = client.post(f"{API}/mappings/{m['id']}/review", json={"decision": "DIFFERENT_BY_DESIGN", "comment": "development"})
    assert r.status_code == 200, r.text


def test_a_refused_decision_changes_nothing_and_is_in_the_history(client, signed_in, project):
    m = _mapping(client, project)
    before = client.get(f"{API}/mappings/{m['id']}", headers=headers(make_token())).json()
    client.post(f"{API}/mappings/{m['id']}/review", headers=headers(make_token(ORDINARY)),
                json={"decision": "DIFFERENT_BY_DESIGN", "comment": "x"})
    assert client.get(f"{API}/mappings/{m['id']}", headers=headers(make_token())).json()["review_status"] == before["review_status"]
    events = client.get(f"{API}/audit?failed=true", headers=headers(make_token(ORDINARY))).json()["items"]
    assert any(e["status"] == 403 and e["route"].endswith("/mappings/{mapping_id}/review") for e in events)
