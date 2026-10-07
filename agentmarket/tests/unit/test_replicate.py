"""Tests for replication comparison (pools + H1 effect)."""

from agentmarket.analysis.replicate import build_original_pool, h1_effect
from agentmarket.oracle.replication import generate_replication_benchmark, rep_to_sim_tasks


def test_pools_match_dimensions():
    orig = build_original_pool(seed=1)
    rep = rep_to_sim_tasks(generate_replication_benchmark(seed=7))
    assert len(orig) == len(rep) == 200
    for pool in (orig, rep):
        by_skill = {}
        for t in pool:
            by_skill.setdefault(str(t["skill"]), []).append(t)
        assert set(by_skill) == {"sql", "extraction", "summarization", "code"}
    assert {t["id"] for t in orig}.isdisjoint({t["id"] for t in rep})


def test_h1_effect_runs():
    eff = h1_effect(
        build_original_pool(seed=1),
        {"quality": 1.0, "cost": 0.5},
        0.5,
        seeds=(1, 2),
        label="smoke",
    )
    assert {"delta_mean", "ci_lo", "ci_hi", "uplift"} <= set(eff)
