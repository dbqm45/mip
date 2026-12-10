"""The stored history of changes."""

from dataclasses import replace

import pytest

from mip import auth
from tests.test_sign_in import ARN, ISSUER, fetched_keys, headers, make_token  # noqa: F401 - the key fixture is needed

API = "/api/v1"


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(auth, "settings", replace(auth.settings, auth_mode="alb-oidc", auth_alb_arn=ARN, auth_issuer=ISSUER))


def _events(client, **params):
    return client.get(f"{API}/audit", params=params).json()


def test_a_change_is_stored_with_who_made_it_and_what_it_was(client, signed_in):
    h = headers(make_token())
    p = client.post(f"{API}/projects", json={"name": "to be deleted"}, headers=h).json()
    assert client.delete(f"{API}/projects/{p['id']}", headers=h).status_code == 204
    items = client.get(f"{API}/audit?limit=5", headers=h).json()["items"]
    deleted = next(e for e in items if e["method"] == "DELETE" and p["id"] in e["path"])
    assert deleted["user"] == "alice@circlek.com" and deleted["signed_in"] is True
    assert deleted["route"] == f"{API}/projects/{{project_id}}" and deleted["status"] == 204
    assert deleted["summary"] == "project to be deleted deleted"
    assert deleted["request_id"]  # ties it to the line of the log


def test_newest_first_and_a_read_is_not_stored(client, signed_in):
    h = headers(make_token())
    client.get(f"{API}/projects", headers=h)
    before = client.get(f"{API}/audit", headers=h).json()["total"]
    client.get(f"{API}/projects", headers=h)
    client.get(f"{API}/audit", headers=h)
    assert client.get(f"{API}/audit", headers=h).json()["total"] == before
    times = [e["created_at"] for e in client.get(f"{API}/audit?limit=20", headers=h).json()["items"]]
    assert times == sorted(times, reverse=True)


def test_the_history_can_be_filtered(client, signed_in):
    h = headers(make_token())
    p = client.post(f"{API}/projects", json={"name": "filter me"}, headers=h).json()
    client.patch(f"{API}/projects/{p['id']}", json={"description": "d"}, headers=h)
    client.delete(f"{API}/projects/{p['id']}", headers=h)
    patches = client.get(f"{API}/audit?method=patch&user=alice@circlek.com", headers=h).json()["items"]
    assert patches and {e["method"] for e in patches} == {"PATCH"}
    assert patches[0]["summary"] == "project filter me edited: description"
    assert client.get(f"{API}/audit?user=nobody@circlek.com", headers=h).json()["total"] == 0


def test_a_gap_status_names_the_change(client, demo):
    gap = client.get(f"{API}/projects/{demo['project']['id']}/gaps?limit=1").json()["items"][0]
    client.patch(f"{API}/gaps/{gap['id']}", json={"status": gap["status"]}, headers={"X-User": "dev"})
    e = _events(client, user="dev", method="PATCH")["items"][0]
    assert e["signed_in"] is False and e["summary"].startswith("gap ") and "to" in e["summary"]


def test_the_history_needs_a_sign_in(client, signed_in):
    assert client.get(f"{API}/audit").status_code == 401

# --------------------------------------------------------------------------- export and retention


def _csv(client, params="", headers=None):
    import csv
    import io

    r = client.get(f"{API}/audit/export{params}", headers=headers)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'attachment; filename="mip-activity-' in r.headers["content-disposition"]
    return list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))


def test_the_export_is_the_history_as_csv(client, signed_in):
    h = headers(make_token())
    p = client.post(f"{API}/projects", json={"name": "exported"}, headers=h).json()
    client.delete(f"{API}/projects/{p['id']}", headers=h)
    rows = _csv(client, "?method=DELETE", h)
    assert rows[0] == ["time", "user", "signed_in", "method", "route", "path", "status", "request_id", "summary"]
    mine = next(r for r in rows[1:] if p["id"] in r[5])
    assert mine[1:4] == ["alice@circlek.com", "yes", "DELETE"] and mine[6] == "204" and mine[8] == "project exported deleted"
    assert all(r[3] == "DELETE" for r in rows[1:])  # the filters of the list work


def test_the_export_needs_a_sign_in(client, signed_in):
    assert client.get(f"{API}/audit/export").status_code == 401


def test_a_name_that_a_spreadsheet_would_run_is_made_text(client, signed_in):
    h = headers(make_token())
    p = client.post(f"{API}/projects", json={"name": "=HYPERLINK(\"http://x\",\"y\")"}, headers=h).json()
    client.patch(f"{API}/projects/{p['id']}", json={"description": "d"}, headers=h)
    client.delete(f"{API}/projects/{p['id']}", headers=h)
    summaries = [r[8] for r in _csv(client, "?method=PATCH", h)[1:]]
    assert any(s.startswith("project =HYPERLINK") for s in summaries)  # the summary starts with a word, so it is safe
    assert not any(s.startswith("=") for r in _csv(client, "", h)[1:] for s in r)  # no cell starts as a formula


def test_the_days_narrow_the_history(client, signed_in):
    h = headers(make_token())
    client.post(f"{API}/projects", json={"name": "today"}, headers=h)
    assert client.get(f"{API}/audit?since=2999-01-01", headers=h).json()["total"] == 0
    assert client.get(f"{API}/audit?until=2000-01-01", headers=h).json()["total"] == 0
    assert client.get(f"{API}/audit?since=2000-01-01&until=2999-01-01", headers=h).json()["total"] > 0
    assert len(_csv(client, "?since=2999-01-01", h)) == 1  # only the header row


def test_retention_deletes_what_is_old_and_only_that(client, monkeypatch):
    from datetime import timedelta

    from mip.db import session_scope
    from mip.models import AuditEvent, utcnow
    from mip.services import audit

    with session_scope() as db:
        db.add_all([AuditEvent(user="old", method="POST", route="/r", path="/r", status=200, created_at=utcnow() - timedelta(days=40)),
                    AuditEvent(user="recent", method="POST", route="/r", path="/r", status=200, created_at=utcnow() - timedelta(days=5))])
    assert audit.purge() == 0  # the default keeps everything
    monkeypatch.setattr(audit, "settings", replace(audit.settings, audit_retention_days=30))
    assert audit.purge() >= 1
    with session_scope() as db:
        users = {e.user for e in db.query(AuditEvent)}
        db.query(AuditEvent).filter(AuditEvent.user == "recent").delete()
    assert "old" not in users and "recent" in users
