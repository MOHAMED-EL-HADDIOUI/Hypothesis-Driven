"""Tests for H1-H5 hypothesis evaluation (self-contained fixtures)."""

import polars as pl

from agentmarket.analysis.hypotheses import evaluate
from agentmarket.sim.engine import run_simulation


def _fixture_parquet(tmp_path) -> str:
    rows = []
    for scenario in ("S1", "S2"):
        for seed in (1, 2, 3):
            out = run_simulation(
                {
                    "scenario": scenario,
                    "methods": ["B0", "B1", "B2", "B2b", "B3", "M"],
                    "tasks": 10,
                },
                seed=seed,
            )
            for e in out["events"]:
                rows.append({"scenario": scenario, "seed": seed, **e})
    path = str(tmp_path / "fixture.parquet")
    pl.DataFrame(rows).write_parquet(path)
    return path


def test_evaluate_returns_verdicts(tmp_path):
    report = evaluate(_fixture_parquet(tmp_path))
    assert set(report) == {"H1", "H2", "H3", "H4", "H5"}
    for v in report.values():
        assert "pass" in v and "detail" in v
        assert isinstance(v["pass"], bool)


def test_h1_delta_has_ci(tmp_path):
    h1 = evaluate(_fixture_parquet(tmp_path))["H1"]
    assert "delta_mean" in h1 and "ci_lo" in h1 and "ci_hi" in h1
