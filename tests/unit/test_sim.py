"""Tests for simulator."""

import pytest

from agentmarket.core.rng import SeededRNG
from agentmarket.sim.baselines import baseline_assign
from agentmarket.sim.engine import run_simulation
from agentmarket.sim.metrics import welfare
from agentmarket.sim.scenarios import generate_tasks
from agentmarket.sim.synthetic import SyntheticAgent


def test_sim_runs_s1_stable():
    out = run_simulation({"scenario": "S1", "methods": ["B1", "M"], "tasks": 20}, seed=1)
    assert "welfare" in out and out["events"]
    assert out["welfare"]["M"] is not None


def test_welfare_formula():
    assert welfare(1.0, 0.8, 10.0) == pytest.approx(0.8 - 10.0)


def test_baselines_cover_b0_b1_b2b_b3():
    agents = ["a1", "a2"]
    for m in ["B0", "B1", "B2b", "B3"]:
        assert baseline_assign(m, task_idx=0, agents=agents) in agents


def test_scenarios_s1_s2_s3_shapes():
    assert len(generate_tasks("S1", 20, seed=1)) == 20
    assert len(generate_tasks("S2", 20, seed=1)) == 20
    assert len(generate_tasks("S3", 20, seed=1)) == 20


def test_hard_tasks_cost_more_to_execute():
    a = SyntheticAgent("a1", {"sql": 0.9}, cost_base=10.0)
    _, easy_cost = a.execute({"id": "e", "skill": "sql", "difficulty": "easy"}, SeededRNG(seed=1))
    _, hard_cost = a.execute({"id": "h", "skill": "sql", "difficulty": "hard"}, SeededRNG(seed=1))
    assert hard_cost == easy_cost * 1.5
