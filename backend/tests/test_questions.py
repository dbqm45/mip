"""Open questions on requirements, and who owns a requirement: both shape the verdict and are kept in the history."""

import pytest

from mip.models import Question
from mip.services.verdict import is_classified, verdict_for
from tests.test_roles import (EXPERT, ORDINARY, _requirement, fetched_keys, headers, make_token,  # noqa: F401 - fixtures
                              project, signed_in)
from tests.test_verdict import _decide, _readiness, _req, _requirements

API = "/api/v1"


def _ask(client, req_id, **body):
    return client.post(f"{API}/requirements/{req_id}/questions", json={
        "text": "Who may edit a Home pool?", "asked_of": "Homekeepers", **body}, headers={"X-User": "pm"})


def _detail(client, req_id):
    return client.get(f"{API}/requirements/{req_id}").json()


def _ready(client, pid):
    """A requirement that reads READY: retired on purpose by a person."""
    req = _requirements(client, pid)["customer.history"]
    assert _decide(client, req["id"], "RETIRE_BY_DESIGN", comment="Replaced by the audit log", impact="None").json()["verdict"] == "READY"
    return req


# --------------------------------------------------------------------------- the verdict reads the questions


def _q(asked_of, weight="BLOCKING"):
    return Question(asked_of=asked_of, weight=weight, status="OPEN", text="?")


def test_only_a_blocking_question_holds_a_feature_back():
    verdict, why = verdict_for(_req(), "EQUIVALENT", None, [_q("Homekeepers")])
    assert verdict == "NEEDS_WORK" and "Homekeepers" in why
    assert verdict_for(_req(), "EQUIVALENT", None, [_q("Homekeepers", "LATER")])[0] == "READY"


def test_the_reason_names_everybody_awaited_once_and_how_many_questions():
    _, why = verdict_for(_req(), "EQUIVALENT", None, [_q("Worktrix"), _q("Homekeepers"), _q("Worktrix")])
    assert why == "Waiting for an answer from Homekeepers, Worktrix (3 open questions)."


def test_a_blocked_or_out_of_scope_feature_stays_so_with_questions():
    assert verdict_for(_req(blocker="Stuck"), "EQUIVALENT", None, [_q("X")])[0] == "BLOCKED"
    assert verdict_for(_req(scope="OUT_OF_SCOPE", scope_reason="Not ours"), "EQUIVALENT", None, [_q("X")])[0] == "OUT_OF_SCOPE"


def test_a_feature_that_needs_work_needs_an_owner_to_count_as_classified():
    assert not is_classified(_req(sunset_blocker="NO"), "NEEDS_WORK")
    assert is_classified(_req(sunset_blocker="NO", owner_team="Sparks", owner_certainty="PROBABLE"), "NEEDS_WORK")


# --------------------------------------------------------------------------- asking, answering, dropping


