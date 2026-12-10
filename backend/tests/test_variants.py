"""Variants of a requirement: Transit, Home and Workplace each answered on their own, and the feature as the worst of them."""

from mip.models import Question, Variant
from mip.services.verdict import variant_verdict, verdict_for
from tests.test_inventory import _import, _plan, _requirements, table_project  # noqa: F401 - fixture
from tests.test_questions import _decide
from tests.test_roles import (EXPERT, ORDINARY, fetched_keys, headers, make_token, project, signed_in)  # noqa: F401 - fixtures
from tests.test_verdict import _req

API = "/api/v1"
TABLE = "Name,Domain,Owner\nCharger list,Chargers after reverting,Sparks?\nCreate a charger,Chargers after reverting,Sparks?\n"


def _v(name, outcome=None, rationale=None, id_=None):
    return Variant(id=id_ or name, name=name, outcome=outcome, rationale=rationale)


def _q(variant_id, asked_of="Homekeepers", weight="BLOCKING"):
    return Question(asked_of=asked_of, weight=weight, status="OPEN", text="?", variant_id=variant_id)


# --------------------------------------------------------------------------- the rules, without a database


def test_a_feature_can_move_only_where_every_variant_can():
    transit, home = _v("Transit", "EQUIVALENT", "Good for Transit"), _v("Home", "EQUIVALENT")
    verdict, why = verdict_for(_req(), None, None, [], [transit, home])
    assert verdict == "READY" and "Transit, Home" in why
    assert verdict_for(_req(), None, None, [], [transit, _v("Home")])[0] == "UNKNOWN"                       # one is not judged
    assert verdict_for(_req(), None, None, [], [transit, _v("Home", "PARTIAL", "Needs input")])[0] == "NEEDS_WORK"
    assert verdict_for(_req(), None, None, [], [_v("Home"), _v("Workplace", "NOT_EQUIVALENT")])[0] == "NEEDS_WORK"  # knowing it is missing is worse


def test_the_reason_names_the_variants_that_hold_it_back_and_only_those():
    _, why = verdict_for(_req(), None, None, [_q("Home")], [_v("Transit", "EQUIVALENT"), _v("Home"), _v("Workplace")])
    assert "Home: Waiting for an answer from Homekeepers" in why and "Workplace: Nobody has judged this yet" in why
    assert "Transit" not in why


def test_a_question_about_one_variant_holds_back_that_variant_only():
    transit, home = _v("Transit", "EQUIVALENT"), _v("Home", "EQUIVALENT")
    question = _q("Home")
    assert variant_verdict(home, [question])[0] == "NEEDS_WORK" and variant_verdict(transit, [question])[0] == "READY"
    assert verdict_for(_req(), None, None, [question], [transit, home])[0] == "NEEDS_WORK"
    assert verdict_for(_req(), None, None, [_q("Home", weight="LATER")], [transit, home])[0] == "READY"  # a later question holds nothing


def test_a_question_about_the_requirement_holds_back_all_of_it():
    transit = _v("Transit", "EQUIVALENT")
    verdict, why = verdict_for(_req(), None, None, [_q(None, "Worktrix")], [transit])
    assert verdict == "NEEDS_WORK" and "Worktrix" in why


def test_the_requirement_has_to_be_approved_whatever_the_variants_say():
    assert verdict_for(_req(lifecycle_state="DRAFT"), None, None, [], [_v("Transit", "EQUIVALENT")])[0] == "NEEDS_WORK"
    assert verdict_for(_req(lifecycle_state="SATISFIED"), None, None, [], [_v("Transit", "EQUIVALENT")])[0] == "READY"


def test_with_variants_the_assessment_of_the_requirement_itself_is_not_read():
    assert verdict_for(_req(), "EQUIVALENT", None, [], [_v("Home")])[0] == "UNKNOWN"
    assert verdict_for(_req(), "EQUIVALENT", None, [], [])[0] == "READY"  # without variants it is read as before


def test_blocked_and_out_of_scope_still_come_first():
    assert verdict_for(_req(blocker="Stuck"), None, None, [], [_v("Home", "EQUIVALENT")])[0] == "BLOCKED"
    assert verdict_for(_req(scope="OUT_OF_SCOPE", scope_reason="Not ours"), None, None, [], [_v("Home")])[0] == "OUT_OF_SCOPE"


