"""Central routers B2 (card-only) for comparison."""

from __future__ import annotations

from agentmarket.core.models import Task


def central_router_pick(task: Task, agent_ids: list[str], card_quality: dict[str, float]) -> str:
    """B2: reads capability cards, picks max claimed quality for skill."""
    return max(agent_ids, key=lambda a: card_quality.get(a, 0.0))


def bandit_router_pick(task: Task, agent_ids: list[str], reputation_mean: dict[str, float]) -> str:
    """B2b: same reputation data as market (strongest honest baseline)."""
    return max(agent_ids, key=lambda a: reputation_mean.get(a, 0.5))
