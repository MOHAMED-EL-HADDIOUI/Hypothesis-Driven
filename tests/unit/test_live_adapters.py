"""Tests for adapter construction, live gating, tier routing (zero network)."""

import urllib.request

import pytest

from agentmarket.agents.adapters import (
    AnthropicAdapter,
    CredentialError,
    OpenAIAdapter,
    build_adapter,
    urllib_transport,
)
from agentmarket.agents.provider import FakeAdapter
from agentmarket.experiments.budget import BudgetGuard
from agentmarket.experiments.live_run import load_benchmark, main, run_pipeline
from agentmarket.experiments.modes import LiveNotReadyError


def test_build_adapter_routing_and_google_refusal():
    assert isinstance(build_adapter("openai", "m", "tiny", "k"), OpenAIAdapter)
    assert isinstance(build_adapter("anthropic", "m", "mid", "k"), AnthropicAdapter)
    with pytest.raises(CredentialError):
        build_adapter("google", "m", "large", "k")  # no adapter: refuse, never substitute


def test_urllib_transport_parses_without_network(monkeypatch):
    class Resp:
        status = 200

        def read(self):
            return b'{"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=None: Resp())
    status, payload = urllib_transport()("https://x", {}, {"model": "m"}, 5.0)
    assert status == 200 and payload["usage"]["total_tokens"] == 5
    r = OpenAIAdapter(model="m", tier="t", api_key="k", transport=urllib_transport()).complete_sync(
        "hi", request_id="u1"
    )
    assert (r.input_tokens, r.output_tokens, r.error_type) == (3, 2, None)


def test_live_refuses_without_credentials(monkeypatch):
    for var in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(LiveNotReadyError):
        main(
            [
                "--mode",
                "live",
                "--config",
                "configs/first-live-run.yaml",
                "--benchmark",
                "original-v1",
                "--pilot",
                "--outdir",
                "out",
            ]
        )


def test_tier_routed_execution_uses_winner_adapter():
    tasks, _, _ = load_benchmark("replication-v1")
    tasks = tasks[:4]
    adapters = {
        "tiny": FakeAdapter(mode="ok", model="m-tiny"),
        "small": FakeAdapter(mode="ok", model="m-small"),
        "mid": FakeAdapter(mode="ok", model="m-mid"),
        "large": FakeAdapter(mode="ok", model="m-large"),
    }
    out = run_pipeline(
        tasks,
        adapters["small"],
        "r1",
        1,
        BudgetGuard(run_id="r1"),
        fixture_scores={t.id: 0.9 for t in tasks},
        tier_adapters=adapters,
    )
    models = {r["model"] for r in out["records"]}
    assert models <= {"m-tiny", "m-small", "m-mid", "m-large"}
    assert all(r["request_id"].startswith("r1-") for r in out["records"])
