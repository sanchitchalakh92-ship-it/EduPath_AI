"""Tests for LLMClient provider adapters, retries, timeouts, rate limits, and caching."""

from __future__ import annotations

import httpx
import pytest
from pydantic import BaseModel

from ai_engine.config import EngineConfig
from ai_engine.llm_client import LLMClient


class _DummyOut(BaseModel):
    answer: str
    score: int


def test_llm_client_offline_uses_fallback() -> None:
    client = LLMClient(config=EngineConfig(offline_mode=True))
    res = client.generate_structured(
        system_prompt="sys",
        user_prompt="user",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "offline", "score": 1},
    )
    assert res.used_fallback is True
    assert res.source == "rule_based"
    assert res.data == {"answer": "offline", "score": 1}


def test_llm_client_retries_once_on_invalid_json_then_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = {"count": 0}

    def fake_call(self, system_prompt, user_prompt, cfg):
        calls["count"] += 1
        if calls["count"] == 1:
            return "not valid json"
        return '{"answer": "ok", "score": 5}'

    monkeypatch.setattr(LLMClient, "_call_provider", fake_call)
    client = LLMClient(
        config=EngineConfig(offline_mode=False, llm_provider="ollama", llm_max_retries=1)
    )
    res = client.generate_structured(
        system_prompt="sys",
        user_prompt="user",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "fallback", "score": 0},
    )
    assert calls["count"] == 2
    assert res.used_fallback is False
    assert res.source == "llm"
    assert res.data == {"answer": "ok", "score": 5}


def test_llm_client_falls_back_after_repeated_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(LLMClient, "_call_provider", lambda *args, **kwargs: "bad output")
    client = LLMClient(config=EngineConfig(offline_mode=False, llm_max_retries=1))
    res = client.generate_structured(
        system_prompt="sys",
        user_prompt="user",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "safe_fallback", "score": 0},
    )
    assert res.used_fallback is True
    assert res.source == "rule_based"
    assert res.data["answer"] == "safe_fallback"


def test_llm_client_timeout_and_rate_limit_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_timeout(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr(LLMClient, "_call_provider", raise_timeout)
    client = LLMClient(config=EngineConfig(offline_mode=False, llm_timeout=1.0))
    res = client.generate_structured(
        system_prompt="sys",
        user_prompt="user",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "timeout_fallback", "score": 0},
    )
    assert res.used_fallback is True
    assert "timeout" in res.warnings[0].lower()

    def raise_rate_limit(*args, **kwargs):
        raise RuntimeError("Rate limit exceeded by LLM provider (HTTP 429).")

    monkeypatch.setattr(LLMClient, "_call_provider", raise_rate_limit)
    res_rl = client.generate_structured(
        system_prompt="sys",
        user_prompt="user2",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "rl_fallback", "score": 0},
    )
    assert res_rl.used_fallback is True
    assert "Rate limit" in res_rl.warnings[0]


def test_llm_client_caches_and_redacts_pii(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_prompts: list[str] = []

    class _FakeResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"message": {"content": '{"answer": "cached", "score": 4}'}}

    def fake_post(self, url, json=None, **kwargs):
        seen_prompts.append(str(json))
        return _FakeResp()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    client = LLMClient(config=EngineConfig(offline_mode=False, llm_provider="ollama"))
    res1 = client.generate_structured(
        system_prompt="sys",
        user_prompt="My email is alice@example.com and phone 9876543210",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "fb", "score": 0},
    )
    res2 = client.generate_structured(
        system_prompt="sys",
        user_prompt="My email is alice@example.com and phone 9876543210",
        schema_model=_DummyOut,
        fallback_fn=lambda: {"answer": "fb", "score": 0},
    )
    assert len(seen_prompts) == 1
    assert "alice@example.com" not in seen_prompts[0]
    assert "9876543210" not in seen_prompts[0]
    assert res1.cached is False
    assert res2.cached is True
