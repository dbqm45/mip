"""The sign-in for local work: whoever the headers say, with the roles of their groups. Not for a platform."""

from dataclasses import replace

import pytest

from mip import auth
from mip.config import DEV_SIGN_IN_CONFIRMATION, Settings
from tests.test_roles import project  # noqa: F401 - a project with a mapping

API = "/api/v1"
ROLES = {"domain_expert": ["MIP Experts"]}


@pytest.fixture
def dev(monkeypatch):
    monkeypatch.setattr(auth, "settings", replace(auth.settings, auth_mode="dev", auth_dev_confirm=DEV_SIGN_IN_CONFIRMATION,
                                                  auth_roles=ROLES))


def test_it_does_not_start_without_the_confirmation(monkeypatch):
    monkeypatch.setenv("MIP_AUTH_MODE", "dev")
    monkeypatch.delenv("MIP_AUTH_DEV_CONFIRM", raising=False)
    with pytest.raises(ValueError, match="MIP_AUTH_DEV_CONFIRM"):
        Settings()
    monkeypatch.setenv("MIP_AUTH_DEV_CONFIRM", "yes")  # not the sentence: a copied or guessed value is not enough
    with pytest.raises(ValueError, match="MIP_AUTH_DEV_CONFIRM"):
        Settings()
    monkeypatch.setenv("MIP_AUTH_DEV_CONFIRM", DEV_SIGN_IN_CONFIRMATION)
    assert Settings().auth_mode == "dev"


def test_without_a_name_the_person_is_dev_without_groups(client, dev):
    me = client.get(f"{API}/me").json()
    assert (me["name"], me["groups"], me["roles"]) == ("dev", [], [])
    assert client.get(f"{API}/projects", headers={"X-User": "alice"}).status_code == 200


def test_the_groups_give_the_roles(client, dev):
    me = client.get(f"{API}/me", headers={"X-User": "alice", "X-Groups": "Everyone, MIP Experts"}).json()
    assert (me["auth"], me["name"], me["groups"], me["roles"]) == ("dev", "alice", ["Everyone", "MIP Experts"], ["domain_expert"])
    assert me["dev_groups"] == ["MIP Experts"]
    plain = client.get(f"{API}/me", headers={"X-User": "bob"}).json()
    assert plain["roles"] == [] and plain["groups"] == []


def test_a_role_is_enforced_as_with_the_real_sign_in(client, project, dev):  # noqa: F811
    bob, alice = {"X-User": "bob"}, {"X-User": "alice", "X-Groups": "MIP Experts"}
    mapping = client.get(f"{API}/projects/{project['id']}/mappings?limit=1", headers=bob).json()["items"][0]
    body = {"decision": "DIFFERENT_BY_DESIGN", "comment": "on purpose"}
    assert client.post(f"{API}/mappings/{mapping['id']}/review", headers=bob, json=body).status_code == 403
    assert client.post(f"{API}/mappings/{mapping['id']}/review", headers=alice, json=body).status_code == 200

def test_the_other_modes_say_no_dev_groups(client):
    assert client.get(f"{API}/me", headers={"X-User": "x"}).json()["dev_groups"] == []
