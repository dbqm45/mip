"""Who uses a feature, and what it waits for (prerequisites): declared by people, with how sure they are."""

from mip.models import Feature, MigrationRequirement, Prerequisite
from mip.services import prerequisites as prereq
from mip.services.verdict import verdict_for
from tests.test_inventory import EXAMPLE, _import, _plan, _requirements, table_project  # noqa: F401 - fixture
from tests.test_questions import _decide
from tests.test_roles import EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in  # noqa: F401 - fixtures
from tests.test_verdict import _req

API = "/api/v1"
TABLE = "Name,Domain,Owner\nLogin view,Access,Sparks?\nCharger list,Chargers,Sparks?\nCreate a charger,Chargers,Worktrix\n"


def _p(certainty="STATED", status="OPEN", kind="EXTERNAL", team="HappySherpas", title="User and access management", target=None):
    return Prerequisite(id="p", title=title, kind=kind, team=team, status=status, certainty=certainty, target=target)


# --------------------------------------------------------------------------- the rules, without a database


def test_only_a_stated_or_assumed_prerequisite_that_is_open_holds_a_feature_back():
    assert prereq.holds(_p("STATED")) and prereq.holds(_p("ASSUMED"))
    assert not prereq.holds(_p("UNVERIFIED"))                  # a lead nobody has checked is shown, and holds nothing
    assert not prereq.holds(_p(status="DONE")) and not prereq.holds(_p(status="DROPPED"))


def test_a_requirement_it_waits_for_ends_it_when_that_one_is_accepted():
    waiting = MigrationRequirement(lifecycle_state="APPROVED", owner_team="Sparks", source_feature=Feature(name="Login"))
    accepted = MigrationRequirement(lifecycle_state="SATISFIED", source_feature=Feature(name="Login"))
    assert prereq.status_of(_p(kind="INTERNAL", target=waiting)) == "OPEN"
    assert prereq.status_of(_p(kind="INTERNAL", target=accepted)) == "DONE"
    assert prereq.who(_p(kind="INTERNAL", target=waiting)) == "Sparks"             # whose it is
    assert prereq.who(_p(kind="INTERNAL", target=MigrationRequirement(source_feature=Feature(name="Login")))) == "Login"  # nobody owns it
    assert prereq.who(_p(team=None)) == "other work"


def test_the_verdict_names_whom_it_waits_for_and_comes_after_blocked_and_questions():
    verdict, why = verdict_for(_req(), "EQUIVALENT", None, [], [], [_p()])
    assert verdict == "NEEDS_WORK" and why == "Waiting for HappySherpas: User and access management."
    assert "and 1 more" in verdict_for(_req(), "EQUIVALENT", None, [], [], [_p(), _p(team="Driivz", title="Another")])[1]
    assert verdict_for(_req(), "EQUIVALENT", None, [], [], [_p("UNVERIFIED")])[0] == "READY"
    assert verdict_for(_req(blocker="Stuck"), "EQUIVALENT", None, [], [], [_p()])[0] == "BLOCKED"
    assert verdict_for(_req(scope="OUT_OF_SCOPE", scope_reason="Not ours"), None, None, [], [], [_p()])[0] == "OUT_OF_SCOPE"


# --------------------------------------------------------------------------- users of a feature


def _one(client, pid):
    _import(client, pid, TABLE)
    reqs = _requirements(client, pid)
    return reqs["Login view"], reqs["Charger list"], reqs["Create a charger"]


def _put_user(client, req_id, **body):
    return client.post(f"{API}/requirements/{req_id}/users", json={"user_group": "Control Tower", "access": "WRITE", **body},
                       headers={"X-User": "pm"})