def test_a_blocking_question_makes_a_ready_feature_wait_and_the_answer_releases_it(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _ready(client, pid)
    r = _ask(client, req["id"], due="2026-12-20T00:00:00Z", external_ref="EVO-441")
    assert r.status_code == 201, r.text
    q = r.json()
    assert q["status"] == "OPEN" and q["weight"] == "BLOCKING" and q["created_by"] == "pm" and q["external_ref"] == "EVO-441"

    waiting = _detail(client, req["id"])
    assert waiting["verdict"] == "NEEDS_WORK" and "Homekeepers" in waiting["verdict_reason"]
    assert waiting["open_questions"] == 1 and waiting["blocking_questions"] == 1

    assert client.post(f"{API}/questions/{q['id']}/answer", json={"answer": "Internal users only", "source": ""}).status_code == 422
    done = client.post(f"{API}/questions/{q['id']}/answer", headers={"X-User": "hk-lead"},
                       json={"answer": "Internal users only", "source": "Call with Homekeepers, 2026-12-09"})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["status"] == "ANSWERED" and body["answered_by"] == "hk-lead" and body["answer_source"].startswith("Call with")

    after = _detail(client, req["id"])
    assert after["verdict"] == "READY" and after["open_questions"] == 0
    assert [d["decision"] for d in after["decisions"][:2]] == ["QUESTION_ANSWERED", "QUESTION_ASKED"]  # the history tells the story
    assert [x["status"] for x in after["questions"]] == ["ANSWERED"]
    assert client.post(f"{API}/questions/{q['id']}/answer", json={"answer": "Again", "source": "x"}).status_code == 409


def test_a_later_question_is_shown_but_does_not_change_the_verdict(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _ready(client, pid)
    assert _ask(client, req["id"], weight="LATER").status_code == 201
    after = _detail(client, req["id"])
    assert after["verdict"] == "READY" and after["open_questions"] == 1 and after["blocking_questions"] == 0


def test_a_question_needs_text_and_an_addressee(client, fresh_demo):
    req = _requirements(client, fresh_demo["project"]["id"])["customer.export"]
    assert client.post(f"{API}/requirements/{req['id']}/questions", json={"text": "  ", "asked_of": "X"}).status_code == 422
    assert client.post(f"{API}/requirements/{req['id']}/questions", json={"text": "Why?", "asked_of": "  "}).status_code == 422
    assert _ask(client, req["id"], gap_id="00000000-0000-0000-0000-000000000000").status_code == 422  # not a gap of this requirement
    assert client.post(f"{API}/requirements/nope/questions", json={"text": "Why?", "asked_of": "X"}).status_code == 404


def test_dropping_a_question_needs_a_reason_and_lifts_what_it_held_back(client, fresh_demo):
    req = _ready(client, fresh_demo["project"]["id"])
    q = _ask(client, req["id"]).json()
    assert client.post(f"{API}/questions/{q['id']}/drop", json={"reason": " "}).status_code == 422
    r = client.post(f"{API}/questions/{q['id']}/drop", json={"reason": "Decided in the meeting"})
    assert r.status_code == 200 and r.json()["status"] == "DROPPED" and r.json()["drop_reason"] == "Decided in the meeting"
    assert _detail(client, req["id"])["verdict"] == "READY"
    assert client.post(f"{API}/questions/{q['id']}/drop", json={"reason": "Again"}).status_code == 409


def test_the_questions_of_a_project_can_be_listed_by_who_is_asked(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    reqs = _requirements(client, pid)
    a, b = reqs["customer.export"], reqs["customer.history"]
    _ask(client, a["id"], asked_of="Homekeepers")
    _ask(client, b["id"], asked_of="Worktrix", weight="LATER")
    everything = client.get(f"{API}/projects/{pid}/questions").json()
    assert everything["total"] == 2
    only = client.get(f"{API}/projects/{pid}/questions?status=OPEN&asked_of=worktrix").json()  # not case sensitive
    assert [q["asked_of"] for q in only["items"]] == ["Worktrix"]
    assert client.get(f"{API}/projects/{pid}/questions?weight=BLOCKING").json()["total"] == 1


def test_the_requirement_list_counts_open_questions(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _requirements(client, pid)["customer.export"]
    _ask(client, req["id"])
    _ask(client, req["id"], weight="LATER")
    listed = _requirements(client, pid)["customer.export"]
    assert listed["open_questions"] == 2 and listed["blocking_questions"] == 1


# --------------------------------------------------------------------------- the queue


def test_a_requirement_waiting_for_an_answer_is_in_the_queue_and_one_left_out_of_scope_is_not(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    other = _requirements(client, pid)["customer.details"]
    _decide(client, other["id"], "APPROVE_REQUIREMENT")
    _ask(client, other["id"], text="Is the address history needed?", asked_of="Worktrix")

    queue = client.get(f"{API}/projects/{pid}/decision-queue").json()
    waiting = [i for i in queue["items"] if i["kind"] == "question"]
    assert [i["feature_key"] for i in waiting] == ["customer.details"]
    assert "Worktrix" in waiting[0]["reason"] and "Is the address history needed?" in waiting[0]["reason"]
    assert queue["counts"]["question"] == 1

    # left out of scope: nobody is asked to decide on it any more
    drafts = {i["feature_key"] for i in queue["items"]}
    assert "customer.export" in drafts
    _decide(client, _requirements(client, pid)["customer.export"]["id"], "MARK_OUT_OF_SCOPE", comment="Not ours")
    after = {i["feature_key"] for i in client.get(f"{API}/projects/{pid}/decision-queue").json()["items"]}
    assert "customer.export" not in after


# --------------------------------------------------------------------------- the owner


def test_an_owner_needs_a_team_and_an_honest_certainty(client, fresh_demo):
    req = _requirements(client, fresh_demo["project"]["id"])["customer.export"]
    assert req["owner_team"] is None and req["owner_certainty"] == "UNKNOWN" and req["owner_source"] is None
    assert _decide(client, req["id"], "SET_OWNER").status_code == 422
    assert _decide(client, req["id"], "SET_OWNER", owner_team="Sparks").status_code == 422             # how sure?
    assert _decide(client, req["id"], "SET_OWNER", owner_team="Sparks", owner_certainty="UNKNOWN").status_code == 422
    assert _decide(client, req["id"], "SET_OWNER", owner_team="  ", owner_certainty="CONFIRMED").status_code == 422

    r = _decide(client, req["id"], "SET_OWNER", owner_team="Sparks", owner_certainty="PROBABLE", comment="Marked 'Sparks?' in the table")
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["owner_team"], body["owner_certainty"], body["owner_source"]) == ("Sparks", "PROBABLE", "MANUAL")
    assert body["decisions"][0]["decision"] == "SET_OWNER" and body["decisions"][0]["value"] == "PROBABLE"
    assert "Sparks" in body["decisions"][0]["comment"] and "table" in body["decisions"][0]["comment"]

    changed = _decide(client, req["id"], "SET_OWNER", owner_team="Reimbusters", owner_certainty="CONFIRMED").json()
    assert (changed["owner_team"], changed["owner_certainty"]) == ("Reimbusters", "CONFIRMED")
    assert [d["decision"] for d in changed["decisions"][:2]] == ["SET_OWNER", "SET_OWNER"]  # the first one is still in the history


def test_the_inventory_counts_a_named_owner_even_when_only_probable(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    req = _requirements(client, pid)["customer.export"]
    _decide(client, req["id"], "SET_SUNSET_BLOCKER", sunset_blocker="NO", comment="Nobody uses it")
    assert _readiness(client, pid)["inventory_classified"]["detail"].startswith("0 of ")
    _decide(client, req["id"], "SET_OWNER", owner_team="Sparks", owner_certainty="PROBABLE")
    assert _readiness(client, pid)["inventory_classified"]["detail"].startswith("1 of ")


# --------------------------------------------------------------------------- who may


def test_anybody_signed_in_may_ask_and_answer_but_dropping_needs_the_role(client, signed_in, project):  # noqa: F811
    req = _requirement(client, project)
    ordinary, expert = headers(make_token(ORDINARY)), headers(make_token(EXPERT))
    q = client.post(f"{API}/requirements/{req['id']}/questions", headers=ordinary,
                    json={"text": "Who decides?", "asked_of": "Worktrix"})
    assert q.status_code == 201, q.text
    qid = q.json()["id"]
    refused = client.post(f"{API}/questions/{qid}/drop", headers=ordinary, json={"reason": "Not needed"})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "role_required"
    assert client.get(f"{API}/requirements/{req['id']}", headers=ordinary).json()["open_questions"] == 1  # nothing changed
    answered = client.post(f"{API}/questions/{qid}/answer", headers=ordinary, json={"answer": "The PM", "source": "Slack"})
    assert answered.status_code == 200
    second = client.post(f"{API}/requirements/{req['id']}/questions", headers=ordinary, json={"text": "Again?", "asked_of": "X"}).json()
    assert client.post(f"{API}/questions/{second['id']}/drop", headers=expert, json={"reason": "Answered elsewhere"}).status_code == 200


@pytest.mark.parametrize("path", ["/questions/nope/answer", "/questions/nope/drop"])
def test_an_unknown_question_is_not_found(client, path):
    assert client.post(f"{API}{path}", json={"answer": "x", "source": "y", "reason": "z"}).status_code == 404
