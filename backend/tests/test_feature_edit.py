"""Correcting a feature: its name, its group and its kind, by a domain expert, and kept when the table is imported again."""

from tests.test_inventory import EXAMPLE, _import, _plan, _requirements, table_project  # noqa: F401 - fixture
from tests.test_roles import EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in  # noqa: F401 - fixtures

API = "/api/v1"
TABLE = "Name,Domain,Owner\nChargr list,Chargers,Sparks?\nCreate a charger,Chargers,Worktrix\n"


def _feature(client, req):
    return req["feature"]["id"]


def _patch(client, feature_id, **body):
    return client.patch(f"{API}/features/{feature_id}", json=body, headers={"X-User": "pm"})


def test_a_typo_in_the_table_is_corrected_on_the_feature(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    row = _requirements(client, pid)["Chargr list"]
    assert row["feature_manual"] is True and row["feature_kind"] == "OTHER"
    r = _patch(client, _feature(client, row), name="  Charger   list ")
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Charger list"

    after = _requirements(client, pid)
    assert "Chargr list" not in after and after["Charger list"]["id"] == row["id"]  # the same requirement, with its history
    history = client.get(f"{API}/requirements/{row['id']}").json()["decisions"]
    edit = next(d for d in history if d["decision"] == "FEATURE_EDITED")
    assert edit["comment"] == "name: Chargr list -> Charger list" and edit["reviewer"] == "pm"


def test_a_feature_can_be_moved_to_another_group_or_out_of_every_group(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    row = _requirements(client, pid)["Chargr list"]
    before = {g["name"]: g["in_scope"] for g in _plan(client, pid)["groups"]}
    assert before == {"Chargers": 2}

    assert _patch(client, _feature(client, row), business_capability="Charger views").status_code == 200
    after = {g["name"]: g["in_scope"] for g in _plan(client, pid)["groups"]}
    assert after == {"Chargers": 1, "Charger views": 1}
    assert _requirements(client, pid)["Chargr list"]["capability"] == "Charger views"

    assert _patch(client, _feature(client, row), business_capability="  ").status_code == 200  # no group at all
    assert _requirements(client, pid)["Chargr list"]["capability"] is None
    assert {g["name"] for g in _plan(client, pid)["groups"]} == {"Chargers", None}


def test_the_kind_of_a_feature_is_set_and_checked(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    row = _requirements(client, pid)["Chargr list"]
    assert _patch(client, _feature(client, row), kind="VIEW").json()["kind"] == "VIEW"
    assert _requirements(client, pid)["Chargr list"]["feature_kind"] == "VIEW"
    bad = _patch(client, _feature(client, row), kind="SCREEN")
    assert bad.status_code == 422
    assert next(i for i in _plan(client, pid)["items"] if i["feature"] == "Chargr list")["kind"] == "VIEW"


def test_a_correction_needs_a_name_when_the_name_is_given(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    row = _requirements(client, pid)["Chargr list"]
    assert _patch(client, _feature(client, row), name="   ").status_code == 422
    assert _patch(client, _feature(client, row), name=None).status_code == 422
    assert _requirements(client, pid)["Chargr list"]["feature"]["name"] == "Chargr list"  # nothing was changed
    assert client.patch(f"{API}/features/nope", json={"name": "X"}).status_code == 404


def test_importing_the_table_again_does_not_undo_what_a_person_corrected(client, table_project):  # noqa: F811
    pid = table_project["id"]
    with_kind = "Name,Domain,Owner,Kind\nChargr list,Chargers,Sparks?,process\nCreate a charger,Chargers,Worktrix,process\n"
    _import(client, pid, with_kind)
    row = _requirements(client, pid)["Chargr list"]
    fid = _feature(client, row)
    _patch(client, fid, name="Charger list")
    _patch(client, fid, business_capability="Charger views")
    _patch(client, fid, kind="VIEW")

    again = _import(client, pid, with_kind.replace("Create a charger,Chargers,Worktrix,process", "Create a charger,Chargers,Worktrix,view"))
    assert again.json()["created"] == 0 and again.json()["updated"] == 2   # found by their keys, not made again
    kept = _requirements(client, pid)
    assert kept["Charger list"]["id"] == row["id"] and kept["Charger list"]["capability"] == "Charger views"
    assert kept["Charger list"]["feature_kind"] == "VIEW"          # the table says process; a person said view
    assert kept["Create a charger"]["feature_kind"] == "VIEW"      # nobody corrected this one: it follows the table


def test_the_name_and_group_of_a_feature_found_in_the_code_cannot_be_corrected_but_its_kind_can(client, fresh_demo):  # noqa: F811
    pid = fresh_demo["project"]["id"]
    row = _requirements(client, pid)["Customer — export"]
    fid = _feature(client, row)
    refused = _patch(client, fid, name="Export")
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "found_in_code"
    assert _patch(client, fid, business_capability="Reports").status_code == 409
    assert _patch(client, fid, kind="PROCESS").status_code == 200
    assert _requirements(client, pid)["Customer — export"]["feature_kind"] == "PROCESS"


def test_correcting_a_feature_is_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    req = client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]
    fid = req["feature"]["id"]
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    refused = client.patch(f"{API}/features/{fid}", headers=ordinary, json={"kind": "VIEW"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.patch(f"{API}/features/{fid}", headers=expert, json={"kind": "VIEW"}).status_code == 200
