"""Systems and teams the tool has not looked at, that features depend on."""

from tests.test_declared import _add, _one, _ready  # noqa: F401
from tests.test_inventory import table_project  # noqa: F401 - fixture

API = "/api/v1"


def _systems(client, pid):
    r = client.get(f"{API}/projects/{pid}/not-analysed")
    assert r.status_code == 200, r.text
    return r.json()


def test_nothing_is_said_when_nothing_depends_on_outside_work(client, table_project):  # noqa: F811
    assert _systems(client, table_project["id"]) == {"systems": [], "features": 0, "at_risk": 0}


def test_a_system_outside_the_scan_lists_the_features_that_lean_on_it(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, charger, create = _one(client, pid)
    _add(client, login["id"], certainty="STATED")
    _add(client, charger["id"], certainty="UNVERIFIED", title="Billing API")
    _add(client, create["id"], team="Other team", certainty="ASSUMED")
    s = _systems(client, pid)
    assert s["features"] == 3
    by = {x["name"]: x for x in s["systems"]}
    assert set(by) == {"HappySherpas", "Other team"} and by["HappySherpas"]["count"] == 2
    assert {f["feature"]: f["certainty"] for f in by["HappySherpas"]["features"]} == {"Login view": "STATED", "Charger list": "UNVERIFIED"}
    assert by["HappySherpas"]["at_risk"] == 2  # not known to be harmless: nobody answered the Sunset Blocker question


def test_a_prerequisite_that_is_done_or_dropped_is_not_a_dependency_any_more(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, charger, _ = _one(client, pid)
    p = _add(client, login["id"], certainty="STATED").json()
    q = _add(client, charger["id"], certainty="STATED").json()
    assert client.post(f"{API}/prerequisites/{p['id']}/done", json={"note": "Released"}).status_code == 200
    assert client.post(f"{API}/prerequisites/{q['id']}/drop", json={"reason": "Not needed"}).status_code == 200
    assert _systems(client, pid)["systems"] == []


def test_a_feature_out_of_scope_is_not_counted(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, _, _ = _one(client, pid)
    _add(client, login["id"], certainty="STATED")
    from tests.test_questions import _decide
    assert _decide(client, login["id"], "MARK_OUT_OF_SCOPE", comment="Not ours").status_code == 200
    assert _systems(client, pid)["systems"] == []

