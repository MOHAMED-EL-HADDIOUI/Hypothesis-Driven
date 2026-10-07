"""Experiment metrics (spec §10.4)."""

from __future__ import annotations


def gini(values: list[float]) -> float:
    """Gini of busy-time (0 = fair)."""
    if not values or sum(values) == 0:
        return 0.0
    s = sorted(values)
    n = len(s)
    cum = sum((i + 1) * v for i, v in enumerate(s))
    return (2 * cum) / (n * sum(s)) - (n + 1) / n


def regret(w: float, w_star: float) -> float:
    """(W*-W)/W* vs oracle-greedy B3."""
    return (w_star - w) / w_star if w_star else 0.0
