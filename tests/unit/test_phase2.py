"""Phase-2 readiness tests: provider boundary, modes, budget, manifest, judge."""

import pytest

from agentmarket.agents.provider import FakeAdapter, LLMResponse
from agentmarket.experiments import modes, pricing
from agentmarket.experiments.benchmark_gate import BenchmarkBlockedError, verify_rep_v1
from agentmarket.experiments.budget import BudgetExceededError, BudgetGuard
from agentmarket.experiments.config import LiveConfig
from agentmarket.experiments.manifest import build_manifest
from agentmarket.oracle.blinding import JudgeInput, blind


def test_normalized_response_schema():
    r = LLMResponse.ok(
        request_id="r1",
        provider="fixture",
        model="fixture-mini",
        tier="tiny",
        input_text="hi",
        output_text="hello",
        input_tokens=1,
        output_tokens=1,
        latency_ms=2.0,
    )
    d = r.to_dict()
    for k in (
        "request_id",
        "provider",
        "model",
        "tier",
        "input_text",
        "output_text",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "latency_ms",
        "finish_reason",
        "error_type",
        "retry_count",
        "estimated_cost_usd",
        "actual_cost_usd",
        "timestamp",
    ):
        assert k in d
    assert d["total_tokens"] == 2


def test_fakes_cover_failure_modes():
    for mode in (
        "ok",
        "timeout",
        "rate_limit",
        "transient",
        "permanent",
        "malformed",
        "unknown_usage",
        "unknown_pricing",
    ):
        r = FakeAdapter(mode=mode).complete_sync("p", request_id="x")
        assert r.request_id == "x"
        if mode in ("ok", "malformed"):
            assert r.error_type is None  # transport ok (malformed = bad content)
            if mode == "malformed":
                assert r.finish_reason == "malformed_content"
        else:
            assert r.error_type is not None


def test_live_config_fails_closed():
    with pytest.raises(ValueError):
        LiveConfig.from_dict({"mode": "live"})  # all nulls
    cfg = LiveConfig.from_dict({"mode": "fixture"})
    assert cfg.mode == "fixture"


def test_live_mode_requires_everything():
    with pytest.raises(modes.LiveNotReadyError):
        modes.require_live_ready({"mode": "live", "provider": {"name": None}})
    with pytest.raises(modes.LiveNotReadyError):
        modes.require_live_ready({"mode": "live", "provider": {"name": "x"}, "dry_run": True})


def test_budget_guard_adversarial():
    g = BudgetGuard(per_request=1.0, per_run=2.0, total=2.0, run_id="r")
    g.check_estimate(0.5)
    # underestimated actual over per-request cap: booked then raises (fail-closed)
    with pytest.raises(BudgetExceededError):
        g.record_actual(task_id="t", kind="model", estimated=0.5, actual=2.5)
    assert len(g.audit_log()) == 1  # attempt is still audited
    with pytest.raises(BudgetExceededError):
        g.check_estimate(0.1)  # run total exceeded


def test_missing_pricing_blocks():
    with pytest.raises(pricing.UnknownPricingError):
        pricing.resolve("nope", "unknown-model", "v1", {})


def test_benchmark_gate_blocks_on_tamper(tmp_path):
    verify_rep_v1()  # frozen set passes
    with pytest.raises(BenchmarkBlockedError):
        verify_rep_v1(root=str(tmp_path))  # missing files


def test_judge_blinding_strips_forbidden():
    ji = blind(
        task={"skill": "sql", "payload": {"gold_rows": [[1]]}},
        result={"rows": [[1]]},
        meta={"agent_id": "a1", "model": "m", "bid": 5, "price": 9, "reputation": 0.9, "rank": 1},
    )
    assert isinstance(ji, JudgeInput)
    flat = ji.to_dict()
    for forbidden in ("agent_id", "model", "bid", "price", "reputation", "rank"):
        assert forbidden not in flat and forbidden not in str(flat)


def test_manifest_schema():
    m = build_manifest(
        run_id="r1",
        protocol_version="x",
        config_hash="y",
        benchmark_version="original-v1",
        benchmark_checksum="z",
        task_ids=["t1"],
        seed=1,
        provider="fixture",
        models={},
        pricing_version="fixture-v1",
        judge_version="tier1",
        budget_limit_usd=0.0,
        actual_spend_usd=0.0,
        termination_reason="complete",
        software_version="0.1.0",
        timestamp="2026-01-01T00:00:00Z",
    )
    for k in (
        "run_id",
        "protocol_version",
        "git_commit",
        "config_hash",
        "benchmark_version",
        "benchmark_checksum",
        "task_ids",
        "seed",
        "provider",
        "models",
        "pricing_version",
        "judge_version",
        "budget_limit_usd",
        "actual_spend_usd",
        "termination_reason",
        "software_version",
        "timestamp",
    ):
        assert k in m
