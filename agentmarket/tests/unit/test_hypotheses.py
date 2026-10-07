"""Tests for H1-H5 hypothesis evaluation."""

import glob

from agentmarket.analysis.hypotheses import evaluate


def _latest_parquet() -> str:
    files = sorted(glob.glob("experiments/results/run-*.parquet"))
    assert files, "run experiments first"
    return files[-1]


def test_evaluate_returns_verdicts():
    report = evaluate(_latest_parquet())
    assert set(report) == {"H1", "H2", "H3", "H4", "H5"}
    for v in report.values():
        assert "pass" in v and "detail" in v
        assert isinstance(v["pass"], bool)


def test_h1_delta_has_ci():
    h1 = evaluate(_latest_parquet())["H1"]
    assert "delta_mean" in h1 and "ci_lo" in h1 and "ci_hi" in h1
