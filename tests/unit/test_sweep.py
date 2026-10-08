"""Tests for the weight-sweep runner (tiny grid, fast)."""

from agentmarket.analysis.sweep import build_grid, run_sweep
from agentmarket.analysis.sweep_analyze import feasible, select


def test_grid_size():
    grid = build_grid()
    assert len(grid) == 108  # 6 costs x 3 qualities x 3 q_min x 2 q_target


def test_tiny_sweep_runs(tmp_path):
    rows, _parquet = run_sweep(
        costs=[0.1, 0.5],
        qualities=[1.0],
        q_mins=[0.7],
        q_targets=[0.9],
        seeds=(1,),
        tasks=5,
        outdir=str(tmp_path / "sweep"),
    )
    assert len(rows) == 2
    assert {
        "h1_pass",
        "h1_ci_lo",
        "h1_ci_hi",
        "m_s1_cost_per_success",
        "b1_s1_cost_per_success",
    } <= set(rows[0])


def test_select_prefers_spec_defaults_on_ties():
    made = []
    for i, (wc, wq) in enumerate([(0.1, 0.5), (0.5, 1.0)]):
        made.append(
            {
                "config_id": f"t{i}",
                "w_cost": wc,
                "w_quality": wq,
                "q_min": 0.5,
                "q_target": 0.9,
                "h1_pass": True,
                "h1_uplift": 0.35,
                "h1_ci_lo": 1.0,
                "h1_ci_hi": 2.0,
                "m_s1_success_rate": 0.4,
                "m_s1_cost_per_success": 10.0,
                "b1_s1_cost_per_success": 20.0,
                "h4_gap": 0.0,
            }
        )
    assert select(made)["config_id"] == "t1"
    assert all(r in made for r in feasible(made))