def test_who_uses_a_feature_is_said_with_how_sure_the_author_is(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, charger, _ = _one(client, pid)
    r = _put_user(client, charger["id"], certainty="ASSUMED", source_note="PM, from own knowledge")
    assert r.status_code == 200, r.text
    assert (r.json()["user_group"], r.json()["access"], r.json()["certainty"]) == ("Control Tower", "WRITE", "ASSUMED")
    assert _put_user(client, charger["id"], user_group="Customer Contact Center", access="READ").status_code == 200

    shown = _requirements(client, pid)["Charger list"]
    assert [(u["user_group"], u["access"]) for u in shown["users"]] == [("Control Tower", "WRITE"), ("Customer Contact Center", "READ")]
    assert _requirements(client, pid)["Login view"]["users"] == []
    # it informs, it does not decide: the verdict is what it was
    assert shown["verdict"] == charger["verdict"]
    item = next(i for i in _plan(client, pid)["items"] if i["feature"] == "Charger list")
    assert [u["user_group"] for u in item["users"]] == ["Control Tower", "Customer Contact Center"]


def test_a_group_is_one_line_whatever_the_case_and_a_change_is_in_the_history(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _, charger, _ = _one(client, pid)
    _put_user(client, charger["id"], access="READ")
    again = _put_user(client, charger["id"], user_group="  control   tower ", access="WRITE", certainty="STATED")
    assert again.status_code == 200
    users = client.get(f"{API}/requirements/{charger['id']}").json()["users"]
    assert len(users) == 1 and users[0]["access"] == "WRITE" and users[0]["certainty"] == "STATED"
    history = [d["decision"] for d in client.get(f"{API}/requirements/{charger['id']}").json()["decisions"]]
    assert history.count("USER_ADDED") == 1 and history.count("USER_CHANGED") == 1


def test_a_group_needs_a_name_and_a_known_kind_of_access(client, table_project):  # noqa: F811
    _, charger, _ = _one(client, table_project["id"])
    assert client.post(f"{API}/requirements/{charger['id']}/users", json={"user_group": "   "}).status_code in (422,)
    assert _put_user(client, charger["id"], access="ADMIN").status_code == 422
    assert _put_user(client, charger["id"], certainty="SURE").status_code == 422
    assert client.post(f"{API}/requirements/nope/users", json={"user_group": "X"}).status_code == 404


def test_removing_a_group_is_for_a_domain_expert_and_is_kept_in_the_history(client, signed_in, project):  # noqa: F811
    req = client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    added = client.post(f"{API}/requirements/{req['id']}/users", headers=ordinary, json={"user_group": "Control Tower", "access": "READ"})
    assert added.status_code == 200  # anybody who knows may say it
    refused = client.delete(f"{API}/users/{added.json()['id']}", headers=ordinary)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.delete(f"{API}/users/{added.json()['id']}", headers=expert).status_code == 204
    detail = client.get(f"{API}/requirements/{req['id']}", headers=expert).json()
    assert detail["users"] == [] and "USER_REMOVED" in [d["decision"] for d in detail["decisions"]]


# --------------------------------------------------------------------------- prerequisites


def _add(client, req_id, **body):
    return client.post(f"{API}/requirements/{req_id}/prerequisites", headers={"X-User": "pm"},
                       json={"title": "User and access management", "kind": "EXTERNAL", "team": "HappySherpas", **body})


def _detail(client, req_id):
    return client.get(f"{API}/requirements/{req_id}").json()


def _ready(client, req_id):
    assert client.post(f"{API}/requirements/{req_id}/assessments", json={"outcome": "EQUIVALENT", "rationale": "Checked"}).status_code == 201
    assert _decide(client, req_id, "APPROVE_REQUIREMENT").status_code == 200


def test_a_feature_that_waits_for_another_teams_work_says_so_until_it_is_done(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, _, _ = _one(client, pid)
    _ready(client, login["id"])
    assert _detail(client, login["id"])["verdict"] == "READY"

    r = _add(client, login["id"], certainty="STATED", source_note="Benoit, 2026-10-29")
    assert r.status_code == 201, r.text
    p = r.json()
    assert (p["kind"], p["who"], p["status"], p["certainty"], p["holds"]) == ("EXTERNAL", "HappySherpas", "OPEN", "STATED", True)
    d = _detail(client, login["id"])
    assert d["verdict"] == "NEEDS_WORK" and d["verdict_reason"] == "Waiting for HappySherpas: User and access management."

    plan = _plan(client, pid)
    waiting = {w["who"]: w for w in plan["waiting"]}
    assert waiting["HappySherpas"]["items"][0]["reason"] == "Prerequisite: User and access management"
    item = next(i for i in plan["items"] if i["feature"] == "Login view")
    assert item["prerequisites"][0]["holds"] is True and item["prerequisites"][0]["who"] == "HappySherpas"

    done = client.post(f"{API}/prerequisites/{p['id']}/done", json={"note": "Released in v2.3"})
    assert done.status_code == 200 and done.json()["status"] == "DONE" and done.json()["holds"] is False
    after = _detail(client, login["id"])
    assert after["verdict"] == "READY" and after["prerequisites"][0]["closing_note"] == "Released in v2.3"
    assert [x["decision"] for x in after["decisions"] if x["decision"].startswith("PREREQUISITE")] == ["PREREQUISITE_DONE", "PREREQUISITE_ADDED"]


def test_a_lead_nobody_has_checked_is_shown_and_holds_nothing(client, table_project):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    _ready(client, login["id"])
    r = _add(client, login["id"], certainty="UNVERIFIED", title="EVA calls an eBO service to authenticate", source_note="An excerpt of a page")
    assert r.status_code == 201 and r.json()["holds"] is False
    d = _detail(client, login["id"])
    assert d["verdict"] == "READY" and d["prerequisites"][0]["certainty"] == "UNVERIFIED"


def test_a_prerequisite_that_turns_out_wrong_is_dropped_with_a_reason(client, table_project):  # noqa: F811
    login, _, _ = _one(client, table_project["id"])
    _ready(client, login["id"])
    p = _add(client, login["id"]).json()
    assert client.post(f"{API}/prerequisites/{p['id']}/drop", json={"reason": " "}).status_code in (422,)
    dropped = client.post(f"{API}/prerequisites/{p['id']}/drop", json={"reason": "EVA signs in on its own"})
    assert dropped.status_code == 200 and dropped.json()["status"] == "DROPPED"
    assert _detail(client, login["id"])["verdict"] == "READY"
    assert client.post(f"{API}/prerequisites/{p['id']}/drop", json={"reason": "Again"}).status_code == 409
    assert client.post(f"{API}/prerequisites/{p['id']}/done", json={"note": "x"}).status_code == 409
    assert _add(client, login["id"]).status_code == 201  # one that was dropped may be declared again


def test_a_requirement_waiting_for_another_one_is_released_when_that_one_is_accepted(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, charger, _ = _one(client, pid)
    _ready(client, charger["id"])
    r = client.post(f"{API}/requirements/{charger['id']}/prerequisites", headers={"X-User": "pm"},
                    json={"title": "Sign in must exist first", "kind": "INTERNAL", "target_requirement_id": login["id"]})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["who"] == "Sparks" and p["target_feature"] == "Login view" and p["status"] == "OPEN" and p["holds"] is True
    assert _detail(client, charger["id"])["verdict"] == "NEEDS_WORK"
    assert client.post(f"{API}/prerequisites/{p['id']}/done", json={"note": "x"}).json()["error"]["code"] == "ends_itself"

    _ready(client, login["id"])
    assert _decide(client, login["id"], "ACCEPT_ASSESSMENT").status_code == 200   # the requirement it waits for is accepted
    after = _detail(client, charger["id"])
    assert after["prerequisites"][0]["status"] == "DONE" and after["verdict"] == "READY"  # nobody had to say so


def test_a_prerequisite_needs_a_title_a_who_and_a_requirement_of_this_project(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, charger, _ = _one(client, pid)
    url = f"{API}/requirements/{login['id']}/prerequisites"
    assert client.post(url, json={"title": "  ", "kind": "EXTERNAL", "team": "X"}).status_code in (422,)
    none = client.post(url, json={"title": "Something", "kind": "EXTERNAL"})
    assert none.status_code == 422 and none.json()["error"]["code"] == "who_required"
    itself = client.post(url, json={"title": "Itself", "kind": "INTERNAL", "target_requirement_id": login["id"]})
    assert itself.status_code == 422 and itself.json()["error"]["code"] == "waits_for_itself"
    nowhere = client.post(url, json={"title": "Nowhere", "kind": "INTERNAL", "target_requirement_id": "nope"})
    assert nowhere.status_code == 422 and nowhere.json()["error"]["code"] == "target_required"
    assert _add(client, login["id"]).status_code == 201
    twice = _add(client, login["id"])
    assert twice.status_code == 409 and twice.json()["error"]["code"] == "duplicate_prerequisite"
    assert client.post(f"{API}/requirements/nope/prerequisites", json={"title": "x", "kind": "EXTERNAL", "team": "X"}).status_code == 404


def test_a_feature_waiting_on_one_team_for_two_reasons_is_counted_once(client, table_project):  # noqa: F811
    pid = table_project["id"]
    login, _, _ = _one(client, pid)
    _ready(client, login["id"])
    _add(client, login["id"], title="First thing")
    _add(client, login["id"], title="Second thing")
    client.post(f"{API}/requirements/{login['id']}/questions", json={"text": "Who?", "asked_of": "HappySherpas"})
    waiting = {w["who"]: w for w in _plan(client, pid)["waiting"]}
    assert waiting["HappySherpas"]["count"] == 1


def test_adding_is_open_to_anybody_and_taking_away_is_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    req = client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    added = client.post(f"{API}/requirements/{req['id']}/prerequisites", headers=ordinary,
                        json={"title": "Their login", "kind": "EXTERNAL", "team": "HappySherpas"})
    assert added.status_code == 201
    pid = added.json()["id"]
    for path, body in ((f"/prerequisites/{pid}/done", {"note": "x"}), (f"/prerequisites/{pid}/drop", {"reason": "x"})):
        refused = client.post(f"{API}{path}", headers=ordinary, json=body)
        assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.get(f"{API}/requirements/{req['id']}", headers=ordinary).json()["prerequisites"][0]["status"] == "OPEN"  # nothing changed
    assert client.post(f"{API}/prerequisites/{pid}/drop", headers=expert, json={"reason": "Not needed"}).status_code == 200


# --------------------------------------------------------------------------- the table's dependencies


def test_the_dependencies_of_a_table_become_leads_that_hold_nothing(client, table_project):  # noqa: F811
    pid = table_project["id"]
    dry = _import(client, pid, EXAMPLE, dry_run=True).json()
    assert dry["dependencies"] == 11  # SIM x3, "SIM, JDE", Driivz x6 ... as the table says

    done = _import(client, pid).json()
    assert done["prerequisites_added"] == 11
    reqs = _requirements(client, pid)
    sites = reqs["Import and synchronize site data"]
    assert sorted(p["who"] for p in sites["prerequisites"]) == ["JDE", "SIM"]
    assert all(p["certainty"] == "UNVERIFIED" and p["holds"] is False and p["status"] == "OPEN" for p in sites["prerequisites"])
    assert sites["prerequisites"][0]["source_note"].startswith("Imported from the inventory table, row")
    assert {r["verdict"] for r in reqs.values()} == {"UNKNOWN"}  # a lead changes no verdict
    assert _import(client, pid).json()["prerequisites_added"] == 0  # again: nothing is added twice


def test_a_lead_a_person_dropped_is_not_put_back_by_the_next_import(client, table_project):  # noqa: F811
    pid = table_project["id"]
    table = "Name,Domain,Dependencies\nCreate a manufacturer,Charger manufacturer,Driivz\n"
    _import(client, pid, table)
    row = _requirements(client, pid)["Create a manufacturer"]
    assert [p["who"] for p in row["prerequisites"]] == ["Driivz"]
    assert client.post(f"{API}/prerequisites/{row['prerequisites'][0]['id']}/drop", json={"reason": "Not a prerequisite"}).status_code == 200
    again = _import(client, pid, table).json()
    assert again["prerequisites_added"] == 0
    assert len(_requirements(client, pid)["Create a manufacturer"]["prerequisites"]) == 1
