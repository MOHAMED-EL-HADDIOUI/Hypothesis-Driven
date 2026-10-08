"""MCP tools for external agents (spec §7), backed by the lifecycle.

Mutations require a verified principal; the agent_id is taken from the
principal binding, never from caller-supplied defaults.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from agentmarket.api import state
from agentmarket.core.models import Bid
from agentmarket.security.auth import Principal, require_self_or_roles
from agentmarket.security.errors import AuthenticationError, AuthorizationError
from agentmarket.security.ratelimit import default_limiter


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
    task_id: str, price: str, eta_s: float, principal: Principal | None = None
) -> dict[str, bool]:
    """Sealed bid {price, eta_s} as the verified principal's agent."""
    if principal is None or principal.agent_id is None:
        raise AuthenticationError("MCP bid requires an authenticated agent principal")
    require_self_or_roles(principal, principal.agent_id, "operator", "admin")
    default_limiter.check(f"{principal.key_id}:mcp")
    agent_id = principal.agent_id
    lc = state.lifecycle
    if agent_id not in lc.agent_status:
        skill = lc.tasks[task_id].skill if task_id in lc.tasks else "sql"
        lc.register_agent(agent_id, {skill: 0.7})
    asyncio.run(
        lc.submit_bid(Bid(task_id=task_id, agent_id=agent_id, price=Decimal(price), eta_s=eta_s))
    )
    return {"ok": True}


def submit_result(task_id: str, result: dict[str, Any],
                  principal: Principal | None = None) -> dict[str, bool]:
    """Submit result for a task (only the awarded agent or operator)."""
    if principal is None:
        raise AuthenticationError("MCP result requires an authenticated principal")
    lc = state.lifecycle
    award = lc.awards.get(task_id)
    if award is not None:
        require_self_or_roles(principal, award.agent_id, "operator", "admin")
    elif not principal.has_role("operator", "admin", "agent"):
        raise AuthorizationError("insufficient role for result submission")
    asyncio.run(state.lifecycle.submit_result(task_id, result))
    return {"ok": True}


def get_prices() -> dict[str, float]:
    """Skill and resource prices."""
    return dict(state.lifecycle.skill_prices)


def get_my_stats(principal: Principal | None = None) -> dict[str, object]:
    """Reputation, balance, win rate for the verified principal's agent."""
    if principal is None or principal.agent_id is None:
        raise AuthenticationError("MCP stats require an authenticated agent principal")
    agent_id = principal.agent_id
    lc = state.lifecycle
    reps = lc.reputation.get_all_for_agent(agent_id)
    wins = sum(1 for a in lc.awards.values() if a.agent_id == agent_id)
    return {
        "agent_id": agent_id,
        "balance": str(lc.ledger.get_balance(agent_id)),
        "reputation": {s: r.mean for s, r in reps.items()},
        "wins": wins,
    }
