"""Tier-3 audits: independent re-judge sample + disagreement flags."""

from __future__ import annotations

from agentmarket.core.rng import SeededRNG


def audit_sample(task_ids: list[str], p_audit: float = 0.10, seed: int = 1) -> list[str]:
    """Deterministic p_audit sample for independent re-judging."""
    rng = SeededRNG(seed=seed)
    n = max(1, int(len(task_ids) * p_audit)) if task_ids else 0
    ids = list(task_ids)
    rng.shuffle(ids)
    return ids[:n]


def flag_disagreement(score_a: float, score_b: float, threshold: float = 0.2) -> bool:
    """Flag when two judges disagree beyond threshold (spec §4 Tier 3)."""
    return abs(score_a - score_b) > threshold
