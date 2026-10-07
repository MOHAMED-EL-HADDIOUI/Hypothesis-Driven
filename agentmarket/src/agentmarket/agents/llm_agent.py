"""LLM agent with recorded fixtures (no network in tests)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal

from agentmarket.agents.base import MarketView
from agentmarket.agents.strategies import truthful_price
from agentmarket.core.models import Bid, CapabilityCard, Task


@dataclass
class LLMAgent:
    """Fixture-backed LLM worker."""

    id: str
    card: CapabilityCard
    responses: dict[str, str] = field(default_factory=dict)
    spent_usd: float = 0.0
    max_usd_per_task: float = 0.50

    def _est_cost(self, task: Task) -> Decimal:
        base = Decimal("20") if self.card.tier in ("mid", "large") else Decimal("8")
        return base

    def decide_bid(self, task: Task, view: MarketView) -> Bid | None:
        raw = self.responses.get(task.id)
        if raw is None:
            price = truthful_price(self._est_cost(task))
            return Bid(task_id=task.id, agent_id=self.id, price=price, eta_s=120.0)
        try:
            data = json.loads(raw)
            price = Decimal(str(data.get("price", 40)))
            eta = float(data.get("eta_s", 60))
        except (ValueError, TypeError):
            return None
        if price > task.budget:
            return None
        return Bid(task_id=task.id, agent_id=self.id, price=price, eta_s=eta)

    async def execute(self, task: Task, tools: dict[str, object] | None = None) -> dict[str, str]:
        return {"text": f"result-{task.id}", "agent": self.id}
