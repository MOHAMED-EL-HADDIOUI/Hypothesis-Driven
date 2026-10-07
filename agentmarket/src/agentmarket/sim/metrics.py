"""Welfare and aggregate metrics."""

from __future__ import annotations


def welfare(value: float, score: float, cost: float) -> float:
    """W = v * score - real cost (spec §10.4)."""
    return value * score - cost


def compute(records: list[dict[str, float]]) -> dict[str, float]:
    """Aggregate success rate, mean quality, cost per success."""
    if not records:
        return {"welfare": 0.0, "success_rate": 0.0, "mean_quality": 0.0}
    w = sum(r.get("welfare", 0.0) for r in records)
    succ = sum(1 for r in records if r.get("score", 0) >= r.get("q_min", 0.7))
    mq = sum(r.get("score", 0.0) for r in records) / len(records)
    return {"welfare": w, "success_rate": succ / len(records), "mean_quality": mq}
