"""Collusion detectors (bid correlation, win rotation)."""

from __future__ import annotations

from collections import Counter

from agentmarket.core.models import Award, Bid


def detect_bid_correlation(bids: list[Bid]) -> float:
    """Fraction of identical-price bids (simple ring signal)."""
    if len(bids) < 2:
        return 0.0
    counts: Counter[str] = Counter(str(b.price) for b in bids)
    return max(counts.values()) / len(bids)


def detect_win_rotation(awards: list[Award]) -> float:
    """Alternation rate between top-2 winners (1.0 = perfect rotation)."""
    if len(awards) < 3:
        return 0.0
    ids = [a.agent_id for a in awards]
    top2 = [x for x, _ in Counter(ids).most_common(2)]
    if len(top2) < 2:
        return 0.0
    alt = sum(1 for i in range(1, len(ids)) if ids[i] != ids[i - 1] and ids[i] in top2)
    return alt / (len(ids) - 1)


def flag_or_freeze(agent_id: str, score: float, threshold: float = 0.8) -> str:
    """Read-only decision helper (caller emits RISK_FLAG_RAISED/AGENT_FROZEN)."""
    return "freeze" if score >= threshold else ("flag" if score >= 0.5 else "ok")
