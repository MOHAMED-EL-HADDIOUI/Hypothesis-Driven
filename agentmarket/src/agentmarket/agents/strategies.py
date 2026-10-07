"""Bidding strategies."""

from __future__ import annotations

from decimal import Decimal


def truthful_price(est_cost: Decimal, margin: float = 0.1) -> Decimal:
    """price = est_cost * (1 + m) with fixed m."""
    return est_cost * (Decimal("1") + Decimal(str(margin)))


MARGINS = (0.0, 0.1, 0.2, 0.4)


def bandit_margin(rewards: dict[float, float], epsilon: float = 0.1) -> float:
    """Epsilon-greedy over fixed margins (deterministic: exploit best)."""
    if not rewards:
        return 0.1
    return max(rewards, key=lambda m: rewards[m])
