"""Tests for shadow approval, scopes, acceptance, immutability, consistency."""

import hashlib
from pathlib import Path

import pytest

from agentmarket.analysis.replicate import build_original_pool
from agentmarket.experiments.acceptance import evaluate_records
from agentmarket.experiments.approval import APPROVAL_FIELDS, load_approval
from agentmarket.experiments.authorization import (
    ScopeDeniedError,
    authorize_scope,
    is_main_allowed,
)
from agentmarket.experiments.budget_estimate import estimate_campaign
from agentmarket.experiments.catalog import MATRICES
from agentmarket.experiments.phase2_check import run_checks
from agentmarket.experiments.pilot import select_pilot_tasks
from agentmarket.experiments.preflight import preflight
from agentmarket.experiments.resolution import check_judge_separation, resolve_tier


def _shadow(all_true=True, missing=()):
    base = {f: {"approved": True} for f in APPROVAL_FIELDS}
    for f in missing:
        base[f] = {"approved": False}
    status = "APPROVED" if all_true and not missing else "PENDING"
    return {"status": status, **base}


def test_all_false_blocked():
    with pytest.raises(ScopeDeniedError):
        authorize_scope(_shadow(all_true=False), "original-v1", ["t1"])


@pytest.mark.parametrize("field", list(APPROVAL_FIELDS))
def test_each_single_blocker_denies(field):
    pilot_ids = [t["id"] for t in select_pilot_tasks("original-v1")]
    with pytest.raises(ScopeDeniedError):
        authorize_scope(_shadow(missing=(field,)), "original-v1", pilot_ids)


def test_all_true_gives_pilot_not_main():
    pilot_ids = [t["id"] for t in select_pilot_tasks("original-v1")]
    assert authorize_scope(_shadow(), "original-v1", pilot_ids) == "pilot"


def test_pilot_only_rejects_bigger_scopes():
    shadow = _shadow()
    pilot_ids = [t["id"] for t in select_pilot_tasks("original-v1")]
    big = [t["id"] for t in build_original_pool()[:200]]
    with pytest.raises(ScopeDeniedError):
        authorize_scope(shadow, "original-v1", big)  # 200 tasks
    with pytest.raises(ScopeDeniedError):
        authorize_scope(shadow, "replication-v1", pilot_ids)  # wrong benchmark
    with pytest.raises(ScopeDeniedError):
        authorize_scope(shadow, "original-v1", pilot_ids, adversaries=True)  # H5 needs acceptance


def test_shadow_override_reaches_pilot_ready_not_main():
    rep = run_checks(include_heavy=False, approval_override=_shadow())
    assert rep["technical_ok"] is True
    assert rep["scientific_signoff"] is True
    assert rep["live_execution_allowed"] is True
    assert rep["pilot_allowed"] is True
    assert rep["main_experiment_allowed"] is False  # approval alone never grants main
    assert rep["verdict"] == "PILOT_READY"


def test_acceptance_pass_fail_and_main_gate():
    good = [
        {
            "task_id": f"t{i}",
            "terminated": "settled",
            "response": {"error_type": None},
            "actual_provider_cost_usd": 0.01,
            "prompt_version": "SQL-v1",
        }
        for i in range(9)
    ]
    good.append(
        {
            "task_id": "t9",
            "terminated": "failed",
            "response": {"error_type": "timeout"},
            "actual_provider_cost_usd": 0.0,
            "prompt_version": "SQL-v1",
        }
    )
    assert evaluate_records(good, per_run_cap=25.0)["pass"] is True
    bad = [
        {
            "task_id": f"t{i}",
            "terminated": "failed",
            "response": {"error_type": "permanent"},
            "actual_provider_cost_usd": 0.0,
            "prompt_version": "SQL-v1",
        }
        for i in range(10)
    ]
    assert evaluate_records(bad, per_run_cap=25.0)["pass"] is False
    assert is_main_allowed(True, {"pass": True}) is True
    assert is_main_allowed(True, {"pass": False}) is False
    assert is_main_allowed(True, None) is False
    assert is_main_allowed(False, {"pass": True}) is False


def test_malformed_acceptance_and_bad_checksums_denied():
    with pytest.raises(ScopeDeniedError):
        authorize_scope(_shadow(), "original-v1", ["t1"], acceptance={"wrong": "shape"})
    with pytest.raises(ScopeDeniedError):
        authorize_scope(
            _shadow(), "original-v1", ["t1"], acceptance={"pass": True}, checksum_ok=False
        )
    with pytest.raises(ScopeDeniedError):
        authorize_scope(
            _shadow(), "original-v1", ["t1"], acceptance={"pass": True}, protocol_ok=False
        )


def test_config_and_benchmark_immutable():
    before = {
        str(p): hashlib.sha256(Path(p).read_bytes()).hexdigest()
        for p in (
            "configs/default.yaml",
            "experiments/protocol_candidate.yaml",
            "benchmarks/replication/v1/tasks.jsonl",
            "benchmarks/original/v1/tasks.jsonl",
            "experiments/results/sweep-v3/sweep.csv",
        )
    }
    load_approval()
    preflight({"mode": "live"}, load_approval())
    after = {str(p): hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in before}
    assert before == after


def test_matrix_b_single_resolution():
    mx = MATRICES["B"]
    cfg = {
        "tiers": {t: {"provider": p, "model": m} for t, (p, m) in mx["tiers"].items()},
        "pricing": {
            "version": "v2026-10-07",
            "openai": {
                "gpt-4o-mini": {"v2026-10-07": {"usd_per_input_k": 0.15, "usd_per_output_k": 0.6}},
                "gpt-4o": {"v2026-10-07": {"usd_per_input_k": 2.5, "usd_per_output_k": 10.0}},
            },
            "anthropic": {
                "claude-haiku-4.5": {
                    "v2026-10-07": {"usd_per_input_k": 1.0, "usd_per_output_k": 5.0}
                },
                "claude-sonnet-5": {
                    "v2026-10-07": {"usd_per_input_k": 2.0, "usd_per_output_k": 10.0}
                },
                "claude-sonnet-4.5": {
                    "v2026-10-07": {"usd_per_input_k": 3.0, "usd_per_output_k": 15.0}
                },
            },
        },
    }
    approved = dict.fromkeys(("tiny", "small", "mid", "large"), True)
    resolved = {t: resolve_tier(t, cfg, approved) for t in approved}
    assert {(r.provider, r.model) for r in resolved.values()} == {
        ("openai", "gpt-4o-mini"),
        ("anthropic", "claude-haiku-4.5"),
        ("anthropic", "claude-sonnet-5"),
        ("openai", "gpt-4o"),
    }
    assert len({(r.provider, r.model) for r in resolved.values()} | {mx["judge"]}) == 5
    check_judge_separation({t: (r.provider, r.model) for t, r in resolved.items()}, mx["judge"])


def test_budget_numbers_consistent():
    est = estimate_campaign("B")
    assert abs(est["pilot_10_expected_usd"] - 0.22) < 0.05
    assert abs(est["campaign_expected_usd"] - 10.73) < 0.05
    assert abs(est["campaign_worst_usd"] - 45.42) < 0.05
    first = Path("configs/first-live-run.yaml").read_text()
    assert "max_usd_per_run: 2" in first and "max_usd_total: 70" in first
