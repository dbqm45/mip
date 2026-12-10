"""Who changed what: a line of the audit log for every request that changes something."""

import logging
from dataclasses import replace

import pytest

from mip import auth
from tests.test_sign_in import ARN, ISSUER, headers, make_token  # noqa: F401 - the fixtures of the sign-in tests
from tests.test_sign_in import fetched_keys  # noqa: F401

API = "/api/v1"


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(auth, "settings", replace(auth.settings, auth_mode="alb-oidc", auth_alb_arn=ARN, auth_issuer=ISSUER))


def _audit(caplog):
    return [r for r in caplog.records if r.name == "mip.audit"]


def test_a_change_is_logged_with_who_made_it(client, signed_in, caplog):
    with caplog.at_level(logging.INFO, logger="mip.audit"):
        r = client.post(f"{API}/projects", json={"name": "audited"}, headers=headers(make_token()))
    assert r.status_code == 201
    (line,) = _audit(caplog)
    assert (line.user, line.method, line.route, line.status, line.signed_in) == (
        "alice@circlek.com", "POST", f"{API}/projects", 201, True)
    client.delete(f"{API}/projects/{r.json()['id']}", headers=headers(make_token()))


def test_a_read_is_not_audited(client, signed_in, caplog):
    with caplog.at_level(logging.INFO, logger="mip.audit"):
        client.get(f"{API}/projects", headers=headers(make_token()))
    assert _audit(caplog) == []


def test_the_route_is_the_template_not_the_address(client, signed_in, caplog):
    with caplog.at_level(logging.INFO, logger="mip.audit"):
        client.delete(f"{API}/projects/no-such-project", headers=headers(make_token()))
    (line,) = _audit(caplog)
    assert line.route == f"{API}/projects/{{project_id}}" and "no-such-project" not in line.getMessage()


def test_in_development_the_name_is_a_claim_and_says_so(client, caplog):
    with caplog.at_level(logging.INFO, logger="mip.audit"):
        r = client.post(f"{API}/projects", json={"name": "claimed"}, headers={"X-User": "dev"})
    (line,) = _audit(caplog)
    assert (line.user, line.signed_in) == ("dev", False)
    client.delete(f"{API}/projects/{r.json()['id']}")


def test_a_refused_request_changes_nothing_and_is_not_audited(client, signed_in, caplog):
    with caplog.at_level(logging.INFO, logger="mip.audit"):
        assert client.post(f"{API}/projects", json={"name": "x"}).status_code == 401
    assert _audit(caplog) == []
