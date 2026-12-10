"""How much a feature of the source is still used, said by a person: a field, and typing it in by hand."""

from datetime import date, timedelta

import pytest

from tests.test_declared import _detail, _one
from tests.test_inventory import _plan, table_project  # noqa: F401 - fixture

API = "/api/v1"


def _say(client, req_id, **body):
    return client.post(f"{API}/requirements/{req_id}/usage", headers={"X-User": "pm"},
                       json={"actions": 0, "window_days": 90, **body})


def test_a_signal_is_kept_with_how_sure_the_author_is_and_read_back_as_a_sentence(client, table_project):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    last = (date.today() - timedelta(days=200)).isoformat()
    r = _say(client, login["id"], certainty="ASSUMED", last_seen=last, source_note="Access log of the gateway, Marta")
    assert r.status_code == 201, r.text
    assert r.json()["said"] == f"0 actions in the last 90 days, last used {last}" and r.json()["certainty"] == "ASSUMED"
    d = _detail(client, login["id"])
    assert [u["said"] for u in d["usage"]] == [r.json()["said"]]
    history = [x for x in d["decisions"] if x["decision"] == "USAGE_RECORDED"]
    assert len(history) == 1 and history[0]["reviewer"] == "pm" and "assumed" in history[0]["comment"]


def test_every_record_stays_and_the_newest_is_the_answer(client, table_project):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    _say(client, login["id"], actions=40)
    _say(client, login["id"], actions=3, window_days=30)
    usage = _detail(client, login["id"])["usage"]
    assert [u["actions"] for u in usage] == [3, 40]  # the newest first
    item = next(i for i in _plan(client, table_project["id"])["items"] if i["feature"] == "Login view")
    assert item["usage"]["said"] == "3 actions in the last 30 days" and item["usage"]["actions"] == 3


def test_a_signal_changes_no_verdict(client, table_project):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    before = _detail(client, login["id"])["verdict"]
    _say(client, login["id"], actions=0, certainty="STATED")
    assert _detail(client, login["id"])["verdict"] == before


@pytest.mark.parametrize("body, code", [
    ({"window_days": 0}, 422), ({"window_days": 99999}, 422), ({"actions": -1}, 422),
    ({"last_seen": (date.today() + timedelta(days=2)).isoformat()}, 422),
    ({"actions": 0, "window_days": 90, "last_seen": (date.today() - timedelta(days=5)).isoformat()}, 422),  # none in the window, yet used in it
])
def test_what_cannot_be_right_is_refused(client, table_project, body, code):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    assert _say(client, login["id"], **body).status_code == code
    assert _detail(client, login["id"])["usage"] == []


def test_a_feature_with_no_signal_has_none_and_the_export_says_so(client, table_project):  # noqa: F811
    login, charger, _ = _one(client, table_project["id"])
    _say(client, login["id"], actions=7, window_days=30, certainty="STATED")
    plan = _plan(client, table_project["id"])
    assert next(i for i in plan["items"] if i["feature"] == "Charger list")["usage"] is None
    csv_text = client.get(f"{API}/projects/{table_project['id']}/exit-plan/export").text
    assert "7 actions in the last 30 days (stated)" in csv_text
    assert client.post(f"{API}/requirements/nope/usage", json={"actions": 1, "window_days": 7}).status_code == 404
