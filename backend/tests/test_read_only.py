"""A viewer reads and changes nothing; somebody who is also a domain expert is an expert."""

from dataclasses import replace

from mip import auth
from tests.test_roles import ORDINARY, fetched_keys, headers, make_token, project, signed_in  # noqa: F401 - fixtures

API = "/api/v1"
VIEWER = {"groups": ["MIP Viewers"]}
BOTH = {"groups": ["MIP Viewers", "MIP Experts"]}


def _viewers_exist(monkeypatch):
    monkeypatch.setattr(auth, "settings", replace(auth.settings, auth_roles={"domain_expert": ["MIP Experts"], "viewer": ["MIP Viewers"]}))


def test_a_viewer_reads_everything(client, signed_in, project, monkeypatch):  # noqa: F811
    _viewers_exist(monkeypatch)
    h = headers(make_token(VIEWER))
    me = client.get(f"{API}/me", headers=h).json()
    assert me["read_only"] is True and me["roles"] == ["viewer"]
    assert client.get(f"{API}/projects/{project['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/projects/{project['id']}/exit-plan", headers=h).status_code == 200
    assert client.get(f"{API}/projects/{project['id']}/exit-plan/export", headers=h).status_code == 200


def test_a_viewer_changes_nothing(client, signed_in, project, monkeypatch):  # noqa: F811
    _viewers_exist(monkeypatch)
    h = headers(make_token(VIEWER))
    for method, path, body in [
        ("post", f"/projects/{project['id']}/closure", {"confirm": project["name"]}),
        ("patch", f"/projects/{project['id']}", {"description": "x"}),
        ("put", f"/projects/{project['id']}/exit-deadline", {"deadline": "2027-01-01"}),
        ("post", f"/projects/{project['id']}/applications", {"name": "X", "role": "SOURCE"}),
        ("delete", f"/projects/{project['id']}", None),
    ]:
        r = client.request(method.upper(), f"{API}{path}", headers=h, json=body)
        assert r.status_code == 403 and r.json()["error"]["code"] == "read_only", (method, path, r.text)
    assert client.get(f"{API}/projects/{project['id']}", headers=h).json()["description"] != "x"


def test_a_viewer_who_is_also_an_expert_is_an_expert(client, signed_in, project, monkeypatch):  # noqa: F811
    _viewers_exist(monkeypatch)
    h = headers(make_token(BOTH))
    assert client.get(f"{API}/me", headers=h).json()["read_only"] is False
    assert client.patch(f"{API}/projects/{project['id']}", headers=h, json={"description": "kept"}).status_code == 200


def test_somebody_without_the_role_is_not_read_only(client, signed_in, project, monkeypatch):  # noqa: F811
    _viewers_exist(monkeypatch)
    h = headers(make_token(ORDINARY))
    assert client.get(f"{API}/me", headers=h).json()["read_only"] is False
    assert client.patch(f"{API}/projects/{project['id']}", headers=h, json={"description": "ordinary"}).status_code == 200
