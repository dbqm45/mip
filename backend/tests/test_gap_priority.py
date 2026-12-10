"""The priority of a backlog task follows its gap and what its feature means for switching the source off."""

from mip.services.gap_priority import apply
from tests.test_decision_carry import _reanalyse
from tests.test_verdict import _decide, _requirements

API = "/api/v1"


def _tasks(client, pid):
    return client.get(f"{API}/projects/{pid}/recommendations?limit=500").json()["items"]


def test_a_priority_is_raised_by_steps_and_not_above_the_first():
    assert [apply("P3", 1), apply("P3", 2), apply("P2", 2), apply("P1", 1)] == ["P2", "P1", "P1", "P1"]


def test_a_sunset_blocker_raises_the_priority_of_its_tasks_and_says_why(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = next(t for t in _tasks(client, pid) if t["priority"] == "P2")
    key = before["feature"]["key"]
    assert _decide(client, _requirements(client, pid)[key]["id"], "SET_SUNSET_BLOCKER", sunset_blocker="YES", comment="Nobody can work without it").status_code == 200
    _reanalyse(client, fresh_demo)
    after = next(t for t in _tasks(client, pid) if t["title"] == before["title"] and t["feature"]["key"] == key)
    assert after["priority"] == "P1" and "Priority P1 instead of P2: the feature is a Sunset Blocker." in after["description"]


def test_a_priority_a_person_set_is_kept(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = next(t for t in _tasks(client, pid) if t["priority"] == "P2")
    key = before["feature"]["key"]
    assert client.patch(f"{API}/recommendations/{before['id']}", json={"priority": "P3"}, headers={"X-User": "expert"}).status_code == 200
    _decide(client, _requirements(client, pid)[key]["id"], "SET_SUNSET_BLOCKER", sunset_blocker="YES", comment="Needed")
    _reanalyse(client, fresh_demo)
    after = next(t for t in _tasks(client, pid) if t["title"] == before["title"] and t["feature"]["key"] == key)
    assert after["priority"] == "P3"
