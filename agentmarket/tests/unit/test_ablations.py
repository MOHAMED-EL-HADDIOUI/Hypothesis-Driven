"""Tests for ablations (§10.5) and S5 adversarial scenarios."""

from agentmarket.sim.ablations import ABLATIONS, run_ablation
from agentmarket.sim.scenarios import generate_adversarial_tasks


def test_ablation_names_complete():
    assert set(ABLATIONS) == {
        "no_rep",
        "no_stake",
        "first_price",
        "fixed_price",
        "no_reserve",
        "no_demurrage",
    }


def test_run_ablation_returns_welfare():
    out = run_ablation("no_rep", {"scenario": "S2", "tasks": 10}, seed=1)
    assert "M" in out["welfare"]


def test_s5_tasks_mark_adversaries():
    tasks = generate_adversarial_tasks(12, seed=1)
    kinds = {t["adversary"] for t in tasks}
    assert {"overclaimer", "colluder", "judge_gamer", "honest"} <= kinds
