"""An area of the exit plan says whether its scope can be committed to: it is known what is in it."""

from mip.services.exit_plan import commit_state

API = "/api/v1"


def _g(**kw):
    return {"not_assessed": 0, "without_owner": 0, **kw}


def test_an_area_is_ready_to_commit_when_nothing_in_it_is_unknown():
    assert commit_state(_g()) == {"ready_to_commit": True, "commit_blockers": []}


def test_an_area_says_what_keeps_it_from_being_committed_to():
    s = commit_state(_g(not_assessed=2, without_owner=1))
    assert s["ready_to_commit"] is False and s["commit_blockers"] == ["2 not assessed yet", "1 with work and no owner"]


def test_every_area_of_the_plan_carries_it(client, fresh_demo):
    plan = client.get(f"{API}/projects/{fresh_demo['project']['id']}/exit-plan").json()
    assert plan["groups"] and all("ready_to_commit" in g and isinstance(g["commit_blockers"], list) for g in plan["groups"])
    assert all(g["ready_to_commit"] == (not g["commit_blockers"]) for g in plan["groups"])
