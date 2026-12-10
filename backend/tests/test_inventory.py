"""Import of an inventory table: rows become features with an owner and a question of whether they can move, no code needed.

The example table has the shape of the one in EBO-17208 (8 domains, 35 rows, owners with question marks, an empty
Sunset Blocker column); its row names are made up."""

from pathlib import Path

import pytest

from mip.services import inventory as inv
from tests.test_questions import _decide
from tests.test_roles import (EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in)  # noqa: F401 - fixtures

API = "/api/v1"
EXAMPLE = (Path(__file__).resolve().parents[2] / "samples" / "inventory" / "ebo-exit-inventory-example.csv").read_text(encoding="utf-8")
GROUPS = {"Customers": 1, "Companies": 2, "Sites": 4, "EVSE pools": 10, "Charger manufacturer": 3, "Charge model": 3,
          "Chargers after reverting": 10, "EVSEs": 2}


@pytest.fixture
def table_project(client):
    """A project with a source application and nothing else: no repository, no analysis, as when only a table exists."""
    p = client.post(f"{API}/projects", json={"name": "Table only"}).json()
    app = client.post(f"{API}/projects/{p['id']}/applications", json={"name": "eBO", "role": "SOURCE"}).json()
    return {"id": p["id"], "app": app["id"]}


def _import(client, pid, table=EXAMPLE, **body):
    return client.post(f"{API}/projects/{pid}/inventory", json={"table": table, **body}, headers={"X-User": "pm"})


def _requirements(client, pid):
    items = client.get(f"{API}/projects/{pid}/requirements?limit=500").json()["items"]
    return {r["feature"]["name"]: r for r in items}


def _plan(client, pid):
    return client.get(f"{API}/projects/{pid}/exit-plan").json()


# --------------------------------------------------------------------------- reading the table


def test_the_example_table_is_read_as_the_story_describes_it(client, table_project):
    r = _import(client, table_project["id"], dry_run=True)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dry_run"] is True and body["rows"] == 35 and body["delimiter"] == "comma"
    assert {g["name"]: g["rows"] for g in body["groups"]} == GROUPS
    assert body["mapping"] == {"name": "eBO functionality", "group": "Domain", "owner": "Owning backend team", "priority": "Priority",
                               "dependencies": "Dependencies", "sunset_blocker": "Sunset Blocker", "notes": "Notes", "kind": None}
    assert body["owners"] == {"confirmed": 14, "probable": 21, "none": 0}  # 19 "Sparks?" and 2 "Sparks / Embers?" are guesses
    assert body["sunset_blocker"] == {"YES": 0, "NO": 0, "unanswered": 35}  # the column is empty on every row
    assert body["new"] == 35 and body["known"] == 0 and body["problems"] == []
    assert len(body["preview"]) == 35 and body["preview"][0]["name"] == "Customer reimbursement report"


def test_a_dry_run_changes_nothing(client, table_project):
    pid = table_project["id"]
    _import(client, pid, dry_run=True)
    assert client.get(f"{API}/projects/{pid}/requirements").json()["total"] == 0
    assert client.get(f"{API}/applications/{table_project['app']}/features").json()["total"] == 0


def test_an_owner_with_a_question_mark_is_a_guess():
    assert inv.parse_owner("Sparks?") == ("Sparks", "PROBABLE")
    assert inv.parse_owner("Sparks") == ("Sparks", "CONFIRMED")
    assert inv.parse_owner("Sparks / Embers?") == ("Sparks / Embers", "PROBABLE")
    assert inv.parse_owner("Sparks / Worktrix / Reimbusters") == ("Sparks / Worktrix / Reimbusters", "CONFIRMED")
    assert inv.parse_owner("?") == (None, "UNKNOWN") and inv.parse_owner("") == (None, "UNKNOWN") and inv.parse_owner(None) == (None, "UNKNOWN")


