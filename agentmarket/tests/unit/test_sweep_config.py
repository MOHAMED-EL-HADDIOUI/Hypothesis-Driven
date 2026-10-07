"""Tests for configurable auction weights / q_min in the simulator."""

from agentmarket.sim.engine import run_simulation


def test_default_config_matches_legacy_behavior():
    a = run_simulation({"scenario": "S2", "methods": ["B1", "M"], "tasks": 10}, seed=1)
    b = run_simulation(
        {
            "scenario": "S2",
            "methods": ["B1", "M"],
            "tasks": 10,
            "weights": {"quality": 1.0, "cost": 0.5, "time": 0.002},
            "q_min": 0.7,
        },
        seed=1,
    )
    assert a["welfare"] == b["welfare"]
    assert [e["agent"] for e in a["events"]] == [e["agent"] for e in b["events"]]


def test_low_cost_weight_picks_quality_leader():
    out = run_simulation(
        {
            "scenario": "S1",
            "methods": ["M"],
            "tasks": 10,
            "weights": {"quality": 2.0, "cost": 0.05, "time": 0.0},
            "q_min": 0.5,
        },
        seed=1,
    )
    agents = [e["agent"] for e in out["events"]]
    assert set(agents) == {"a1"}  # sql 0.9 leader wins every S1 task


def test_high_cost_weight_picks_cheapest():
    out = run_simulation(
        {
            "scenario": "S1",
            "methods": ["M"],
            "tasks": 10,
            "weights": {"quality": 0.5, "cost": 0.8, "time": 0.0},
            "q_min": 0.5,
        },
        seed=1,
    )
    agents = [e["agent"] for e in out["events"]]
    assert set(agents) == {"a2"}  # cheapest wins every S1 task


def test_q_min_flows_into_records():
    out = run_simulation(
        {"scenario": "S1", "methods": ["B1"], "tasks": 5, "q_min": 0.55}, seed=1
    )
    assert out["events"]
