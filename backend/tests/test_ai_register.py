"""What was sent to a language model and what it cost; the limits of an analysis and of a month."""

from dataclasses import replace
from types import SimpleNamespace as NS

from mip.agents import llm
from mip.config import settings as real_settings
from mip.db import SessionLocal
from mip.models import AiCall
from mip.services import ai_register
from tests.test_closure import _close

API = "/api/v1"


def _with_a_model(client, demo):
    """An analysis in which the (demo) language model judges the mappings: the demo project of the tests is made without one."""
    r = client.post(f"{API}/projects/{demo['project']['id']}/analyses", json={
        "source_application_id": demo["source"]["id"], "target_application_id": demo["target"]["id"], "mapping_provider": "demo"})
    assert r.status_code == 202, r.text


def _calls(client, pid):
    return client.get(f"{API}/projects/{pid}/ai-calls?limit=200").json()


def test_every_request_to_the_model_is_written_down_as_it_was_sent(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    assert _calls(client, pid)["total"] == 0  # a heuristic analysis sends nothing
    _with_a_model(client, fresh_demo)
    body = _calls(client, pid)
    assert body["total"] > 0 and body["cost_usd"] == 0  # the demo judge has no price
    one = body["items"][0]
    assert one["provider"] == "demo" and one["model"] == llm.DEMO_MODEL and one["prompt_version"] == llm.LLM_PROMPT_VERSION
    assert len(one["prompt_sha256"]) == 64 and one["prompt_chars"] > 0 and one["files"] and one["candidates"]
    detail = client.get(f"{API}/ai-calls/{one['id']}").json()
    assert detail["prompt"] and len(detail["prompt"]) == min(detail["prompt_chars"], 30_000)


def test_the_list_can_be_narrowed_to_one_analysis(client, fresh_demo):
    pid = fresh_demo["project"]["id"]
    _with_a_model(client, fresh_demo)
    run = client.get(f"{API}/projects/{pid}/analyses").json()[0]
    assert _calls(client, pid)["total"] == client.get(f"{API}/projects/{pid}/ai-calls?analysis_id={run['id']}").json()["total"]
    assert client.get(f"{API}/projects/{pid}/ai-calls?analysis_id=none").json()["total"] == 0


def test_closing_a_migration_removes_the_text_and_keeps_the_account(client, fresh_demo):
    p = fresh_demo["project"]
    _with_a_model(client, fresh_demo)
    before = _calls(client, p["id"])
    assert _close(client, p["id"], p["name"]).json()["removed"]["ai_prompts"] == before["total"]
    after = _calls(client, p["id"])
    assert after["total"] == before["total"] and all(c["prompt_removed"] for c in after["items"])
    assert client.get(f"{API}/ai-calls/{after['items'][0]['id']}").json()["prompt"] is None


def test_the_month_adds_up_and_the_alert_is_at_eighty_percent(client, fresh_demo, monkeypatch):
    pid = fresh_demo["project"]["id"]
    with SessionLocal() as db:
        db.add(AiCall(project_id=pid, provider="anthropic", model="m", prompt_sha256="0" * 64, prompt_chars=1, cost_usd=8.0))
        db.commit()
    assert client.get(f"{API}/ai/spend").json()["alert"] is False  # no limit set: nothing to alert about
    monkeypatch.setattr(ai_register, "settings", replace(real_settings, llm_month_budget_usd=10.0))
    s = client.get(f"{API}/ai/spend").json()
    assert s["spent_usd"] >= 8.0 and s["month_budget_usd"] == 10.0 and s["alert"] is True and s["exhausted"] is False
    monkeypatch.setattr(ai_register, "settings", replace(real_settings, llm_month_budget_usd=100.0))
    assert client.get(f"{API}/ai/spend").json()["alert"] is False
    monkeypatch.setattr(ai_register, "settings", replace(real_settings, llm_month_budget_usd=5.0))
    assert client.get(f"{API}/ai/spend").json()["exhausted"] is True


def _judge(monkeypatch, run=0.0, month=0.0, spent_month=0.0):
    monkeypatch.setattr(llm, "settings", replace(real_settings, llm_run_budget_usd=run, llm_month_budget_usd=month, llm_max_calls=1000))
    j = llm.AnthropicJudge(client=NS(), month_spent=spent_month)
    return j


def test_no_call_is_made_once_the_budget_of_an_analysis_is_used(monkeypatch):
    j = _judge(monkeypatch, run=1.0)
    assert j._over_budget() is None
    j.spent = 1.0
    assert "budget of this analysis ($1) is used up" in j._over_budget()
    res = j.judge({"id": "s", "key": "k"}, [], ["API"])
    assert res.judgement is None and "budget of this analysis" in res.error  # refused before any request: the client was never asked


def test_no_call_is_made_once_the_budget_of_the_month_is_used(monkeypatch):
    j = _judge(monkeypatch, month=10.0, spent_month=9.5)
    assert j._over_budget() is None
    j.spent = 0.5
    assert "budget of this month ($10) is used up" in j._over_budget()


def test_without_limits_nothing_is_refused(monkeypatch):
    j = _judge(monkeypatch)
    j.spent, j.month_spent = 1e6, 1e6
    assert j._over_budget() is None

def test_a_secret_in_the_code_is_not_in_what_was_sent(client, tmp_path):
    from tests.test_codeowners import _project

    p, apps, source = _project(client, tmp_path, None)
    controller = next(source.rglob("CustomerController.java"))
    secret = "sk-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123"
    lines = controller.read_text().splitlines()
    at = next(i for i, line in enumerate(lines) if "@GetMapping" in line)
    lines.insert(at, f'    private String token = "{secret}";')  # right above the first endpoint, inside the excerpt the scan keeps
    controller.write_text("\n".join(lines) + "\n")
    r = client.post(f"{API}/projects/{p['id']}/analyses", json={
        "source_application_id": apps["SOURCE"][0]["id"], "target_application_id": apps["TARGET"][0]["id"], "mapping_provider": "demo"})
    assert r.status_code == 202
    calls = client.get(f"{API}/projects/{p['id']}/ai-calls?limit=200").json()["items"]
    assert calls
    prompts = [client.get(f"{API}/ai-calls/{c['id']}").json()["prompt"] for c in calls]
    assert not any(secret in text for text in prompts)
    assert any("<redacted>" in text for text in prompts)  # it was in the excerpt, and it was taken out