def test_columns_are_found_by_what_they_are_called_or_named_by_a_person():
    table = inv.parse("Item\tTeam\tArea\tRemarks\nList pools\tSparks?\tPools\tcheck it\n")
    assert table.delimiter == "\t"
    assert table.mapping["name"] == "Item" and table.mapping["owner"] == "Team" and table.mapping["group"] == "Area"
    assert table.mapping["notes"] == "Remarks"
    odd = inv.parse("What;Who;Where\nList pools;Sparks;Pools\n", {"name": "What", "owner": "Who", "group": "Where"})
    assert odd.delimiter == ";" and odd.rows[0].name == "List pools" and odd.rows[0].owner_team == "Sparks" and odd.rows[0].group == "Pools"


def test_a_blank_group_takes_the_group_of_the_row_above_like_a_merged_cell():
    text = "Domain,Name\nPools,List\n,Create\n,Edit\nSites,List\n"
    table = inv.parse(text)
    assert [r.group for r in table.rows] == ["Pools", "Pools", "Pools", "Sites"]
    assert [r.carried_group for r in table.rows] == [False, True, True, False]
    assert [r.group for r in inv.parse(text, carry_group=False).rows] == ["Pools", None, None, "Sites"]
    assert len({r.key for r in table.rows}) == 4  # the same name in two groups is two rows


def test_sunset_blocker_values_and_odd_rows_are_reported_not_guessed():
    table = inv.parse("Name,Sunset Blocker\nA,Yes\nB,no\nC,\nD,maybe\n,yes\nA,No\n")
    assert [r.sunset for r in table.rows] == ["YES", "NO", None, None, "NO"]
    messages = " | ".join(p["message"] for p in table.problems)
    assert "maybe" in messages and "No name" in messages and "appears again" in messages
    assert [r.key for r in table.rows][0] != [r.key for r in table.rows][-1]  # the repeated name got its own key


@pytest.mark.parametrize("table, code, status", [
    ("", "empty_table", 422),
    ("Domain,Owner\nPools,Sparks\n", "no_name_column", 422),
    ("Name\n", "no_rows", 422),
])
def test_a_table_that_cannot_be_read_says_why(client, table_project, table, code, status):
    r = client.post(f"{API}/projects/{table_project['id']}/inventory", json={"table": table or " ", "dry_run": True})
    assert r.status_code == status and r.json()["error"]["code"] == code, r.text


def test_the_error_names_the_headers_it_saw(client, table_project):
    r = _import(client, table_project["id"], "Domain,Owner\nPools,Sparks\n", dry_run=True)
    assert "Domain, Owner" in r.json()["error"]["message"]
    assert _import(client, table_project["id"], "A,B\n1,2\n", mapping={"name": "Nope"}, dry_run=True).json()["error"]["code"] == "unknown_column"
    assert _import(client, table_project["id"], "A,B\n1,2\n", mapping={"colour": "A"}, dry_run=True).json()["error"]["code"] == "unknown_field"


