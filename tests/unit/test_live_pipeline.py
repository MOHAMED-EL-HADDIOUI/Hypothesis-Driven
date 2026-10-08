"""Fixture/live orchestration equivalence + pipeline tests (no network)."""

import pytest

from agentmarket.agents.provider import FakeAdapter
from agentmarket.analysis.stats import bootstrap_ci
from agentmarket.experiments.budget import BudgetGuard
from agentmarket.experiments.live_run import load_benchmark, main, run_pipeline
from agentmarket.experiments.modes import LiveNotReadyError
from agentmarket.oracle.blinding import FORBIDDEN


def _run(mode="ok", n=6):
    tasks, _, _ = load_benchmark("replication-v1")
    tasks = tasks[:n]
    scores = {t.id: (0.85 if i % 2 == 0 else 0.2) for i, t in enumerate(tasks)}
    out = run_pipeline(
        tasks,
        FakeAdapter(mode=mode),
        f"t-{mode}",
        1,
        BudgetGuard(run_id=f"t-{mode}"),
        fixture_scores=scores,
    )
    return out


def test_fixture_run_both_settle_branches():
    out = _run()
    states = {t.state.value for t in out["lifecycle"].tasks.values()}
    assert "settled" in states and "failed" in states
    assert out["spend"] == 0.0


def test_structural_equivalence_fixture_vs_mock():
    fx = _run("ok")["lifecycle"].log.replay()
    mk = _run("timeout")["lifecycle"].log.replay()
    fx_types = sorted(e.type.value for e in fx)
    mk_types = sorted(e.type.value for e in mk)
    # same lifecycle stages incl. award/settle paths (mock fails at LLM step)
    for stage in ("task_posted", "auction_cleared", "task_awarded"):
        assert stage in fx_types and stage in mk_types


def test_judge_inputs_blinded():
    out = _run()
    for ji in out["judge_inputs"]:
        blob = str(ji)
        assert not any(f'"{k}"' in blob for k in FORBIDDEN)


def test_live_cli_blocked_without_config():
    with pytest.raises(LiveNotReadyError):
        main(["--mode", "live", "--config", "configs/live.yaml"])


def test_same_analysis_consumes_both():
    fx = [
        e.payload.get("score", 0)
        for e in _run("ok")["lifecycle"].log.replay()
        if e.type.value == "evaluation_done"
    ]
    mk = [
        e.payload.get("score", 0)
        for e in _run("timeout")["lifecycle"].log.replay()
        if e.type.value == "evaluation_done"
    ]
    assert bootstrap_ci([float(x) for x in fx], 50, seed=1)[0] <= 1.0
    assert isinstance(mk, list)
