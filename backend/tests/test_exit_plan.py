"""The exit plan: counts, groups, who a feature waits for, what threatens the deadline, and the deadline itself."""

from datetime import date, timedelta

from mip.services.exit_plan import days_left
from tests.test_questions import _ask, _ready
from tests.test_verdict import _decide, _requirements

API = "/api/v1"


def _plan(client, pid):
    r = client.get(f"{API}/projects/{pid}/exit-plan")
    assert r.status_code == 200, r.text
    return r.json()


def _item(plan, key):
    return next(i for i in plan["items"] if i["feature_key"] == key)


def test_a_project_without_an_analysis_has_an_empty_plan(client):
    p = client.post(f"{API}/projects", json={"name": "Nothing yet"}).json()
    plan = _plan(client, p["id"])
    assert plan["analysis"] is None and plan["items"] == [] and plan["groups"] == [] and plan["deadline"] is None
    assert plan["counts"]["total"] == 0 and plan["counts"]["verdicts"] == {"READY": 0, "NEEDS_WORK": 0, "BLOCKED": 0, "UNKNOWN": 0}


def test_the_plan_counts_every_feature_once(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    plan = _plan(client, pid)
    c = plan["counts"]
    assert plan["analysis"]["id"] and c["total"] == len(plan["items"]) == len(_requirements(client, pid))
    assert c["in_scope"] == c["total"] and c["out_of_scope"] == 0
    assert sum(c["verdicts"].values()) == c["in_scope"]
    assert sum(c["sunset_blocker"].values()) == c["in_scope"]
    assert sum(g["in_scope"] for g in plan["groups"]) == c["in_scope"]  # every feature is in one group, none twice
    for g in plan["groups"]:
        assert sum(g["verdicts"].values()) == g["in_scope"]
    assert c["classified"] == 0 and c["unclassified"] == c["in_scope"]  # nobody has answered anything yet
    assert c["sunset_blocker"]["UNKNOWN"] == c["in_scope"]


def test_a_feature_left_out_of_scope_leaves_the_counts_but_stays_in_the_list(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = _plan(client, pid)["counts"]
    req = _requirements(client, pid)["customer.export"]
    _decide(client, req["id"], "MARK_OUT_OF_SCOPE", comment="Not ours")
    plan = _plan(client, pid)
    assert plan["counts"]["in_scope"] == before["in_scope"] - 1 and plan["counts"]["out_of_scope"] == 1
    item = _item(plan, "customer.export")
    assert item["in_scope"] is False and item["verdict"] == "OUT_OF_SCOPE" and item["at_risk"] is False
    assert sum(g["in_scope"] for g in plan["groups"]) == plan["counts"]["in_scope"]


def test_what_threatens_the_deadline(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    reqs = _requirements(client, pid)
    ready = _ready(client, pid)  # retired on purpose: can move
    harmless, stuck = reqs["customer.export"], reqs["customer.details"]

    plan = _plan(client, pid)
    assert _item(plan, "customer.history")["at_risk"] is False       # it can move
    assert _item(plan, "customer.export")["at_risk"] is True         # cannot move, sunset blocker not answered: silence is a threat
    risk_before = plan["counts"]["at_risk"]

    _decide(client, harmless["id"], "SET_SUNSET_BLOCKER", sunset_blocker="NO", comment="Nobody uses it")
    plan = _plan(client, pid)
    assert _item(plan, "customer.export")["at_risk"] is False        # it cannot move, but it does not stop the switch-off
    assert plan["counts"]["at_risk"] == risk_before - 1
    assert _item(plan, "customer.details")["at_risk"] is True and stuck["id"] and ready["id"]
    assert all(g["at_risk"] <= g["in_scope"] for g in plan["groups"])
    assert [g["at_risk"] for g in plan["groups"]] == sorted((g["at_risk"] for g in plan["groups"]), reverse=True)  # the worst first


def test_who_a_feature_waits_for(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    reqs = _requirements(client, pid)
    a, b = reqs["customer.export"], reqs["customer.details"]
    _ask(client, a["id"], asked_of="Homekeepers", text="Can users add Home pools?")
    _ask(client, b["id"], asked_of="Homekeepers", text="Which view do they use?")
    _ask(client, b["id"], asked_of="Worktrix", text="Who decides for Workplace?")
    _ask(client, reqs["customer.history"]["id"], asked_of="Reimbusters", weight="LATER")  # a LATER question holds nothing back

    waiting = {w["who"]: w for w in _plan(client, pid)["waiting"]}
    assert set(waiting) == {"Homekeepers", "Worktrix"}
    assert waiting["Homekeepers"]["count"] == 2 and waiting["Worktrix"]["count"] == 1
    assert {i["feature_key"] for i in waiting["Homekeepers"]["items"]} == {"customer.export", "customer.details"}
    assert any(i["reason"] == "Can users add Home pools?" for i in waiting["Homekeepers"]["items"])
    assert _plan(client, pid)["waiting"][0]["who"] == "Homekeepers"  # the one that holds most back comes first
    assert _item(_plan(client, pid), "customer.export")["blocking_questions"] == 1


def test_a_feature_without_an_owner_is_counted(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    start = _plan(client, pid)["counts"]["needs_owner"]
    assert start > 0  # features that need work and have nobody named
    req = _requirements(client, pid)["customer.export"]
    _decide(client, req["id"], "SET_OWNER", owner_team="Sparks", owner_certainty="PROBABLE")
    plan = _plan(client, pid)
    assert plan["counts"]["needs_owner"] == start - 1
    assert _item(plan, "customer.export")["owner_team"] == "Sparks" and _item(plan, "customer.export")["owner_certainty"] == "PROBABLE"


# --------------------------------------------------------------------------- the deadline


def test_the_distance_to_a_date_is_counted_in_days():
    assert days_left(date(2027, 4, 30), date(2026, 12, 8)) == 143
    assert days_left(date(2026, 12, 8), date(2026, 12, 8)) == 0
    assert days_left(date(2026, 12, 1), date(2026, 12, 8)) == -7  # overdue
    assert days_left(None) is None


def test_the_deadline_is_set_changed_and_removed(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    assert _plan(client, pid)["deadline"] is None and _plan(client, pid)["days_left"] is None
    far = date.today() + timedelta(days=100)
    r = client.put(f"{API}/projects/{pid}/exit-deadline", json={"deadline": far.isoformat()})
    assert r.status_code == 200 and r.json() == {"deadline": far.isoformat(), "days_left": 100}
    plan = _plan(client, pid)
    assert plan["deadline"] == far.isoformat() and plan["days_left"] in (99, 100, 101)  # UTC, not the local day

    past = date.today() - timedelta(days=3)
    assert client.put(f"{API}/projects/{pid}/exit-deadline", json={"deadline": past.isoformat()}).json()["days_left"] < 0

    assert client.put(f"{API}/projects/{pid}/exit-deadline", json={"deadline": None}).json() == {"deadline": None, "days_left": None}
    assert _plan(client, pid)["deadline"] is None


def test_the_deadline_keeps_the_other_settings_of_the_project(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    client.patch(f"{API}/projects/{pid}", json={"config": {"colour": "blue"}})
    client.put(f"{API}/projects/{pid}/exit-deadline", json={"deadline": "2027-04-30"})
    config = client.get(f"{API}/projects/{pid}").json()["config"]
    assert config["colour"] == "blue" and config["exit_deadline"] == "2027-04-30"


def test_a_deadline_must_be_a_date_and_the_project_must_exist(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    assert client.put(f"{API}/projects/{pid}/exit-deadline", json={"deadline": "next spring"}).status_code == 422
    assert client.put(f"{API}/projects/nope/exit-deadline", json={"deadline": "2027-04-30"}).status_code == 404
    assert client.get(f"{API}/projects/nope/exit-plan").status_code == 404