def test_the_rows_need_a_source_application_to_become_features_of(client):
    p = client.post(f"{API}/projects", json={"name": "No source"}).json()
    r = _import(client, p["id"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_source_application"


# --------------------------------------------------------------------------- importing


def test_importing_makes_every_row_a_feature_with_a_requirement_and_the_exit_plan_reads_it(client, table_project):
    pid = table_project["id"]
    r = _import(client, pid)
    assert r.status_code == 200, r.text
    assert r.json()["created"] == 35 and r.json()["updated"] == 0

    reqs = _requirements(client, pid)
    assert len(reqs) == 35
    charger = reqs["Charger list"]
    assert (charger["owner_team"], charger["owner_certainty"], charger["owner_source"]) == ("Sparks", "PROBABLE", "IMPORT")
    assert charger["capability"] == "Chargers after reverting"
    assert charger["inventory"]["priority"] == "Must have" and charger["inventory"]["certainty"] == "UNVERIFIED"
    assert charger["inventory"]["other"] == {"Admin Portal equivalent": "Yes"}  # a column nobody mapped is kept as written
    assert reqs["Customer reimbursement report"]["owner_team"] == "Reimbusters"
    assert reqs["Customer reimbursement report"]["owner_certainty"] == "CONFIRMED"
    assert reqs["Company details tab"]["owner_team"] == "Sparks / Embers"
    assert reqs["Create a manufacturer"]["inventory"]["dependencies"] == "Driivz"
    assert reqs["Sync a charger"]["inventory"]["notes"] == "Need input from Worktrix and Homekeepers"
    # a row of the table is a decision-free, unverified thing: nobody has said it can move
    assert {r["verdict"] for r in reqs.values()} == {"UNKNOWN"} and {r["sunset_blocker"] for r in reqs.values()} == {"UNKNOWN"}

    plan = _plan(client, pid)
    assert plan["analysis"] is None  # no code was read, and the plan is there all the same
    assert plan["counts"]["total"] == 35 and plan["counts"]["in_scope"] == 35 and plan["counts"]["verdicts"]["UNKNOWN"] == 35
    assert {g["name"]: g["in_scope"] for g in plan["groups"]} == GROUPS
    assert plan["counts"]["at_risk"] == 35  # nothing is said to be harmless yet


def test_customers_and_companies_can_be_left_out_which_leaves_the_rows_that_are_ours(client, table_project):
    pid = table_project["id"]
    assert _import(client, pid, leave_out_groups=["Customers"]).status_code == 422  # the reason is needed
    r = _import(client, pid, leave_out_groups=["customers", "Companies"], leave_out_reason="Not on Sparks (PM, 2026-10-29)")
    assert r.status_code == 200 and r.json()["left_out_now"] == 3 and r.json()["left_out"] == 3
    plan = _plan(client, pid)
    assert plan["counts"]["in_scope"] == 32 and plan["counts"]["out_of_scope"] == 3  # "32 of the 35 rows are Sparks's"
    out = [i for i in plan["items"] if not i["in_scope"]]
    assert {i["capability"] for i in out} == {"Customers", "Companies"} and all("Not on Sparks" in i["verdict_reason"] for i in out)


def test_the_sunset_blocker_column_is_taken_where_nobody_answered_and_recorded_as_a_decision(client, table_project):
    pid = table_project["id"]
    table = "Name,Domain,Sunset Blocker\nList,Pools,Yes\nCreate,Pools,No\nEdit,Pools,\n"
    r = _import(client, pid, table)
    assert r.json()["sunset_set"] == 2
    reqs = _requirements(client, pid)
    assert (reqs["List"]["sunset_blocker"], reqs["Create"]["sunset_blocker"], reqs["Edit"]["sunset_blocker"]) == ("YES", "NO", "UNKNOWN")
    detail = client.get(f"{API}/requirements/{reqs['List']['id']}").json()
    decision = next(d for d in detail["decisions"] if d["decision"] == "SET_SUNSET_BLOCKER")
    assert decision["reviewer"] == "pm" and "Imported from the inventory table" in decision["comment"] and decision["value"] == "YES"


def test_importing_again_changes_no_row_twice_and_leaves_what_people_decided(client, table_project):
    pid = table_project["id"]
    _import(client, pid)
    charger = _requirements(client, pid)["Charger list"]
    assert _decide(client, charger["id"], "SET_OWNER", owner_team="Homekeepers", owner_certainty="CONFIRMED").status_code == 200
    assert _decide(client, charger["id"], "SET_SUNSET_BLOCKER", sunset_blocker="NO", comment="Nobody uses it").status_code == 200

    again = _import(client, pid, EXAMPLE.replace("Charger list,Yes,Must have,Sparks?,,,", "Charger list,Yes,Must have,Sparks?,,Yes,"))
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["created"] == 0 and body["updated"] == 35 and body["owners_kept"] >= 1 and body["sunset_kept"] == 1
    assert client.get(f"{API}/projects/{pid}/requirements?limit=500").json()["total"] == 35  # nothing doubled
    after = _requirements(client, pid)["Charger list"]
    assert (after["owner_team"], after["owner_source"]) == ("Homekeepers", "MANUAL")   # a person's entry beats the table
    assert after["sunset_blocker"] == "NO"                                            # and so does a person's answer


def test_a_changed_owner_in_the_table_updates_an_owner_nobody_set_by_hand(client, table_project):
    pid = table_project["id"]
    _import(client, pid)
    changed = _import(client, pid, EXAMPLE.replace("Site list,Yes,,Sparks,SIM", "Site list,Yes,,Neutrons?,SIM"))
    assert changed.json()["owners_set"] == 1
    site = _requirements(client, pid)["Site list"]
    assert (site["owner_team"], site["owner_certainty"], site["owner_source"]) == ("Neutrons", "PROBABLE", "IMPORT")


def test_the_rows_survive_the_next_analysis_of_a_project_with_code(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    before = _plan(client, pid)["counts"]["total"]
    assert _import(client, pid).status_code == 200
    assert _plan(client, pid)["counts"]["total"] == before + 35
    run = client.post(f"{API}/projects/{pid}/analyses", json={
        "source_application_id": fresh_demo["source"]["id"], "target_application_id": fresh_demo["target"]["id"]})
    assert run.status_code == 202
    plan = _plan(client, pid)
    assert plan["counts"]["total"] >= before + 35
    assert sum(1 for i in plan["items"] if i["feature_key"].startswith("inventory.")) == 35


# --------------------------------------------------------------------------- an assessment by a person


def test_a_person_can_say_a_feature_can_move_when_there_is_no_code_to_read(client, table_project):
    pid = table_project["id"]
    _import(client, pid)
    charger = _requirements(client, pid)["Charger list"]
    assert charger["verdict"] == "UNKNOWN"

    assert client.post(f"{API}/requirements/{charger['id']}/assessments", json={"outcome": "EQUIVALENT", "rationale": " "}).status_code == 422
    assert client.post(f"{API}/requirements/{charger['id']}/assessments",
                       json={"outcome": "UNDETERMINED", "rationale": "Not sure"}).status_code == 422  # that is not a judgement
    r = client.post(f"{API}/requirements/{charger['id']}/assessments", headers={"X-User": "pm"},
                    json={"outcome": "EQUIVALENT", "rationale": "Everything is good for Transit: checked with the team"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["outcome"] == "EQUIVALENT" and body["assessments"][0]["created_by"] == "pm"
    assert body["verdict"] == "NEEDS_WORK" and "approved" in body["verdict_reason"]  # a person still has to approve the requirement

    approved = _decide(client, charger["id"], "APPROVE_REQUIREMENT").json()
    assert approved["verdict"] == "READY"
    assert _plan(client, pid)["counts"]["verdicts"]["READY"] == 1

    worse = client.post(f"{API}/requirements/{charger['id']}/assessments",
                        json={"outcome": "PARTIAL", "rationale": "Home still needs input"}).json()
    assert worse["verdict"] == "NEEDS_WORK" and len(worse["assessments"]) == 2
    assert [a["superseded_by"] is None for a in worse["assessments"]] == [True, False]  # the newest counts, the older stays
    assert [d["decision"] for d in worse["decisions"] if d["decision"] != "SET_OWNER"][:3] == [
        "ASSESSMENT_RECORDED", "APPROVE_REQUIREMENT", "ASSESSMENT_RECORDED"]  # the whole story, newest first


def test_recording_an_assessment_and_importing_are_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    req = client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    body = {"outcome": "EQUIVALENT", "rationale": "Checked"}
    refused = client.post(f"{API}/requirements/{req['id']}/assessments", headers=ordinary, json=body)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.post(f"{API}/requirements/{req['id']}/assessments", headers=expert, json=body).status_code == 201

    table = {"table": "Name,Domain\nSomething new,Pools\n"}
    assert client.post(f"{API}/projects/{project['id']}/inventory", headers=ordinary, json=table).status_code == 403
    # reading a table to see what it would do changes nothing, so anybody may
    assert client.post(f"{API}/projects/{project['id']}/inventory", headers=ordinary, json={**table, "dry_run": True}).status_code == 200
    assert client.post(f"{API}/projects/{project['id']}/inventory", headers=expert, json=table).status_code == 200
