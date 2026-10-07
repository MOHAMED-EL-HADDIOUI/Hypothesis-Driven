"""Tests for analysis stats."""

from agentmarket.analysis.stats import bootstrap_ci, compare_paired


def test_bootstrap_ci_covers():
    lo, hi = bootstrap_ci([1.0] * 20, 200, seed=1)
    assert lo <= 1.0 <= hi


def test_compare_paired_runs():
    p = compare_paired([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert 0.0 <= p <= 1.0
