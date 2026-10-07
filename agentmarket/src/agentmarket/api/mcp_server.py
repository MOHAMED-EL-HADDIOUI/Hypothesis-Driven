"""MCP tools for external agents (spec §7), backed by the lifecycle."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from agentmarket.api import state
from agentmarket.core.models import Bid


def list_open_tasks(skill: str | None = None) -> list[dict[str, Any]]:
    """List open tasks, optionally filtered by skill."""
    out = []
    for tid, t in state.lifecycle.tasks.items():
        if t.state.value != "auction_open":
            continue
        if skill and t.skill != skill:
            continue
        out.append({"id": tid, "skill": t.skill, "budget": str(t.budget)})
    return out


def submit_bid(
    task_id: str, price: str, eta_s: float, agent_id: str = "mcp-agent"
) -> dict[str, bool]:
    """Sealed bid {price, eta_s}."""
    lc = state.lifecycle
    if agent_id not in lc.agent_status:
        skill = lc.tasks[task_id].skill if task_id in lc.tasks else "sql"
        lc.register_agent(agent_id, {skill: 0.7})
    asyncio.run(
        lc.submit_bid(Bid(task_id=task_id, agent_id=agent_id, price=Decimal(price), eta_s=eta_s))
    )
    return {"ok": True}


def submit_result(task_id: str, result: dict[str, Any]) -> dict[str, bool]:
    """Submit result for a task."""
    asyncio.run(state.lifecycle.submit_result(task_id, result))
    return {"ok": True}


def get_prices() -> dict[str, float]:
    """Skill and resource prices."""
    return dict(state.lifecycle.skill_prices)


def get_my_stats(agent_id: str) -> dict[str, object]:
    """Reputation, balance, win rate."""
    lc = state.lifecycle
    reps = lc.reputation.get_all_for_agent(agent_id)
    wins = sum(1 for a in lc.awards.values() if a.agent_id == agent_id)
    return {
        "agent_id": agent_id,
        "balance": str(lc.ledger.get_balance(agent_id)),
        "reputation": {s: r.mean for s, r in reps.items()},
        "wins": wins,
    }
