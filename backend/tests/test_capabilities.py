"""Capabilities that follow the meaning: merged and renamed by a person, and put together by an accepted mapping."""

from tests.test_decision_carry import _decide, _mapping, _reanalyse
from tests.test_declared import TABLE
from tests.test_inventory import _import, table_project  # noqa: F401 - fixture
from tests.test_exit_plan import _plan
from tests.test_roles import EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in  # noqa: F401 - fixtures

API = "/api/v1"
EXPERT_H = {"X-User": "expert"}


def _caps(client, pid):
    return {c["name"]: c for c in client.get(f"{API}/projects/{pid}/areas").json()["items"]}


def _features(client, app_id):
    return client.get(f"{API}/applications/{app_id}/features?limit=500").json()["items"]


def _areas(client, pid):
    return {g["name"] for g in _plan(client, pid)["groups"]}


def test_every_capability_is_listed_with_what_it_holds(client, fresh_demo):
    caps = _caps(client, fresh_demo["project"]["id"])
    assert "Customer Management" in caps and caps["Customer Management"]["requirements"] > 0
    assert caps["Customer Management"]["features_source"] > 0 and caps["Customer Management"]["aliases"] == []


def test_two_capabilities_put_together_become_one_area_and_the_old_name_leads_there(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    caps = _caps(client, pid)
    keep, gone = caps["Customer Management"], caps["Order Management"]
    before = _areas(client, pid)
    r = client.post(f"{API}/capabilities/{gone['id']}/merge", json={"into": keep["id"]}, headers=EXPERT_H)
    assert r.status_code == 200, r.text
    merged = r.json()
    assert merged["aliases"] == ["Order Management"]
    assert merged["features_source"] == keep["features_source"] + gone["features_source"]
    assert merged["requirements"] == keep["requirements"] + gone["requirements"]
    assert _areas(client, pid) == before - {"Order Management"} and "Order Management" not in _caps(client, pid)

    _reanalyse(client, fresh_demo)  # the scan says Order Management again; it leads to the capability that was kept
    assert "Order Management" not in _caps(client, pid) and "Order Management" not in _areas(client, pid)
    assert "Customer Management" in _areas(client, pid)
    texts = {f["business_capability"] for f in _features(client, fresh_demo["source"]["id"])}
    assert "Order Management" not in texts


def test_a_capability_cannot_be_put_into_itself(client, fresh_demo):
    c = _caps(client, fresh_demo["project"]["id"])["Customer Management"]
    r = client.post(f"{API}/capabilities/{c['id']}/merge", json={"into": c["id"]}, headers=EXPERT_H)
    assert r.status_code == 422 and r.json()["error"]["code"] == "same_capability"


def test_a_new_name_keeps_the_old_one_as_an_alias_and_a_taken_name_is_refused(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    caps = _caps(client, pid)
    taken = client.patch(f"{API}/capabilities/{caps['Report Management']['id']}", json={"name": "Customer Management"}, headers=EXPERT_H)
    assert taken.status_code == 409 and taken.json()["error"]["code"] == "name_taken"
    r = client.patch(f"{API}/capabilities/{caps['Report Management']['id']}", json={"name": "Reporting"}, headers=EXPERT_H)
    assert r.status_code == 200 and r.json()["name"] == "Reporting" and r.json()["aliases"] == ["Report Management"]
    _reanalyse(client, fresh_demo)
    names = set(_caps(client, pid))
    assert "Reporting" in names and "Report Management" not in names
    assert "Reporting" in _areas(client, pid)


def test_an_accepted_mapping_puts_the_features_of_a_into_the_capability_of_the_feature_of_b(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    m = _mapping(client, pid)
    target = m["candidates"][0]["feature"]
    other = next(f for f in _features(client, fresh_demo["target"]["id"]) if f["id"] == target["id"])["business_capability"]
    assert other != "Customer Management"
    _decide(client, m["id"])
    after = next(f for f in _features(client, fresh_demo["target"]["id"]) if f["id"] == target["id"])
    assert after["business_capability"] == "Customer Management"
    assert other in _caps(client, pid)["Customer Management"]["aliases"]
    assert _caps(client, pid)["Customer Management"]["features_target"] >= 1
    _reanalyse(client, fresh_demo)  # the scan names the feature of A by its resource again; the alias brings it back
    again = next(f for f in _features(client, fresh_demo["target"]["id"]) if f["key"] == after["key"])
    assert again["business_capability"] == "Customer Management"


def test_merging_and_renaming_are_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    from mip.db import SessionLocal
    from mip.models import BusinessCapability

    with SessionLocal() as db:
        a, b = (BusinessCapability(project_id=project["id"], name=n) for n in ("Alpha", "Beta"))
        db.add_all([a, b])
        db.commit()
        a_id, b_id = a.id, b.id
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    assert client.get(f"{API}/projects/{project['id']}/areas", headers=ordinary).status_code == 200  # anybody reads
    for call in (lambda h: client.patch(f"{API}/capabilities/{a_id}", json={"name": "Other"}, headers=h),
                 lambda h: client.post(f"{API}/capabilities/{a_id}/merge", json={"into": b_id}, headers=h)):
        refused = call(ordinary)
        assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.patch(f"{API}/capabilities/{a_id}", json={"name": "Other"}, headers=expert).status_code == 200
    merged = client.post(f"{API}/capabilities/{a_id}/merge", json={"into": b_id}, headers=expert)
    assert merged.status_code == 200 and merged.json()["aliases"] == ["Alpha", "Other"]


def test_the_plain_list_of_names_the_filters_use_is_still_there(client, fresh_demo):
    """The Features and Mapping pages fill their Area filter from this; a different shape here breaks both pages."""
    names = client.get(f"{API}/projects/{fresh_demo['project']['id']}/capabilities").json()
    assert isinstance(names, list) and names and all(isinstance(n, str) for n in names)
    assert "Customer Management" in names

def test_a_capability_says_why_its_features_are_in_it(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    caps = _caps(client, pid)
    assert set(caps["Customer Management"]["membership"]) == {"NAME"}  # nobody has said anything yet: the names the scan gave
    m = _mapping(client, pid)
    _decide(client, m["id"])
    assert _caps(client, pid)["Customer Management"]["membership"].get("MAPPING", 0) >= 1


def test_what_a_person_or_a_mapping_said_is_not_overwritten_by_the_next_scan(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    caps = _caps(client, pid)
    client.post(f"{API}/capabilities/{caps['Order Management']['id']}/merge", json={"into": caps["Customer Management"]["id"]}, headers=EXPERT_H)
    _decide(client, _mapping(client, pid)["id"])
    before = _caps(client, pid)["Customer Management"]["membership"]
    assert before.get("PERSON", 0) == caps["Order Management"]["features_source"] and before.get("MAPPING", 0) >= 1
    _reanalyse(client, fresh_demo)
    after = _caps(client, pid)["Customer Management"]["membership"]
    # a scan adds what it finds by name (the features of A that carry the name now find the capability), and takes nothing away
    assert after["PERSON"] == before["PERSON"] and after["MAPPING"] == before["MAPPING"] and after["NAME"] >= before["NAME"]


def test_a_correction_of_the_group_by_a_person_is_a_person_and_an_import_is_a_table(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    items = client.get(f"{API}/projects/{pid}/areas").json()["items"]
    assert items and all(set(c["membership"]) == {"TABLE"} for c in items)
    reqs = client.get(f"{API}/projects/{pid}/requirements?limit=100").json()["items"]
    charger = next(r for r in reqs if r["feature"]["name"] == "Charger list")
    assert client.patch(f"{API}/features/{charger['feature']['id']}", json={"business_capability": "Access"}, headers=EXPERT_H).status_code == 200
    after = {c["name"]: c for c in client.get(f"{API}/projects/{pid}/areas").json()["items"]}
    assert after["Access"]["membership"].get("PERSON") == 1