# --------------------------------------------------------------------------- through the API


def _charger(client, project_id):
    _import(client, project_id, TABLE)
    return _requirements(client, project_id)["Charger list"]


def _add(client, req_id, name):
    return client.post(f"{API}/requirements/{req_id}/variants", json={"name": name}, headers={"X-User": "pm"})


def _judge(client, variant_id, outcome, rationale="Checked with the team"):
    return client.put(f"{API}/variants/{variant_id}/assessment", json={"outcome": outcome, "rationale": rationale}, headers={"X-User": "pm"})


def _detail(client, req_id):
    return client.get(f"{API}/requirements/{req_id}").json()


def test_the_story_of_the_chargers_after_reverting(client, table_project):  # noqa: F811
    pid = table_project["id"]
    charger = _charger(client, pid)
    variants = {n: _add(client, charger["id"], n).json() for n in ("Transit", "Home", "Workplace")}
    assert all(v["verdict"] == "UNKNOWN" and v["outcome"] is None for v in variants.values())

    assert _judge(client, variants["Transit"]["id"], "EQUIVALENT", "Everything is good for Transit").status_code == 200
    ask = client.post(f"{API}/requirements/{charger['id']}/questions", headers={"X-User": "pm"}, json={
        "text": "What may internal users do in the UI?", "asked_of": "Homekeepers", "variant_id": variants["Home"]["id"]})
    assert ask.status_code == 201 and ask.json()["variant_id"] == variants["Home"]["id"]
    _decide(client, charger["id"], "APPROVE_REQUIREMENT")

    d = _detail(client, charger["id"])
    assert d["verdict"] == "NEEDS_WORK"
    assert "Home: Waiting for an answer from Homekeepers" in d["verdict_reason"] and "Workplace: Nobody has judged" in d["verdict_reason"]
    assert "Transit" not in d["verdict_reason"]
    by_name = {v["name"]: v for v in d["variants"]}
    assert by_name["Transit"]["verdict"] == "READY" and by_name["Home"]["verdict"] == "NEEDS_WORK" and by_name["Workplace"]["verdict"] == "UNKNOWN"
    assert by_name["Home"]["blocking_questions"] == 1 and by_name["Transit"]["blocking_questions"] == 0

    # the exit plan says who holds it back, and which variant
    plan = _plan(client, pid)
    item = next(i for i in plan["items"] if i["feature"] == "Charger list")
    assert [(v["name"], v["verdict"]) for v in item["variants"]] == [("Transit", "READY"), ("Home", "NEEDS_WORK"), ("Workplace", "UNKNOWN")]
    waiting = {w["who"]: w for w in plan["waiting"]}
    assert waiting["Homekeepers"]["items"][0]["reason"].startswith("Home: What may internal users do")

    # the answer comes, and the other two are judged
    question = d["questions"][0]
    assert client.post(f"{API}/questions/{question['id']}/answer", json={"answer": "Read only", "source": "Call, 2026-12-09"}).status_code == 200
    assert _judge(client, variants["Home"]["id"], "EQUIVALENT_WITH_APPROVED_DEVIATIONS", "Read only is agreed").status_code == 200
    still = _detail(client, charger["id"])
    assert still["verdict"] == "UNKNOWN" and "Workplace" in still["verdict_reason"]
    assert _judge(client, variants["Workplace"]["id"], "EQUIVALENT").status_code == 200
    done = _detail(client, charger["id"])
    assert done["verdict"] == "READY" and "Transit, Home, Workplace" in done["verdict_reason"]
    assert _plan(client, pid)["counts"]["verdicts"]["READY"] == 1


def test_a_variant_needs_a_name_and_is_not_added_twice(client, table_project):  # noqa: F811
    charger = _charger(client, table_project["id"])
    assert client.post(f"{API}/requirements/{charger['id']}/variants", json={"name": "   "}).status_code == 422
    assert _add(client, charger["id"], "Transit").status_code == 201
    again = _add(client, charger["id"], "  transit ")
    assert again.status_code == 409 and again.json()["error"]["code"] == "duplicate_variant"
    assert client.post(f"{API}/requirements/nope/variants", json={"name": "Home"}).status_code == 404


