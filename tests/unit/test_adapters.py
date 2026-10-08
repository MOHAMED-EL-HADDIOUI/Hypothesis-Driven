"""Tests for real provider adapters (transports mocked, zero network)."""

import pytest

import agentmarket.experiments.secrets as secrets_mod
from agentmarket.agents.adapters import (
    AnthropicAdapter,
    NoTransportError,
    OpenAIAdapter,
    classify_status,
    is_retryable,
    redact_api_keys,
)


def _ok_openai_transport():
    def t(url, headers, body, timeout):
        assert "api.openai.com" in url
        assert headers["Authorization"].startswith("Bearer ")
        assert body["temperature"] == 0
        return 200, {
            "choices": [{"message": {"content": '{"a":1}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        }

    return t


def test_openai_normalization():
    a = OpenAIAdapter(
        model="gpt-4o-mini", tier="tiny", api_key="k", transport=_ok_openai_transport()
    )
    r = a.complete_sync("hi", request_id="r1")
    assert (
        r.provider,
        r.model,
        r.input_tokens,
        r.output_tokens,
        r.total_tokens,
        r.finish_reason,
        r.error_type,
    ) == ("openai", "gpt-4o-mini", 100, 20, 120, "stop", None)
    assert r.retry_count == 0 and r.latency_ms >= 0


def test_anthropic_normalization_and_key_header():
    seen = {}

    def t(url, headers, body, timeout):
        seen.update(headers)
        assert "api.anthropic.com" in url
        return 200, {
            "content": [{"text": "out"}],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 50, "output_tokens": 10},
        }

    r = AnthropicAdapter(model="m", tier="small", api_key="k", transport=t).complete_sync(
        "hi", request_id="r2"
    )
    assert (r.input_tokens, r.output_tokens, r.finish_reason) == (50, 10, "end_turn")
    assert "x-api-key" in seen and "anthropic-version" in seen


def test_error_taxonomy_and_retry_class():
    assert classify_status(429, {}) == "rate_limit"
    assert classify_status(500, {}) == "transient"
    assert (
        classify_status(400, {"error": {"code": "context_length_exceeded"}}) == "context_overflow"
    )
    assert is_retryable("timeout") and is_retryable("rate_limit") and is_retryable("transient")
    assert not is_retryable("permanent") and not is_retryable("context_overflow")
    r = OpenAIAdapter(
        model="m", tier="t", api_key="k", transport=lambda *a: (429, {})
    ).complete_sync("hi", request_id="r3", max_retries=0)
    assert r.error_type == "rate_limit" and r.retry_count == 0
    r = AnthropicAdapter(
        model="m", tier="t", api_key="k", transport=lambda *a: (200, {"bogus": 1})
    ).complete_sync("hi", request_id="r4")
    assert r.error_type == "malformed"


def test_unknown_usage_never_zero():
    def t(url, headers, body, timeout):
        return 200, {"choices": [{"message": {"content": "x"}, "finish_reason": "stop"}]}

    r = OpenAIAdapter(model="m", tier="t", api_key="k", transport=t).complete_sync(
        "hi", request_id="r5"
    )
    assert r.error_type == "unknown_usage"
    assert (r.input_tokens, r.output_tokens) == (-1, -1)


def test_no_transport_means_no_network():
    with pytest.raises(NoTransportError):
        OpenAIAdapter(model="m", tier="t", api_key="k").complete_sync("hi", request_id="r6")


def test_credential_redaction():
    blob = {
        "headers": {"Authorization": "Bearer sk-abc", "x-api-key": "sk-xyz"},
        "nested": [{"api_key": "sk-1"}],
        "note": "use sk-abc now",
    }
    out = redact_api_keys(blob)
    assert "sk-abc" not in str(out) and "sk-xyz" not in str(out) and "sk-1" not in str(out)
    assert out["headers"]["Authorization"] != "Bearer sk-abc"


def test_credential_resolution_env_only(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(secrets_mod.MissingCredentialError) as e:
        secrets_mod.get_api_key("openai")
    assert "OPENAI_API_KEY" in str(e.value)  # name only, no value possible
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert secrets_mod.get_api_key("openai") == "sk-test"
