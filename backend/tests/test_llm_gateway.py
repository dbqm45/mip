"""How the model is reached: the switch of the fallback beta, and the address and token from the environment (gateway)."""

import dataclasses
import json

import anthropic
import httpx2

from mip.agents import llm
from mip.config import Settings

SOURCE = {"id": "b1", "key": "customer.list", "name": "List customers"}
CANDIDATES = [{"id": "a1", "key": "account.list", "name": "List accounts"}]
ANSWER = {"candidates": [{"target_feature_id": "a1", "verdict": "EQUIVALENT", "reason": "same"}], "dimensions": [],
          "findings": [], "confidence": 0.9, "human_review_required": False, "rationale": "r", "missing_information": []}


def _judge(monkeypatch, fallback: bool, seen: list):
    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append((request.url.path, request.headers.get("anthropic-beta"), json.loads(request.content)))
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "m", "stop_reason": "end_turn",
            "stop_sequence": None, "content": [{"type": "text", "text": json.dumps(ANSWER)}],
            "usage": {"input_tokens": 1, "output_tokens": 1}})

    monkeypatch.setattr(llm, "settings", dataclasses.replace(llm.settings, llm_fallback=fallback))
    sdk = anthropic.Anthropic(api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return llm.AnthropicJudge(client=sdk)


def test_fallback_on_uses_the_beta_with_a_fallback(monkeypatch):
    seen: list = []
    res = _judge(monkeypatch, True, seen).judge(SOURCE, CANDIDATES, ["API"])
    assert res.error is None and res.judgement is not None
    path, beta, body = seen[0]
    assert llm.FALLBACK_BETA in (beta or "")
    assert body["fallbacks"] == "default"


def test_fallback_off_sends_a_plain_request(monkeypatch):
    seen: list = []
    res = _judge(monkeypatch, False, seen).judge(SOURCE, CANDIDATES, ["API"])
    assert res.error is None and res.judgement is not None
    path, beta, body = seen[0]
    assert path.endswith("/v1/messages")
    assert not beta
    assert "fallbacks" not in body
    assert body["output_config"]["format"]["type"] == "json_schema"  # the rest of the request is the same
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}


def test_default_is_on(monkeypatch):
    monkeypatch.delenv("MIP_LLM_FALLBACK", raising=False)
    assert Settings().llm_fallback is True
    monkeypatch.setenv("MIP_LLM_FALLBACK", "false")
    assert Settings().llm_fallback is False


def test_address_and_token_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://gateway.example.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "token-for-this-test-only")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    sdk = anthropic.Anthropic()
    assert str(sdk.base_url).startswith("https://gateway.example.test")
    assert sdk.auth_token == "token-for-this-test-only"
