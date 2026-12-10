"""The same request to a model is not made, or paid for, twice."""


import anthropic
import httpx2
import pytest

from mip.agents import llm
from tests.test_llm_mapping import FakeClaude

API = "/api/v1"


def _analyse(client, demo, sdk):
    mp = pytest.MonkeyPatch()
    mp.setattr(llm, "make_judge", lambda provider="anthropic": llm.AnthropicJudge(client=sdk))
    try:
        r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json={
            "source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"], "mapping_provider": "anthropic"})
    finally:
        mp.undo()
    assert r.status_code == 202, r.text
    run = client.get(f"{API}/analyses/{r.json()['analysis_id']}").json()
    assert run["status"] == "COMPLETED", run["error"]
    return run


def _sdk(fake):
    return anthropic.Anthropic(api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(fake.handler)))


def test_a_second_analysis_of_the_same_code_asks_the_model_nothing(client, fresh_demo):
    fake = FakeClaude()
    sdk = _sdk(fake)
    first = _analyse(client, fresh_demo, sdk)
    made = len(fake.requests)
    assert made > 0 and first["summary"]["llm"]["calls"] == made

    second = _analyse(client, fresh_demo, sdk)
    answered = [r for r in fake.requests[made:]]
    # a feature the model refused is not answered (nothing to keep): it is asked again; everything it answered is not
    refused = sum(1 for r in fake.requests[:made] if "customer.history" in r["messages"][0]["content"])
    assert len(answered) == refused
    assert second["summary"]["llm"]["reused"] == made - refused
    assert second["summary"]["llm"]["calls"] == refused
    assert second["summary"]["llm"]["cost_usd"] < first["summary"]["llm"]["cost_usd"]


def test_the_register_says_which_answers_were_taken_from_where_and_what_they_cost(client, fresh_demo):
    fake = FakeClaude()
    sdk = _sdk(fake)
    first = _analyse(client, fresh_demo, sdk)
    second = _analyse(client, fresh_demo, sdk)
    pid = fresh_demo["project"]["id"]
    rows = client.get(f"{API}/projects/{pid}/ai-calls?analysis_id={second['id']}&limit=200").json()["items"]
    reused = [r for r in rows if r["reused_from"]]
    assert reused and all(r["cost_usd"] == 0 and r["input_tokens"] == 0 for r in reused)
    originals = {r["id"] for r in client.get(f"{API}/projects/{pid}/ai-calls?analysis_id={first['id']}&limit=200").json()["items"]}
    assert all(r["reused_from"] in originals for r in reused)  # each points at the request that was really made


def test_a_changed_request_is_a_new_request(client, fresh_demo):
    fake = FakeClaude()
    sdk = _sdk(fake)
    _analyse(client, fresh_demo, sdk)
    made = len(fake.requests)
    from mip.db import SessionLocal
    from mip.models import AiCall

    with SessionLocal() as db:  # as if the prompt of the application had changed since
        for c in db.query(AiCall).filter(AiCall.project_id == fresh_demo["project"]["id"]):
            c.prompt_version = "sm-llm-0.9"
        db.commit()
    _analyse(client, fresh_demo, sdk)
    assert len(fake.requests) == made * 2  # nothing of the old version may be reused


def test_the_demo_model_is_not_cached(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    for _ in range(2):
        r = client.post(f"{API}/projects/{pid}/analyses", json={
            "source_application_id": fresh_demo["source"]["id"], "target_application_id": fresh_demo["target"]["id"], "mapping_provider": "demo"})
        assert r.status_code == 202
    rows = client.get(f"{API}/projects/{pid}/ai-calls?limit=200").json()["items"]
    assert rows and not any(r["reused_from"] for r in rows)