def test_a_judgement_needs_its_reasons_and_can_be_taken_back(client, table_project):  # noqa: F811
    charger = _charger(client, table_project["id"])
    v = _add(client, charger["id"], "Home").json()
    assert _judge(client, v["id"], "EQUIVALENT", " ").status_code == 422
    assert _judge(client, v["id"], "UNDETERMINED", "Not sure").status_code == 422
    assert _judge(client, v["id"], "EQUIVALENT", "Checked").json()["verdict"] == "READY"
    back = client.put(f"{API}/variants/{v['id']}/assessment", json={"outcome": None})
    assert back.status_code == 200 and back.json()["outcome"] is None and back.json()["verdict"] == "UNKNOWN"
    history = [d["decision"] for d in _detail(client, charger["id"])["decisions"]]
    assert history.count("VARIANT_ASSESSED") == 2 and history.count("VARIANT_ADDED") == 1  # nothing was overwritten


def test_a_question_has_to_be_about_a_variant_of_its_own_requirement(client, table_project):  # noqa: F811
    pid = table_project["id"]
    _import(client, pid, TABLE)
    reqs = _requirements(client, pid)
    home = _add(client, reqs["Charger list"]["id"], "Home").json()
    other = client.post(f"{API}/requirements/{reqs['Create a charger']['id']}/questions", json={
        "text": "Who?", "asked_of": "Worktrix", "variant_id": home["id"]})
    assert other.status_code == 422 and other.json()["error"]["code"] == "variant_not_of_requirement"


def test_removing_a_variant_drops_what_was_asked_about_it_only(client, table_project):  # noqa: F811
    pid = table_project["id"]
    charger = _charger(client, pid)
    home, transit = _add(client, charger["id"], "Home").json(), _add(client, charger["id"], "Transit").json()
    _judge(client, transit["id"], "EQUIVALENT")
    client.post(f"{API}/requirements/{charger['id']}/questions", json={"text": "Who?", "asked_of": "Homekeepers", "variant_id": home["id"]})
    _decide(client, charger["id"], "APPROVE_REQUIREMENT")
    assert _detail(client, charger["id"])["verdict"] == "NEEDS_WORK"

    assert client.delete(f"{API}/variants/{home['id']}", headers={"X-User": "pm"}).status_code == 204
    d = _detail(client, charger["id"])
    assert [v["name"] for v in d["variants"]] == ["Transit"] and d["verdict"] == "READY"
    q = d["questions"][0]
    assert q["status"] == "DROPPED" and "Home was removed" in q["drop_reason"] and d["open_questions"] == 0
    assert "VARIANT_REMOVED" in [x["decision"] for x in d["decisions"]]
    assert client.delete(f"{API}/variants/{home['id']}").status_code == 404


def test_the_requirement_list_carries_the_variants(client, table_project):  # noqa: F811
    pid = table_project["id"]
    charger = _charger(client, pid)
    _add(client, charger["id"], "Transit")
    listed = _requirements(client, pid)["Charger list"]
    assert [v["name"] for v in listed["variants"]] == ["Transit"]
    assert _requirements(client, pid)["Create a charger"]["variants"] == []


def test_variants_are_for_a_domain_expert(client, signed_in, project):  # noqa: F811
    req = client.get(f"{API}/projects/{project['id']}/requirements?limit=1", headers=headers(make_token())).json()["items"][0]
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    refused = client.post(f"{API}/requirements/{req['id']}/variants", headers=ordinary, json={"name": "Home"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    v = client.post(f"{API}/requirements/{req['id']}/variants", headers=expert, json={"name": "Home"})
    assert v.status_code == 201
    vid = v.json()["id"]
    assert client.put(f"{API}/variants/{vid}/assessment", headers=ordinary, json={"outcome": "EQUIVALENT", "rationale": "x"}).status_code == 403
    assert client.delete(f"{API}/variants/{vid}", headers=ordinary).status_code == 403
    assert client.put(f"{API}/variants/{vid}/assessment", headers=expert, json={"outcome": "EQUIVALENT", "rationale": "x"}).status_code == 200
    assert client.delete(f"{API}/variants/{vid}", headers=expert).status_code == 204
    # asking a question about a variant is open to anybody, like any question
    again = client.post(f"{API}/requirements/{req['id']}/variants", headers=expert, json={"name": "Work"}).json()
    ask = client.post(f"{API}/requirements/{req['id']}/questions", headers=ordinary,
                      json={"text": "Who?", "asked_of": "Worktrix", "variant_id": again["id"]})
    assert ask.status_code == 201
